'use client';
import { useState } from 'react';
import { areaKeys, areas, pairedSkills, pct, pp, skillId } from '@/lib/skill-evidence';
import { useSchoolSkills } from './SchoolEvidence';
import { SkillDetails } from './Explorer';

export function SkillComparison({ a, b, year }: { a: string; b: string; year: number }) {
  const first = useSchoolSkills(a, year);
  const second = useSchoolSkills(b, year);
  const [area, setArea] = useState('');
  const [all, setAll] = useState(false);
  const pairs = first.data && second.data ? pairedSkills(first.data, second.data) : [];
  const selected = pairs.filter((x) => !area || x.left.area === area);
  const error = [first.error, second.error].some((e) => e && (e as { status?: number }).status !== 404);
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-4 sm:p-6">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold text-slate-900">Habilidades em comum · {year}</h2>
        <select
          className="x-control"
          aria-label="Área da comparação"
          value={area}
          onChange={(e) => {
            setArea(e.target.value);
            setAll(false);
          }}
        >
          <option value="">Todas as áreas</option>
          {areaKeys.map((k) => (
            <option key={k} value={k}>
              {areas[k]}
            </option>
          ))}
        </select>
      </div>
      {first.isLoading || second.isLoading ? (
        <p role="status">Conferindo indicadores…</p>
      ) : error ? (
        <p role="alert">
          Consulta indisponível.{' '}
          <button
            className="underline"
            onClick={() => {
              first.refetch();
              second.refetch();
            }}
          >
            Tentar novamente
          </button>
        </p>
      ) : !selected.length ? (
        <p>Sem dados comparáveis nas duas escolas para esta seleção.</p>
      ) : (
        <>
          <p className="mb-4 text-sm text-slate-600">
            {selected.length} indicadores {year < 2025 ? 'históricos' : 'comparáveis'}. Escola 1 menos
            Escola 2 em pontos percentuais. Indicadores ausentes ou descritivos ficam fora do cálculo.
          </p>
          {selected.slice(0, all ? undefined : 5).map(({ left, right, diff }) => (
            <details key={skillId(left)} className="border-t border-slate-200 text-sm">
              <summary className="cursor-pointer py-3 text-slate-700">
                <strong>{skillId(left)}</strong>
                <span className="ml-2">{left.descricao}</span>
                <span className="mt-2 flex flex-wrap gap-x-5 gap-y-1 tabular-nums">
                  <span>
                    Escola 1 <b>{pct(left.performance)}</b>
                  </span>
                  <span>
                    Escola 2 <b>{pct(right.performance)}</b>
                  </span>
                  <b className="text-sky-800">{pp(diff)}</b>
                </span>
              </summary>
              {[left, right].map((s, i) => (
                <div key={i} className="bg-slate-50 p-3">
                  <strong>Escola {i + 1}</strong>
                  <SkillDetails s={s} year={year} />
                </div>
              ))}
            </details>
          ))}
          {selected.length > 5 && (
            <button className="min-h-11 text-sm font-semibold text-sky-800" onClick={() => setAll(!all)}>
              {all ? 'Mostrar menos' : 'Ver todas as diferenças'}
            </button>
          )}
        </>
      )}
    </section>
  );
}
