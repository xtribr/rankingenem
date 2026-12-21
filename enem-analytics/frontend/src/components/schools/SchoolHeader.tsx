import Link from 'next/link';
import { ArrowLeft, ArrowUpRight } from 'lucide-react';
import type { SchoolDetail } from '@/lib/api';
import { comparable, fmt, schoolRows } from '@/lib/skill-evidence';
import { useSchoolSkills } from '@/components/skills/SchoolEvidence';

export default function SchoolHeader({ school, open }: { school: SchoolDetail; open: () => void }) {
  const { data, isLoading } = useSchoolSkills(school.codigo_inep);
  const latest = school.historico.at(-1);
  const previous = school.historico.at(-2);
  const rows = data ? schoolRows(data) : [];
  const common = data ? rows.filter((s) => comparable(s, data.ano)).length : 0;
  const delta =
    latest?.nota_media != null && previous?.nota_media != null
      ? latest.nota_media - previous.nota_media
      : null;
  return (
    <header className="overflow-hidden rounded-2xl border border-slate-200 bg-white">
      <div className="bg-[#061927] px-5 pb-6 pt-4 text-white sm:px-7">
        <div className="mb-4 flex items-center justify-between gap-2 text-sm">
          <Link
            href="/schools"
            className="inline-flex min-h-10 items-center gap-2 text-sky-200 hover:underline"
          >
            <ArrowLeft size={16} />
            Escolas
          </Link>
          <strong className="text-sky-200">ENEM {latest?.ano}</strong>
        </div>
        <h1 className="max-w-4xl text-xl font-semibold tracking-tight sm:text-3xl">
          {school.nome_escola}
        </h1>
        <p className="mt-2 text-sm text-slate-300">
          {[school.uf, school.tipo_escola, `INEP ${school.codigo_inep}`].filter(Boolean).join(' · ')}
        </p>
      </div>
      <dl className="grid grid-cols-2 gap-x-3 gap-y-5 px-5 py-5 text-sm text-slate-600 tabular-nums sm:px-7 lg:grid-cols-4">
        <div>
          <dt>Média geral</dt>
          <dd className="x-figure">{fmt(latest?.nota_media)}</dd>
          {delta != null && (
            <dd>
              {delta > 0 ? '+' : ''}
              {fmt(delta)} pts vs. {previous?.ano}
            </dd>
          )}
        </div>
        <div>
          <dt>Posição nacional</dt>
          <dd className="x-figure">
            {latest?.ranking_brasil ? `${fmt(latest.ranking_brasil, 0)}ª` : '—'}
          </dd>
          {latest?.ranking_uf && <dd>{fmt(latest.ranking_uf, 0)}ª na UF</dd>}
        </div>
        <div>
          <dt>Redação</dt>
          <dd className="x-figure">{fmt(latest?.nota_redacao)}</dd>
          <dd>pontos</dd>
        </div>
        <div>
          <dt>Habilidades {data?.ano}</dt>
          <dd>
            <button
              onClick={open}
              className="flex flex-wrap items-center gap-x-2 text-left text-sky-800 hover:underline"
            >
              <span className="x-figure text-sky-800!">
                {isLoading ? '…' : rows.length ? `${common}/${rows.length}` : 'Consultar'}
              </span>
              <ArrowUpRight size={18} />
              <span className="w-full">
                {rows.length ? (data && data.ano < 2025 ? 'históricas' : 'comparáveis') : 'Ver evidência'}
              </span>
            </button>
          </dd>
        </div>
      </dl>
    </header>
  );
}
