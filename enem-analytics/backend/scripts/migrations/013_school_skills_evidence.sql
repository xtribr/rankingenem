-- Apenas estrutura. Conferir scripts/skills/preflight.sql primeiro. Não importa dados.
BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '60s';
DO $$
BEGIN
    IF NOT (SELECT relrowsecurity FROM pg_class WHERE oid='public.school_skills'::regclass) THEN
        RAISE EXCEPTION 'school_skills: RLS precisa estar habilitada';
    END IF;
    IF pg_get_serial_sequence('public.school_skills','id') IS NULL OR NOT EXISTS (
        SELECT FROM pg_attribute WHERE attrelid='public.school_skills'::regclass
        AND attname='id' AND (atthasdef OR attidentity<>'')
    ) THEN
        RAISE EXCEPTION 'school_skills: revisar geração automática de id';
    END IF;
    IF NOT EXISTS (
        SELECT FROM pg_constraint c WHERE c.conrelid='public.school_skills'::regclass
        AND c.contype IN ('u','p') AND c.convalidated AND NOT c.condeferrable
        AND (SELECT array_agg(a.attname::text ORDER BY a.attname)
             FROM pg_attribute a WHERE a.attrelid=c.conrelid AND a.attnum=ANY(c.conkey))
            = ARRAY['ano','area','codigo_inep','skill_num']
    ) THEN
        RAISE EXCEPTION 'school_skills: chave única por escola, área, habilidade e ano ausente';
    END IF;
END $$;

-- Sem DEFAULT ou UPDATE nas evidências: o histórico não possui esses denominadores.
ALTER TABLE public.school_skills
    ADD COLUMN n_avaliacoes integer,
    ADD COLUMN n_acertos integer,
    ADD COLUMN n_participantes integer,
    ADD COLUMN n_itens integer,
    ADD COLUMN limite_inf_95 numeric(5,2),
    ADD COLUMN limite_sup_95 numeric(5,2),
    ADD CONSTRAINT school_skills_evidence_check CHECK ((
        CASE WHEN ano < 2025 THEN
            num_nonnulls(n_avaliacoes,n_acertos,n_participantes,n_itens,limite_inf_95,limite_sup_95)=0
        ELSE
            codigo_inep ~ '^[0-9]{8}$' AND btrim(nome_escola)<>''
            AND area IN ('CH','CN','LC','MT') AND skill_num BETWEEN 1 AND 30
            -- A política de SELECT histórica permite leitura direta. Suprimir na origem.
            AND n_participantes>=10 AND n_itens BETWEEN 1 AND n_avaliacoes
            AND n_avaliacoes BETWEEN n_participantes AND n_participantes::bigint*n_itens
            AND n_acertos BETWEEN 0 AND n_avaliacoes
            AND abs(performance - 100::numeric*n_acertos/nullif(n_avaliacoes,0))<=0.005
            AND limite_inf_95 BETWEEN 0 AND performance
            AND limite_sup_95 BETWEEN performance AND 100
        END
    ) IS TRUE);
COMMIT;
