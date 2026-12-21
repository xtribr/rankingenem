/** O contrato HTTP usa pontos percentuais e percentuais (0–100), inclusive nos limites. */
export const areas = { CN: 'Natureza', CH: 'Humanas', LC: 'Linguagens', MT: 'Matemática' };
export type Area = keyof typeof areas;
export const areaKeys = Object.keys(areas) as Area[];
export interface Skill {
  area: string;
  skill_num: number;
  descricao: string;
  performance: number;
  evidence?:
    | 'eligible'
    | 'pending_review'
    | 'single_item'
    | 'limited_reference'
    | 'legacy'
    | 'unverified'
    | 'suppressed';
  n_participantes?: number;
  n_itens?: number;
  n_avaliacoes?: number;
  n_acertos?: number;
  limite_inf_95?: number;
  limite_sup_95?: number;
  national_avg?: number | null;
  diff?: number | null;
  status?: 'above' | 'below' | 'equal';
}
export interface SkillReport {
  ano: number;
  codigo_inep: string;
  available_years?: number[];
  total_skills: number;
  comparable_skills?: number;
  worst_overall: Skill[];
  by_area: Record<string, Skill[]>;
  descriptive_only?: Skill[];
}
export const fmt = (n?: number | null, digits = 1) =>
  n == null || !Number.isFinite(n)
    ? '—'
    : n.toLocaleString('pt-BR', { minimumFractionDigits: digits, maximumFractionDigits: digits });
export const pct = (n?: number | null) => (Number.isFinite(n) ? `${fmt(n)}%` : '—');
export const pp = (n: number) => `${n >= 0.05 ? '+' : ''}${fmt(Math.abs(n) < 0.05 ? 0 : n)} p.p.`;
export const skillId = (s: Skill) => `${s.area} H${s.skill_num}`;
const percent = (n?: number | null): n is number => n != null && Number.isFinite(n) && n >= 0 && n <= 100;
export function visible(s: Skill, year: number) {
  if (!percent(s.performance) || s.evidence === 'suppressed' || (s.n_participantes ?? 10) < 10)
    return false;
  if (year < 2025) return true;
  const { n_participantes: n, n_itens: k, n_acertos: hits, n_avaliacoes: total } = s;
  return (
    !!n &&
    !!k &&
    !!total &&
    hits != null &&
    [n, k, total, hits].every(Number.isInteger) &&
    n >= 10 &&
    total >= n &&
    k >= 1 &&
    total >= k &&
    total <= n * k &&
    hits >= 0 &&
    hits <= total &&
    Math.abs((100 * hits) / total - s.performance) <= 0.05001 &&
    percent(s.limite_inf_95) &&
    percent(s.limite_sup_95) &&
    s.limite_inf_95 <= (100 * hits) / total + 0.0051 &&
    s.limite_sup_95 >= (100 * hits) / total - 0.0051
  );
}
export function comparable(s: Skill, year: number, national = false) {
  return (
    visible(s, year) &&
    (year < 2025
      ? !s.evidence || s.evidence === 'legacy'
      : s.evidence === 'eligible' && (s.n_itens ?? 0) > 1) &&
    (national ||
      (percent(s.national_avg) &&
        s.diff != null &&
        Number.isFinite(s.diff) &&
        Math.abs(s.performance - s.national_avg - s.diff) <= 0.051))
  );
}
export function evidenceLabel(s: Skill, year: number, national = false) {
  if (year < 2025) return 'Histórico';
  if (comparable(s, year, national)) return 'Comparável';
  if (s.evidence === 'pending_review') return 'Em revisão';
  if (s.n_itens === 1) return 'Item único';
  if (s.evidence === 'limited_reference') return 'Referência limitada';
  return 'Descritiva';
}
export function schoolRows(report: SkillReport) {
  const rows = Object.entries(report.by_area).flatMap(([area, skills]) =>
    skills.map((s) => ({ ...s, area })),
  );
  // Nunca confiar em diferenças eventualmente anexadas ao grupo descritivo.
  return rows
    .concat((report.descriptive_only ?? []).map((s) => ({ ...s, diff: null, national_avg: null })))
    .filter((s) => visible(s, report.ano));
}
export function pairedSkills(a: SkillReport, b: SkillReport) {
  if (a.ano !== b.ano || a.codigo_inep === b.codigo_inep) return [];
  const second = new Map(schoolRows(b).map((s) => [skillId(s), s]));
  return schoolRows(a)
    .flatMap((left) => {
      const right = second.get(skillId(left));
      return right &&
        comparable(left, a.ano) &&
        comparable(right, b.ano) &&
        left.national_avg === right.national_avg
        ? [{ left, right, diff: left.performance - right.performance }]
        : [];
    })
    .sort((x, y) => Math.abs(y.diff) - Math.abs(x.diff));
}
