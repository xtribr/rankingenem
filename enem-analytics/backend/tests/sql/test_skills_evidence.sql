-- Apenas no PostgreSQL descartável de scripts/skills/test_local.sh
DO $$ BEGIN
    IF (SELECT count(*) FROM public.school_skills WHERE ano=2024 AND performance=42.12
        AND n_participantes IS NULL AND id=1)<>1 THEN RAISE EXCEPTION 'histórico alterado'; END IF;
    IF NOT (SELECT relrowsecurity FROM pg_class WHERE oid='public.school_skills'::regclass)
        THEN RAISE EXCEPTION 'RLS desabilitada'; END IF;
END $$;
BEGIN;
\i /tmp/staging.sql
INSERT INTO pg_temp.school_skills_stage VALUES
    ('10000001',2025,'CN',1,50,20,10,10,2,12.5,87.5,false,false),
    ('10000002',2025,'CN',1,50,10,5,10,1,10,90,false,true),
    ('10000003',2025,'MT',21,50,2,1,2,1,0,100,true,true);
DO $$ BEGIN
    BEGIN
        UPDATE pg_temp.school_skills_stage SET item_unico=false WHERE n_itens=1;
        RAISE EXCEPTION 'sinalização inválida aceita';
    EXCEPTION WHEN check_violation THEN NULL; END;
    BEGIN
        INSERT INTO pg_temp.school_skills_stage SELECT * FROM pg_temp.school_skills_stage;
        RAISE EXCEPTION 'duplicata aceita';
    EXCEPTION WHEN unique_violation THEN NULL; END;
END $$;
INSERT INTO public.school_skills (codigo_inep,nome_escola,area,skill_num,ano,performance,
    n_avaliacoes,n_acertos,n_participantes,n_itens,limite_inf_95,limite_sup_95)
SELECT codigo_inep,'Teste',area,skill_num,ano,performance,n_avaliacoes,n_acertos,
       n_participantes,n_itens,limite_inf_95,limite_sup_95
FROM pg_temp.school_skills_stage WHERE NOT abaixo_corte;
DO $$ DECLARE change_sql text; BEGIN
    IF (SELECT count(*) FROM public.school_skills WHERE ano=2025)<>2 THEN
        RAISE EXCEPTION 'corte incorreto'; END IF;
    FOREACH change_sql IN ARRAY ARRAY['n_participantes=NULL','n_participantes=9',
        'n_itens=0','n_acertos=100','performance=90','limite_inf_95=60',
        'limite_sup_95=NULL','area=''XX''','skill_num=31','ano=2024'] LOOP
        BEGIN
            EXECUTE 'UPDATE public.school_skills SET ' || change_sql || ' WHERE ano=2025';
            RAISE EXCEPTION 'aceitou %',change_sql;
        EXCEPTION WHEN check_violation THEN NULL; END;
    END LOOP;
END $$;
ROLLBACK;
DO $$ BEGIN
    IF to_regclass('pg_temp.school_skills_stage') IS NOT NULL OR
        (SELECT count(*) FROM public.school_skills)<>1 THEN RAISE EXCEPTION 'rollback falhou'; END IF;
END $$;
BEGIN;
\i /tmp/staging.sql
COMMIT;
DO $$ BEGIN
    IF to_regclass('pg_temp.school_skills_stage') IS NOT NULL THEN RAISE EXCEPTION 'stage persistiu'; END IF;
END $$;
