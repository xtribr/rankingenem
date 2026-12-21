import Link from 'next/link';
import type { SchoolSummary } from '@/lib/api';
import { fmt } from '@/lib/skill-evidence';

export function MobileRanking({ rows, offset }: { rows: SchoolSummary[]; offset: number }) {
  return (
    <ol className="divide-y divide-slate-200 md:hidden">
      {rows.map((s, i) => (
        <li className="p-4" key={s.codigo_inep}>
          <Link
            className="flex items-start justify-between gap-3 text-sm font-semibold text-sky-800"
            href={`/schools/${s.codigo_inep}`}
          >
            <span className="min-w-0 wrap-anywhere">
              {offset + i + 1}. {s.nome_escola}
            </span>
            <span className="text-right text-base text-slate-950 tabular-nums">
              {fmt(s.ultima_nota, 2)}
              <small className="block text-xs font-normal text-slate-600">Média</small>
            </span>
          </Link>
          <p className="mt-1 text-xs text-slate-600">
            {[
              s.municipio,
              s.uf,
              s.tipo_escola,
              s.ultimo_ranking ? `${fmt(s.ultimo_ranking, 0)}ª no Brasil` : null,
            ]
              .filter(Boolean)
              .join(' · ')}
          </p>
          <details className="mt-1 text-sm">
            <summary className="py-3 font-medium text-sky-800">Notas e participantes</summary>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-xs text-slate-700 tabular-nums">
              {[
                ['Linguagens', fmt(s.media_lc, 2)],
                ['Humanas', fmt(s.media_ch, 2)],
                ['Natureza', fmt(s.media_cn, 2)],
                ['Matemática', fmt(s.media_mt, 2)],
                ['Redação', fmt(s.media_redacao, 2)],
                ['Participantes', fmt(s.qt_matriculas, 0)],
                ['INEP', s.codigo_inep],
                ['Localização', s.localizacao ?? '—'],
              ].map(([key, value]) => (
                <div key={key}>
                  <dt>{key}</dt>
                  <dd className="font-semibold">{value}</dd>
                </div>
              ))}
            </dl>
          </details>
        </li>
      ))}
    </ol>
  );
}
