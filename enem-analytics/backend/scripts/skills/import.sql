-- Somente pelo pacote validado. Usar conexão de sessão e psql -X.
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL search_path = pg_catalog, pg_temp;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '6min';
SET LOCAL row_security = off; -- aborta se a política ocultar linhas; não concede BYPASSRLS
SET LOCAL work_mem = '64MB';
\ir staging.sql
CREATE TEMP TABLE refs (ano int,area text,skill_num int,descricao text NOT NULL,
    PRIMARY KEY (ano,area,skill_num)) ON COMMIT DROP;
CREATE TEMP TABLE ranking_esperado (codigo_inep varchar(8) PRIMARY KEY, participantes int NOT NULL) ON COMMIT DROP;
\copy refs FROM 'refs.csv' WITH (FORMAT csv, HEADER MATCH)
\copy ranking_esperado FROM 'expected.csv' WITH (FORMAT csv, HEADER MATCH)
\copy pg_temp.school_skills_stage FROM 'candidate.csv' WITH (FORMAT csv, HEADER MATCH)
ANALYZE pg_temp.school_skills_stage;
LOCK TABLE public.enem_results IN SHARE MODE;
DO $$ BEGIN
    IF EXISTS (SELECT FROM ranking_esperado e FULL JOIN
        (SELECT codigo_inep,num_participantes FROM public.enem_results WHERE ano=2025) r USING(codigo_inep)
        WHERE e.codigo_inep IS NULL OR r.codigo_inep IS NULL OR e.participantes IS DISTINCT FROM r.num_participantes)
    THEN RAISE EXCEPTION 'códigos ou participantes divergentes'; END IF;
END $$;
\if :{?confirmar_2025}
SELECT :'confirmar_2025'='PUBLICAR_2712233' AS autorizado \gset
\else
\set autorizado false
\endif
\if :autorizado
\ir promote.sql
\ir receipt.sql
\echo RECIBO_2025 :recibo
COMMIT;
\echo CARGA_CONFIRMADA
\else
ROLLBACK;
\echo SIMULACAO_SEM_PROMOCAO
\endif
