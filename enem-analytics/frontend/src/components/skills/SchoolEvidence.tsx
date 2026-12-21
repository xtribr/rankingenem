'use client';

import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ArrowRight } from 'lucide-react';
import { api, type DiagnosisResult } from '@/lib/api';
import { comparable, fmt, pct, pp, schoolRows, skillId } from '@/lib/skill-evidence';
import { Explorer } from './Explorer';

export function useSchoolSkills(code: string, year?: number) {
  return useQuery({
    queryKey: ['school-skills', code, year],
    queryFn: () => api.getSchoolSkills(code, 30, year),
    enabled: !!code,
    retry: false,
  });
}

export function SchoolEvidence({ code, latest }: { code: string; latest: number }) {
  const base = useSchoolSkills(code);
  const [year, setYear] = useState<number>();
  const selected = useSchoolSkills(year == null || year === base.data?.ano ? '' : code, year);
  const query = year == null || year === base.data?.ano ? base : selected;
  const data = query.data;
  const rows = data ? schoolRows(data) : [];
  const years = [...new Set([...(base.data?.available_years ?? []), base.data?.ano, latest])]
    .filter((n): n is number => !!n)
    .sort((a, b) => b - a);
  const selector = (
    <select
      className="x-control"
      aria-label="Edição das habilidades"
      value={year ?? base.data?.ano ?? latest}
      onChange={(e) => setYear(Number(e.target.value))}
    >
      {years.map((y) => (
        <option key={y} value={y}>
          ENEM {y}
        </option>
      ))}
    </select>
  );
  const missing = (query.error as { status?: number } | null)?.status === 404;
  if (!data || !rows.length)
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-5">
        {base.data && selector}
        <p className="my-3" role="status">
          {query.isLoading
            ? 'Carregando resultados…'
            : missing || data
              ? 'Sem dados publicáveis para esta edição. Isso não significa zero acertos.'
              : 'Não foi possível consultar os indicadores.'}
        </p>
        {query.isError && !missing && (
          <button className="x-control" onClick={() => query.refetch()}>
            Tentar novamente
          </button>
        )}
      </div>
    );
  return (
    <>
      {data.ano !== latest && (
        <p className="mb-3 text-sm text-amber-900">
          Habilidades de {data.ano}. As notas do painel são de {latest}.
        </p>
      )}
      <Explorer key={data.ano} year={data.ano} rows={rows} selector={selector} />
    </>
  );
}

export function DiagnosisEvidence({
  code,
  latest,
  diagnosis,
  open,
}: {
  code: string;
  latest: number;
  diagnosis?: DiagnosisResult;
  open: () => void;
}) {
  const { data } = useSchoolSkills(code);
  const report = data?.ano === latest ? data : undefined;
  const rows = report ? schoolRows(report).filter((s) => comparable(s, latest)) : [];
  const gaps = rows
    .filter((s) => s.diff! < 0)
    .sort((a, b) => a.diff! - b.diff!)
    .slice(0, 3);
  const observed =
    latest >= 2025 &&
    diagnosis?.school_info?.ano === latest &&
    diagnosis.skill_evidence === 'observed' &&
    rows.length > 0;
  return (
    <section className="mb-6 rounded-2xl border border-slate-200 bg-white p-5">
      <h3 className="font-semibold text-lg">Habilidades · ENEM {latest}</h3>
      <p className="mt-1 text-sm text-slate-600">
        {observed
          ? `${fmt(rows.length, 0)} indicadores comparáveis. ${gaps.length ? 'Maiores diferenças abaixo da referência nacional.' : 'Nenhum percentual abaixo da referência.'} Verifique a seleção de itens antes de priorizar uma intervenção.`
          : latest < 2025
            ? 'Edição histórica sem contagens por habilidade.'
            : 'Sem evidência observada suficiente para o diagnóstico desta edição.'}
      </p>
      {observed &&
        gaps.map((s) => (
          <div
            key={skillId(s)}
            className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3 text-sm"
          >
            <b>{skillId(s)}</b>
            <span className="basis-52 grow">{s.descricao}</span>
            <span>
              Escola {pct(s.performance)} · Brasil {pct(s.national_avg)}
            </span>
            <b>{pp(s.diff!)}</b>
          </div>
        ))}
      <button
        className="mt-3 inline-flex min-h-11 items-center gap-2 text-sm font-semibold text-sky-800"
        onClick={open}
      >
        Consultar evidência por habilidade <ArrowRight size={16} />
      </button>
    </section>
  );
}
