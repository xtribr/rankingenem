'use client';

import { useQuery } from '@tanstack/react-query';
import { api } from '@/lib/api';
import { visible } from '@/lib/skill-evidence';
import { Explorer } from '@/components/skills/Explorer';

export default function SkillsPage() {
  const { data, isError, isLoading, refetch } = useQuery({
    queryKey: ['national-skills'],
    queryFn: () => api.getAllSkills(),
    retry: 1,
  });
  const rows = data?.skills.filter((s) => visible(s, data.ano)) ?? [];
  return (
    <div className="x-page">
      <h1>Habilidades do ENEM</h1>
      <p className="mb-6 mt-1 text-slate-600">
        Explore os acertos por área e confira quantos itens sustentam cada resultado.
      </p>
      {isLoading ? (
        <p role="status">Carregando habilidades…</p>
      ) : isError || !data ? (
        <p role="alert">
          Referência indisponível.{' '}
          <button className="underline" onClick={() => refetch()}>
            Tentar novamente
          </button>
        </p>
      ) : rows.length ? (
        <Explorer rows={rows} year={data.ano} national />
      ) : (
        <p>Não há indicadores com evidência publicada para {data.ano}.</p>
      )}
    </div>
  );
}
