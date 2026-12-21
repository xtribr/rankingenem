-- Executar no SQL Editor do projeto de destino. Não chama nextval nem lê respostas.
BEGIN READ ONLY;
SET LOCAL statement_timeout = '30s';
SELECT current_database(), current_user, current_setting('server_version'),
       c.relrowsecurity AS rls, c.relforcerowsecurity AS force_rls,
       pg_get_serial_sequence('public.school_skills','id') AS id_sequence,
       pg_total_relation_size(c.oid) AS bytes
FROM pg_class c WHERE c.oid='public.school_skills'::regclass;
SELECT a.attname, format_type(a.atttypid, a.atttypmod) AS tipo, a.attnotnull,
       a.attidentity, pg_get_expr(d.adbin,d.adrelid) AS valor_padrao
FROM pg_attribute a LEFT JOIN pg_attrdef d ON d.adrelid=a.attrelid AND d.adnum=a.attnum
WHERE a.attrelid='public.school_skills'::regclass AND a.attnum>0 AND NOT a.attisdropped
ORDER BY a.attnum;
SELECT conname, convalidated, pg_get_constraintdef(oid)
FROM pg_constraint WHERE conrelid='public.school_skills'::regclass;
SELECT indexname,indexdef FROM pg_indexes WHERE schemaname='public' AND tablename='school_skills';
SELECT policyname,roles,cmd,qual,with_check FROM pg_policies
WHERE schemaname='public' AND tablename='school_skills';
SELECT grantee, string_agg(privilege_type, ', ' ORDER BY privilege_type) AS permissoes
FROM information_schema.table_privileges WHERE table_schema='public' AND table_name='school_skills'
GROUP BY grantee;
SELECT last_value, max_value, increment_by, (SELECT max(id) FROM public.school_skills) AS maior_id
FROM pg_sequences WHERE format('%I.%I',schemaname,sequencename)::regclass =
    pg_get_serial_sequence('public.school_skills','id')::regclass;
SELECT ano, count(*) AS linhas, count(DISTINCT codigo_inep) AS escolas,
       count(*)-count(DISTINCT (codigo_inep,area,skill_num)) AS duplicadas
FROM public.school_skills GROUP BY ano ORDER BY ano;
COMMIT;
