-- Incluído na transação do ensaio e do importador; exige staging e referências.
DO $$ BEGIN
    IF NOT (SELECT relrowsecurity FROM pg_class WHERE oid='public.school_skills'::regclass)
       OR NOT EXISTS (SELECT FROM pg_constraint WHERE conrelid='public.school_skills'::regclass
                     AND conname='school_skills_evidence_check' AND convalidated)
       OR (SELECT count(*) FROM public.school_skills WHERE ano=2024) <> 305227 THEN
        RAISE EXCEPTION 'migração 013, RLS ou histórico divergente';
    END IF;
END $$;
DO $$ BEGIN
    IF (SELECT count(*) FROM public.enem_results WHERE ano=2025) <> 23167 OR
       (SELECT count(*) FROM refs WHERE ano=2025) <> 120 OR NOT (
       SELECT count(*)=2721455 AND count(DISTINCT s.codigo_inep)=22874
          AND count(*) FILTER (WHERE abaixo_corte)=9222
          AND sum(n_avaliacoes)=202075222 AND sum(n_acertos)=75862288
          AND count(*) FILTER (WHERE r.codigo_inep IS NULL OR r.nome_escola IS NULL OR btrim(r.nome_escola)=''
             OR r.num_participantes IS NULL OR n_participantes>r.num_participantes
             OR btrim(f.descricao)='' OR f.descricao IS NULL)=0
       FROM pg_temp.school_skills_stage s LEFT JOIN public.enem_results r USING (codigo_inep,ano)
       LEFT JOIN refs f USING (ano,area,skill_num)) THEN
        RAISE EXCEPTION 'candidata, referências ou ranking incompatíveis';
    END IF;
END $$;
LOCK TABLE public.school_skills IN SHARE ROW EXCLUSIVE MODE;
DO $$ BEGIN
    IF EXISTS (SELECT FROM public.school_skills WHERE ano=2025) THEN
        RAISE EXCEPTION 'edição já presente'; END IF;
END $$;
\echo PROMOCAO
INSERT INTO public.school_skills (codigo_inep,ano,nome_escola,area,skill_num,descricao,performance,
    n_avaliacoes,n_acertos,n_participantes,n_itens,limite_inf_95,limite_sup_95)
SELECT codigo_inep,ano,nome_escola,area,skill_num,descricao,performance,
    n_avaliacoes,n_acertos,n_participantes,n_itens,limite_inf_95,limite_sup_95
FROM pg_temp.school_skills_stage JOIN public.enem_results USING (codigo_inep,ano)
JOIN refs USING (ano,area,skill_num) WHERE NOT abaixo_corte;
\echo CONFERENCIA
DO $$ BEGIN
    IF (SELECT count(*) FROM public.school_skills WHERE ano=2025) <> 2712233 OR EXISTS (
        SELECT FROM pg_temp.school_skills_stage s
        JOIN public.enem_results r USING (codigo_inep,ano)
        JOIN refs f USING (ano,area,skill_num)
        LEFT JOIN public.school_skills p USING (codigo_inep,ano,area,skill_num)
        WHERE NOT s.abaixo_corte AND
        (p.nome_escola,p.descricao,p.performance,p.n_avaliacoes,p.n_acertos,p.n_participantes,
         p.n_itens,p.limite_inf_95,p.limite_sup_95) IS DISTINCT FROM
        (r.nome_escola,f.descricao,s.performance,s.n_avaliacoes,s.n_acertos,s.n_participantes,
         s.n_itens,s.limite_inf_95,s.limite_sup_95)
    ) THEN RAISE EXCEPTION 'diferença na promoção'; END IF;
END $$;
