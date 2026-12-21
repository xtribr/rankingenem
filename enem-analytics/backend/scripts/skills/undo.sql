-- Requer o recibo de uma carga confirmada. Qualquer alteração posterior impede a exclusão.
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL search_path = pg_catalog, pg_temp;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '6min';
SET LOCAL row_security = off;
LOCK TABLE public.school_skills IN SHARE ROW EXCLUSIVE MODE;
\ir receipt.sql
SELECT :'recibo' = :'recibo_confirmado' AS corresponde \gset
\if :corresponde
DO $$ DECLARE total bigint;
BEGIN
    DELETE FROM public.school_skills WHERE ano=2025;
    GET DIAGNOSTICS total=ROW_COUNT;
    IF total<>2712233 OR EXISTS (SELECT FROM public.school_skills WHERE ano=2025)
        THEN RAISE EXCEPTION 'reversão divergente'; END IF;
END $$;
COMMIT;
\echo REVERSAO_CONFIRMADA
\else
ROLLBACK;
DO $$ BEGIN RAISE EXCEPTION 'recibo divergente; edição preservada'; END $$;
\endif
