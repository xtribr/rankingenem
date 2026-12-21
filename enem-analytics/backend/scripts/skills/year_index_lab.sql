-- Experimento de leitura, não aplicar no destino. Não pressupõe o SQL da RPC.
BEGIN;
DO $$ BEGIN
    IF current_database()<>'ensaio' OR current_setting('cluster_name')<>'skills_lab' THEN
        RAISE EXCEPTION 'fora do laboratório';
    END IF;
END $$;
SET LOCAL lock_timeout='3s';
SET LOCAL statement_timeout='60s';
\timing on
CREATE INDEX lab_ano ON public.school_skills (ano);
SELECT pg_relation_size('lab_ano') AS indice_ano_bytes;
EXPLAIN (ANALYZE,BUFFERS) SELECT DISTINCT ano FROM public.school_skills ORDER BY ano DESC;
-- Com poucas edições, comparar com uma busca indexada por edição.
EXPLAIN (ANALYZE,BUFFERS) WITH RECURSIVE edicoes(ano) AS (
    SELECT max(ano) FROM public.school_skills
    UNION ALL
    SELECT prox.ano FROM edicoes e CROSS JOIN LATERAL (
        SELECT ano FROM public.school_skills WHERE ano<e.ano ORDER BY ano DESC LIMIT 1
    ) prox
) SELECT ano FROM edicoes WHERE ano IS NOT NULL ORDER BY ano DESC;
ROLLBACK;
SELECT to_regclass('public.lab_ano') IS NULL AS indice_removido;
