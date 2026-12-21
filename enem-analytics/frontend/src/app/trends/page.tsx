'use client';
import Link from 'next/link';
import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '@/lib/api';
import { fmt } from '@/lib/skill-evidence';

export default function TrendsPage() {
  const [sort, setSort] = useState('ranking');
  const { data, isError, refetch } = useQuery({
    queryKey: ['topSchools', 50],
    queryFn: () => api.getTopSchools(50),
  });
  if (isError)
    return (
      <p role="alert" className="x-page">
        Ranking indisponível.{' '}
        <button className="underline" onClick={() => refetch()}>
          Tentar novamente
        </button>
      </p>
    );
  if (!data)
    return (
      <p role="status" className="x-page">
        Carregando histórico…
      </p>
    );
  const rows = data.schools.map((s) => {
    const prior = s.history?.find((h) => h.ano === data.ano - 1)?.nota_media;
    const delta = prior == null || s.nota_media == null ? null : s.nota_media - prior;
    return { ...s, prior, delta };
  });
  if (sort !== 'ranking')
    rows.sort((a, b) =>
      a.delta == null
        ? b.delta == null
          ? 0
          : 1
        : b.delta == null
          ? -1
          : sort === 'up'
            ? b.delta - a.delta
            : a.delta - b.delta,
    );
  return (
    <div className="x-page">
      <h1>Tendências · ENEM {data.ano}</h1>
      <p className="mt-1 text-slate-600">
        Variação da média das {rows.length} primeiras escolas no ranking de {data.ano} em relação a{' '}
        {data.ano - 1}. A composição das turmas pode variar.
      </p>
      <section className="mt-6 overflow-hidden rounded-2xl border border-slate-200 bg-white">
        <div className="flex flex-wrap items-center justify-between gap-3 p-5">
          <b>{rows.filter((s) => s.delta != null).length} escolas nas duas edições</b>
          <select
            aria-label="Ordenar tendências"
            className="x-control"
            value={sort}
            onChange={(e) => setSort(e.target.value)}
          >
            <option value="ranking">Posição nacional</option>
            <option value="up">Maior variação</option>
            <option value="down">Menor variação</option>
          </select>
        </div>
        {rows.map((s) => (
          <Link
            key={s.codigo_inep}
            href={`/schools/${s.codigo_inep}`}
            className="flex items-center justify-between gap-3 border-t border-slate-100 px-5 py-4 text-sm hover:bg-sky-50"
          >
            <div>
              <b>
                {s.ranking}ª · {s.nome_escola}
              </b>
              <p className="mt-1 text-slate-600">
                {s.uf} · {data.ano - 1}: {fmt(s.prior)} · {data.ano}: {fmt(s.nota_media)}
              </p>
            </div>
            <strong className="shrink-0 text-right text-sky-800 tabular-nums">
              {s.delta == null ? 'Sem par' : `${s.delta >= 0.05 ? '+' : ''}${fmt(s.delta)} pts`}
            </strong>
          </Link>
        ))}
      </section>
    </div>
  );
}
