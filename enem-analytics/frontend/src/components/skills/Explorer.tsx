'use client';

import { useState, type ReactNode } from 'react';
import { ChevronDown, Info, Search } from 'lucide-react';
import {
  areaKeys,
  areas,
  comparable,
  evidenceLabel,
  fmt,
  pct,
  pp,
  skillId,
  type Skill,
} from '@/lib/skill-evidence';

const fold = (s: string) =>
  s
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .trim();

export function SkillDetails({ s, year }: { s: Skill; year: number }) {
  if (year < 2025) return <p>O histórico não informa contagens nem limites de 95%.</p>;
  return (
    <dl className="grid gap-3 grid-cols-2 sm:grid-cols-4 text-sm tabular-nums">
      {[
        ['Participantes', fmt(s.n_participantes, 0)],
        ['Itens distintos', fmt(s.n_itens, 0)],
        ['Acertos / respostas', `${fmt(s.n_acertos, 0)} / ${fmt(s.n_avaliacoes, 0)}`],
        ['Limites de 95%', `${pct(s.limite_inf_95)} a ${pct(s.limite_sup_95)}`],
      ].map(([name, value]) => (
        <div key={name}>
          <dt className="text-xs text-slate-600">{name}</dt>
          <dd className="mt-1 font-semibold">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

function SkillLine({ s, year, national }: { s: Skill; year: number; national: boolean }) {
  const ok = comparable(s, year, national);
  const reference = !national && ok;
  return (
    <details className="skill-row group">
      <summary className="skill-grid cursor-pointer list-none hover:bg-sky-50/60">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <strong className="text-sm">{skillId(s)}</strong>
            <span className={`text-xs font-medium ${ok ? 'text-teal-800' : 'text-amber-800'}`}>
              {evidenceLabel(s, year, national)}
            </span>
          </div>
          <p className="mt-1 text-sm text-slate-600 line-clamp-2 group-open:line-clamp-none">
            {s.descricao}
          </p>
        </div>
        <div className="skill-values tabular-nums">
          <div className="flex items-center gap-3">
            <div aria-hidden className="relative h-2 flex-1 rounded-sm bg-slate-100">
              <div className="h-full rounded-sm bg-[#139ED3]" style={{ width: `${s.performance}%` }} />
              {reference && (
                <span
                  className="absolute top-1/2 h-4 w-0.5 -translate-y-1/2 bg-[#061927]"
                  style={{ left: `${s.national_avg}%` }}
                />
              )}
            </div>
            <b className="min-w-15 text-right">{pct(s.performance)}</b>
          </div>
          {national ? (
            <>
              <span>
                {fmt(s.n_participantes, 0)}
                <small> pessoas</small>
              </span>
              <span>
                {fmt(s.n_itens, 0)}
                <small> {s.n_itens === 1 ? 'item' : 'itens'}</small>
              </span>
            </>
          ) : (
            <>
              <span>
                <small>Brasil </small>
                {reference ? pct(s.national_avg) : '—'}
              </span>
              <strong className="text-[#095e86]">{reference ? pp(s.diff!) : '—'}</strong>
            </>
          )}
        </div>
        <ChevronDown aria-hidden className="skill-chevron size-4 text-slate-500 group-open:rotate-180" />
      </summary>
      <div className="bg-slate-50 px-5 py-4 text-sm">
        <SkillDetails s={s} year={year} />
        {!ok && (
          <p className="mt-3 text-amber-900">
            Uso apenas descritivo. A evidência disponível não permite comparar este resultado.
          </p>
        )}
      </div>
    </details>
  );
}

export function Explorer({
  rows,
  year,
  national = false,
  selector,
}: {
  rows: Skill[];
  year: number;
  national?: boolean;
  selector?: ReactNode;
}) {
  const [area, setArea] = useState('');
  const [mode, setMode] = useState('all');
  const [search, setSearch] = useState('');
  const [sort, setSort] = useState(national ? 'low' : 'code');
  const valid = (s: Skill) => comparable(s, year, national);
  const selected = rows.filter((s) => !area || s.area === area);
  const count = selected.filter(valid).length;
  const filtered = selected
    .filter(
      (s) =>
        (mode === 'all' || valid(s) === (mode === 'eligible')) &&
        fold(`${skillId(s)} ${s.descricao}`).includes(fold(search)),
    )
    .sort((a, b) =>
      sort === 'low'
        ? a.performance - b.performance
        : sort === 'high'
          ? b.performance - a.performance
          : sort === 'diff'
            ? (valid(b) ? Math.abs(b.diff!) : -1) - (valid(a) ? Math.abs(a.diff!) : -1)
            : a.area.localeCompare(b.area) || a.skill_num - b.skill_num,
    );
  return (
    <section className="skill-explorer overflow-hidden rounded-2xl border border-slate-200 bg-white text-[#102b3e]">
      <header className="p-4 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-xl font-semibold tracking-tight">
            {national ? 'Referência nacional' : 'Acertos por habilidade'}
          </h2>
          {selector ?? <strong>ENEM {year}</strong>}
        </div>
        <p className="mt-1 text-sm text-slate-600">
          {national
            ? 'Participantes das escolas cobertas pelo ranking.'
            : 'Brasil: referência das escolas cobertas na mesma edição. Diferenças em pontos percentuais.'}
        </p>
        <div className="mt-5 flex flex-wrap gap-x-4 gap-y-1" aria-label="Filtrar por área" role="group">
          {[['', 'Todas as áreas'], ...areaKeys.map((a) => [a, areas[a]])].map(([key, name]) => (
            <button
              key={key}
              aria-pressed={area === key}
              className="min-h-11 border-b-2 border-transparent px-1 text-sm font-semibold text-slate-600 hover:text-sky-800 aria-pressed:border-sky-500 aria-pressed:text-sky-800"
              onClick={() => setArea(key)}
            >
              {name}
            </button>
          ))}
        </div>
        <div className="mt-4 flex h-2 gap-px overflow-hidden rounded-sm bg-slate-100" aria-hidden>
          {!!count && <span className="bg-[#0985b9]" style={{ flex: count }} />}
          {count < selected.length && (
            <span className="bg-[#ffc18a]" style={{ flex: selected.length - count }} />
          )}
        </div>
        <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-sm">
          <span>
            <b>{selected.length}</b> publicadas
          </span>
          <span className="text-sky-800">
            <b>{count}</b> {year < 2025 ? 'históricas' : 'comparáveis'}
          </span>
          <span className="text-amber-900">
            <b>{selected.length - count}</b> só descritivas
          </span>
        </div>
        <details className="mt-2 text-sm text-slate-600">
          <summary className="inline-flex cursor-pointer list-none items-center gap-2 py-2 font-medium text-sky-800">
            <Info size={16} />
            Como interpretar os resultados?
          </summary>
          <p className="max-w-3xl leading-6">
            {year < 2025
              ? 'Resultados históricos sem contagens ou limites estatísticos publicados.'
              : 'Com menos de dez participantes, o resultado é suprimido. Uma questão isolada, uma referência limitada ou uma revisão pendente impedem a comparação. Os limites de 95% descrevem a incerteza do percentual de acertos, não da nota TRI.'}{' '}
            Uma diferença não comprova domínio ou dificuldade. Ausência de dados não significa zero.
          </p>
        </details>
        <div className="mt-3 flex flex-wrap gap-2">
          <label className="relative flex min-w-0 flex-[2_1_220px] items-center">
            <Search className="absolute left-3 text-slate-500" size={17} />
            <input
              className="x-control w-full pl-10!"
              aria-label="Buscar habilidade"
              placeholder="Código ou descrição"
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </label>
          <select
            aria-label="Evidência"
            className="x-control flex-1"
            value={mode}
            onChange={(e) => {
              setMode(e.target.value);
              if (sort === 'diff') setSort('code');
            }}
          >
            <option value="all">Evidência</option>
            <option value="eligible">{year < 2025 ? 'Históricas' : 'Comparáveis'}</option>
            <option value="limited">Só descritivas</option>
          </select>
          <select
            aria-label="Ordenar habilidades"
            className="x-control flex-1"
            value={sort}
            onChange={(e) => setSort(e.target.value)}
          >
            <option value="code">Código</option>
            <option value="low">Menor acerto</option>
            <option value="high">Maior acerto</option>
            {!national && mode !== 'limited' && <option value="diff">Diferença</option>}
          </select>
        </div>
      </header>
      <div className="skill-grid bg-slate-50 text-xs font-semibold text-slate-600">
        <span role="status">
          {filtered.length} {filtered.length === 1 ? 'habilidade' : 'habilidades'} · abra para ver
          detalhes
        </span>
        <div className="skill-values">
          <span>{national ? 'Acertos' : 'Escola'}</span>
          <span>{national ? 'Participantes' : 'Brasil'}</span>
          <span>{national ? 'Itens' : 'Diferença'}</span>
        </div>
      </div>
      {filtered.map((s) => (
        <SkillLine key={skillId(s)} s={s} national={national} year={year} />
      ))}
      {!filtered.length && (
        <p className="p-6 text-sm">
          Nenhum indicador para estes filtros. Experimente outra área ou descrição.
        </p>
      )}
    </section>
  );
}
