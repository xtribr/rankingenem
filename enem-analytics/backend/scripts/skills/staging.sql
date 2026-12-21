-- Executar DENTRO da transação da futura carga, na mesma sessão do COPY.
-- Ordem das colunas = school_skills_2025.csv. Não escreve em public.
CREATE TEMP TABLE school_skills_stage (
    codigo_inep varchar(8) NOT NULL CHECK (codigo_inep ~ '^[0-9]{8}$'),
    ano integer NOT NULL CHECK (ano=2025),
    area varchar(2) NOT NULL CHECK (area IN ('CH','CN','LC','MT')),
    skill_num integer NOT NULL CHECK (skill_num BETWEEN 1 AND 30),
    performance numeric NOT NULL CHECK (performance BETWEEN 0 AND 100),
    n_avaliacoes integer NOT NULL CHECK (n_avaliacoes>0),
    n_acertos integer NOT NULL CHECK (n_acertos BETWEEN 0 AND n_avaliacoes),
    n_participantes integer NOT NULL CHECK (n_participantes BETWEEN 1 AND n_avaliacoes),
    n_itens integer NOT NULL CHECK (n_itens BETWEEN 1 AND n_avaliacoes),
    limite_inf_95 numeric NOT NULL CHECK (limite_inf_95 BETWEEN 0 AND performance),
    limite_sup_95 numeric NOT NULL CHECK (limite_sup_95 BETWEEN performance AND 100),
    abaixo_corte boolean NOT NULL CHECK (abaixo_corte=(n_participantes<10)),
    item_unico boolean NOT NULL CHECK (item_unico=(n_itens=1)),
    CHECK (n_avaliacoes<=n_participantes::bigint*n_itens),
    CHECK (abs(performance-100::numeric*n_acertos/nullif(n_avaliacoes,0))<=0.005),
    CHECK (performance=round(performance,2) AND limite_inf_95=round(limite_inf_95,2)
           AND limite_sup_95=round(limite_sup_95,2)),
    PRIMARY KEY (codigo_inep,ano,area,skill_num)
) ON COMMIT DROP;
ALTER TABLE pg_temp.school_skills_stage ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON pg_temp.school_skills_stage FROM PUBLIC;
