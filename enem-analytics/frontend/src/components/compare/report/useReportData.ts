import { pairedSkills } from '@/lib/skill-evidence';
import type { ReportData, ComparisonYearRow, ReportSchoolMeta, ProjectionRow, RedacaoCompRow } from './types';
import type { DiagnosisComparisonResult, SchoolHistory, TRIAreaProjection } from '@/lib/api';
import { api } from '@/lib/api';
import { buildProjectionRows, buildRedacaoRows } from './reportMetrics';
import type { StudyFocusResult } from './reportMetrics';

interface BuildArgs {
  diagnosis: DiagnosisComparisonResult;
  history1?: SchoolHistory; history2?: SchoolHistory;
  comparison?: { comparison: { ano: number; escola1: { nota_media: number|null; ranking: number|null }|null; escola2: { nota_media: number|null; ranking: number|null }|null }[] };
  nameA: string; nameB: string;
  ufA?: string|null; ufB?: string|null;
}

// Map diagnosis area codes (e.g. 'CH', 'RED', 'REDACAO') → backend lowercase (e.g. 'ch', 're')
const DIAG_TO_BACKEND: Record<string, string> = { CN: 'cn', CH: 'ch', LC: 'lc', MT: 'mt', RED: 're', REDACAO: 're', RE: 're' };

// INEP porte codes → human-readable label (same mapping used in schools/page.tsx)
const PORTE_LABEL: Record<number, string> = {
  1: 'Até 30 concluintes',
  2: '31–100 concluintes',
  3: '101–200 concluintes',
  4: '201–400 concluintes',
  5: '400+ concluintes',
};
function diagAreaToBackendCode(code: string): string {
  const u = (code || '').toUpperCase();
  return DIAG_TO_BACKEND[u] ?? u.toLowerCase();
}

export async function collectProjectionRows(
  inepA: string,
  inepB: string,
  areaCodes: string[],
): Promise<ProjectionRow[]> {
  const backendCodes = areaCodes.map(diagAreaToBackendCode);

  const settledA = await Promise.allSettled(
    backendCodes.map(code => api.getAreaProjection(inepA, code)),
  );
  const settledB = await Promise.allSettled(
    backendCodes.map(code => api.getAreaProjection(inepB, code)),
  );

  const projA: TRIAreaProjection[] = settledA
    .filter((r): r is PromiseFulfilledResult<TRIAreaProjection> => r.status === 'fulfilled')
    .map(r => r.value);
  const projB: TRIAreaProjection[] = settledB
    .filter((r): r is PromiseFulfilledResult<TRIAreaProjection> => r.status === 'fulfilled')
    .map(r => r.value);

  return buildProjectionRows(projA, projB);
}

// Returns RedacaoCompRow[] (empty on total failure)
export async function collectRedacaoRows(inepA: string, inepB: string): Promise<RedacaoCompRow[]> {
  const [a, b] = await Promise.allSettled([
    api.getGlinerStudyFocus(inepA),
    api.getGlinerStudyFocus(inepB),
  ]);
  const sa: StudyFocusResult | null = a.status === 'fulfilled' ? a.value : null;
  const sb: StudyFocusResult | null = b.status === 'fulfilled' ? b.value : null;
  return buildRedacaoRows(sa, sb);
}

export async function collectSkills(inepA: string, inepB: string, year: number) {
  const [a,b] = await Promise.allSettled([api.getSchoolSkills(inepA,30,year),api.getSchoolSkills(inepB,30,year)]);
  if ([a,b].some(r=>r.status==='rejected' && r.reason?.status!==404)) return undefined;
  return a.status==='fulfilled' && b.status==='fulfilled' ? pairedSkills(a.value,b.value) : [];
}

export function buildPhase1ReportData(args: BuildArgs): ReportData {
  const { diagnosis, history1, history2, comparison } = args;
  const year = diagnosis.school_1.info.ano;
  if (diagnosis.school_2.info.ano !== year) throw new Error('Edições incompatíveis');
  const lastA = history1?.history.find(h => h.ano === year);
  const lastB = history2?.history.find(h => h.ano === year);
  const meta = (info: DiagnosisComparisonResult['school_1'], name: string, uf: string|null|undefined, last: typeof lastA): ReportSchoolMeta => ({
    codigo_inep: info.codigo_inep,
    nome_escola: name,                          // NOME REAL
    uf: uf ?? null,                             // NÃO cair para localizacao ("Urbana"/"Rural") — não é UF
    cidade: info.info.localizacao ?? null,
    tipo_escola: info.info.tipo_escola,
    porte_label: info.info.porte != null ? (PORTE_LABEL[info.info.porte] ?? String(info.info.porte)) : null,
    nota_media: last?.nota_media ?? null,
    ranking_brasil: last?.ranking_brasil ?? null,
    ranking_uf: last?.ranking_uf ?? null,
    overall_health: info.overall_health ?? null,
  });
  const history: ComparisonYearRow[] = (comparison?.comparison ?? []).map((y) => ({
    ano: y.ano,
    a_media: y.escola1?.nota_media ?? null, a_rank: y.escola1?.ranking ?? null,
    b_media: y.escola2?.nota_media ?? null, b_rank: y.escola2?.ranking ?? null,
  }));
  return {
    generatedAt: new Date(),
    baseYear: diagnosis.school_1.info.ano,
    schoolA: meta(diagnosis.school_1, args.nameA, args.ufA, lastA),
    schoolB: meta(diagnosis.school_2, args.nameB, args.ufB, lastB),
    diagnosis,
    history,
  };
}
