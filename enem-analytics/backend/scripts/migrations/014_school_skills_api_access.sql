-- Leitura escolar somente pelo backend (perfil ativo + INEP correspondente ou admin).
-- A referência nacional pública é um agregado independente, servido pelo FastAPI.
BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '30s';
ALTER TABLE public.school_skills ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.school_skills FROM PUBLIC, anon, authenticated;
REVOKE ALL ON SEQUENCE public.school_skills_id_seq FROM PUBLIC, anon, authenticated;
DROP POLICY IF EXISTS school_skills_select ON public.school_skills;

-- A API lê a autorização em profiles. RLS por linha não impede alterar campos da
-- própria linha. Cadastro e gestão de perfis passam pela API com service_role.
REVOKE INSERT, UPDATE, DELETE, TRUNCATE, TRIGGER, REFERENCES ON public.profiles
    FROM PUBLIC, anon, authenticated;
DO $$
DECLARE client text;
BEGIN
    FOREACH client IN ARRAY ARRAY['anon','authenticated'] LOOP
        IF has_table_privilege(client,'public.school_skills','SELECT,INSERT,UPDATE,DELETE,TRUNCATE,TRIGGER,REFERENCES')
           OR has_any_column_privilege(client,'public.school_skills','SELECT,INSERT,UPDATE,REFERENCES')
           OR has_sequence_privilege(client,'public.school_skills_id_seq','SELECT,USAGE,UPDATE')
           OR has_table_privilege(client,'public.profiles','INSERT,UPDATE,DELETE,TRUNCATE,TRIGGER,REFERENCES')
           OR has_any_column_privilege(client,'public.profiles','INSERT,UPDATE,REFERENCES') THEN
            RAISE EXCEPTION 'Permissão direta residual: %', client;
        END IF;
    END LOOP;
    IF NOT (SELECT rolbypassrls FROM pg_roles WHERE rolname='service_role')
       OR NOT has_table_privilege('service_role','public.school_skills','SELECT')
       OR EXISTS (SELECT FROM unnest(ARRAY['SELECT','INSERT','UPDATE','DELETE']) AS p(priv)
                  WHERE NOT has_table_privilege('service_role','public.profiles',p.priv)) THEN
        RAISE EXCEPTION 'Permissões insuficientes para a API';
    END IF;
END $$;
NOTIFY pgrst, 'reload schema';
COMMIT;
