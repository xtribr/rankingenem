-- Exclusivo do contêiner descartável, sem acesso ao Supabase. Não é uma migration.
BEGIN;
SET LOCAL lock_timeout = '3s';
SET LOCAL statement_timeout = '5min';
SET LOCAL work_mem = '64MB';
DO $$ BEGIN
    IF current_database() NOT IN ('ensaio', 'falha') OR current_setting('cluster_name') <> 'skills_lab'
        THEN RAISE EXCEPTION 'fora do laboratório'; END IF;
END $$;
\i /tmp/staging.sql
CREATE TEMP TABLE refs (ano int,area text,skill_num int,descricao text NOT NULL,
    PRIMARY KEY (ano,area,skill_num)) ON COMMIT DROP;
COPY refs FROM '/tmp/refs.csv' WITH (FORMAT csv, HEADER MATCH);
SELECT clock_timestamp() AS inicio, pg_current_wal_insert_lsn() AS lsn \gset
\echo COPY
\timing on
COPY pg_temp.school_skills_stage FROM '/tmp/candidate.csv' WITH (FORMAT csv, HEADER MATCH);
ANALYZE pg_temp.school_skills_stage;
SELECT pg_total_relation_size('pg_temp.school_skills_stage') AS stage_bytes;
\echo VALIDACAO
\i /tmp/promote.sql
DO $$ BEGIN
    IF current_database()='falha' THEN RAISE EXCEPTION 'FALHA_INJETADA_ANTES_DO_COMMIT'; END IF;
END $$;
COMMIT;
\timing off
SELECT clock_timestamp()-:'inicio'::timestamptz AS duracao,
       pg_wal_lsn_diff(pg_current_wal_insert_lsn(),:'lsn'::pg_lsn) AS wal_bytes,
       to_regclass('pg_temp.school_skills_stage') IS NULL AS stage_descartada;
