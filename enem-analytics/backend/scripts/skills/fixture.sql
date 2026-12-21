-- Apenas no contêiner de ensaio. Projeção de enem_results usada na carga.
CREATE TABLE public.enem_results (
    codigo_inep varchar(8), ano int, nome_escola varchar(255) NOT NULL,
    num_participantes integer NOT NULL, PRIMARY KEY (codigo_inep,ano)
);
COPY public.enem_results FROM '/tmp/ranking.csv' WITH (FORMAT csv, HEADER MATCH);
ANALYZE public.enem_results;
-- Histórico de volume equivalente, não representa o desempenho real de 2024.
WITH schools AS (
    SELECT codigo_inep, nome_escola, row_number() OVER (ORDER BY codigo_inep) AS pos
    FROM public.enem_results WHERE ano=2024
)
INSERT INTO public.school_skills(codigo_inep,nome_escola,area,skill_num,ano,performance)
SELECT codigo_inep,nome_escola,(ARRAY['CH','CN','LC','MT'])[1+i%4],1+i/4,2024,(pos+i)%101
FROM schools CROSS JOIN generate_series(0,13) AS i
WHERE (pos-1)*14+i < 305227;
ANALYZE public.school_skills;
