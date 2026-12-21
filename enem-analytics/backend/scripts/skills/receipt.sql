-- Impressão digital das linhas efetivamente inseridas, inclusive IDs e timestamps.
SET LOCAL TIME ZONE 'UTC';
SET LOCAL DateStyle = 'ISO, YMD';
WITH escolas AS (
    SELECT codigo_inep, count(*) AS n,
        encode(sha256(convert_to(string_agg(to_jsonb(s)::text,E'\n' ORDER BY id),'UTF8')),'hex') AS assinatura
    FROM public.school_skills s WHERE ano=2025 GROUP BY codigo_inep
)
SELECT sum(n)=2712233 AND count(*)=22874 AS volume_ok,
       encode(sha256(convert_to(string_agg(assinatura,'' ORDER BY codigo_inep),'UTF8')),'hex') AS recibo
FROM escolas \gset
SELECT 1/(:'volume_ok'::boolean::int) AS volume_conferido;
