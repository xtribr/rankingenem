-- Cruzar duas edições nas mesmas escolas, incluindo o limite de 120 registros.
WITH codigos AS (SELECT codigo_inep FROM school_skills WHERE ano=2024 AND EXISTS
    (SELECT FROM school_skills s WHERE s.codigo_inep=school_skills.codigo_inep AND s.ano=2025)
    GROUP BY codigo_inep ORDER BY codigo_inep LIMIT 48)
SELECT jsonb_agg(s ORDER BY s.ano DESC,s.area,s.skill_num)
FROM school_skills s JOIN codigos USING (codigo_inep) GROUP BY s.codigo_inep;
