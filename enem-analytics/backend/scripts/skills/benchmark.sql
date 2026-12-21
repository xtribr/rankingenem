ANALYZE public.school_skills;
SELECT pg_table_size('school_skills') AS tabela_bytes, pg_indexes_size('school_skills') AS indices_bytes,
       pg_total_relation_size('school_skills') AS total_bytes;
SELECT indexrelname,pg_relation_size(indexrelid) AS bytes FROM pg_stat_user_indexes
WHERE relname='school_skills' ORDER BY 1;
SELECT ano,count(*),count(DISTINCT codigo_inep),min(n_participantes) FROM school_skills GROUP BY ano;
-- Tempo do executor, sem transporte ou planejamento. Rodada inicial de aquecimento.
CREATE TEMP TABLE tempos (consulta text, ms numeric);
DO $$
DECLARE codigo text; tipo text; plano json; q text; rodada int;
BEGIN
FOR rodada IN 1..2 LOOP
    FOR codigo IN SELECT codigo_inep FROM enem_results WHERE ano=2025 AND EXISTS
        (SELECT FROM school_skills s WHERE s.codigo_inep=enem_results.codigo_inep AND s.ano=2025)
        ORDER BY md5(codigo_inep) LIMIT 200 LOOP
        FOR tipo,q IN SELECT * FROM (VALUES
            ('escola_ano','AND ano=2025'),('escola_ano_area','AND ano=2025 AND area=''MT'''),
            ('ultima','AND ano IS NOT NULL ORDER BY ano DESC LIMIT 120')) AS v(tipo,q) LOOP
            EXECUTE format('EXPLAIN (ANALYZE, TIMING OFF, FORMAT JSON) SELECT * FROM school_skills WHERE codigo_inep=%L %s', codigo,q) INTO plano;
            IF rodada=2 THEN INSERT INTO tempos VALUES(tipo,(plano->0->>'Execution Time')::numeric); END IF;
        END LOOP;
    END LOOP;
END LOOP;
END $$;
SELECT consulta,count(*),percentile_disc(0.5) WITHIN GROUP (ORDER BY ms) AS mediana_ms,
       percentile_disc(0.95) WITHIN GROUP (ORDER BY ms) AS p95_ms,max(ms) AS max_ms
FROM tempos GROUP BY consulta ORDER BY 1;
EXPLAIN (ANALYZE,BUFFERS) SELECT * FROM school_skills WHERE codigo_inep='11000058' AND ano=2025;
EXPLAIN (ANALYZE,BUFFERS) SELECT * FROM school_skills WHERE codigo_inep='11000058' AND ano=2025 AND area='MT';
EXPLAIN (ANALYZE,BUFFERS) SELECT * FROM school_skills WHERE codigo_inep='11000058' AND ano IS NOT NULL ORDER BY ano DESC LIMIT 120;
EXPLAIN (ANALYZE,BUFFERS) SELECT DISTINCT ano FROM school_skills ORDER BY ano DESC;
-- Mesma busca por edições usada no seletor da API, para escolas do histórico simulado.
CREATE TEMP TABLE medidas(t float, n integer);
DO $$ DECLARE r record; m json; BEGIN
FOR r IN SELECT codigo_inep FROM public.school_skills WHERE ano=2024 GROUP BY codigo_inep ORDER BY md5(codigo_inep) LIMIT 200 LOOP
 EXECUTE format('EXPLAIN (ANALYZE, FORMAT JSON) SELECT ano FROM public.school_skills WHERE codigo_inep=%L AND ano IN (2024,2025) ORDER BY ano,area,skill_num LIMIT 480',r.codigo_inep) INTO m;
 INSERT INTO medidas VALUES ((m->0->>'Execution Time')::float, (m->0->'Plan'->>'Actual Rows')::int);
END LOOP;
END $$;
SELECT count(*),percentile_cont(0.50) WITHIN GROUP (ORDER BY t) AS mediana_ms,
       percentile_cont(0.95) WITHIN GROUP (ORDER BY t) AS p95_ms, max(t) AS max_ms,avg(n) FROM medidas;
