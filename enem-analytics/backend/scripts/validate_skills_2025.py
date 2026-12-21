"""Validação da candidata em memória, sem escrita no Supabase."""

from scripts.audit_skills_2025 import AREAS, MINIMUM, RAW_DIR
from scripts.update_enem_year import DATA_DIR


def check_sample(db):
    """Segundo cálculo em SQL, sem reutilizar os mapas e as operações vetoriais."""
    db.execute('''CREATE TEMP TABLE amostra AS
        SELECT cod FROM candidatas WHERE idx%500=0 OR cod='23246847'
        UNION SELECT cod FROM (SELECT cod FROM candidatas ORDER BY n DESC, cod LIMIT 1)
    ''')
    db.execute('''CREATE TEMP TABLE itens AS
        SELECT CO_PROVA, CO_ITEM, SG_AREA, TP_LINGUA, CO_HABILIDADE::INTEGER AS skill_num,
               TX_GABARITO, (CO_POSICAO::INTEGER-1)%45+1 AS pos
        FROM read_csv(?, delim=';', all_varchar=true, encoding='latin-1')
        WHERE IN_ITEM_ABAN='0' AND TX_GABARITO IN ('A','B','C','D','E')
          AND NOT (SG_AREA='LC' AND CO_ITEM='158737')
    ''', [str(RAW_DIR / 'ITENS_PROVA_2025.csv')])
    for area in AREAS:
        errors = db.execute(f'''
            WITH control AS (
                SELECT cod, skill_num, count(*) AS n_avaliacoes,
                       count(DISTINCT NU_SEQUENCIAL) AS n_participantes,
                       count(DISTINCT CO_ITEM) AS n_itens,
                       count(*) FILTER (substr(TX_RESPOSTAS_{area},pos,1)=TX_GABARITO) AS n_acertos
                FROM elegiveis e JOIN amostra USING(cod)
                JOIN itens i ON e.CO_PROVA_{area}=i.CO_PROVA AND i.SG_AREA='{area}'
                    AND (i.TP_LINGUA IS NULL OR i.TP_LINGUA=e.TP_LINGUA)
                GROUP BY cod,skill_num
            ), actual AS (
                SELECT * FROM escolar JOIN amostra USING(cod) WHERE area='{area}'
            )
            SELECT count(*) FROM control c FULL JOIN actual a USING(cod,skill_num)
            WHERE (a.n_avaliacoes,a.n_acertos,a.n_participantes,a.n_itens)
              IS DISTINCT FROM (c.n_avaliacoes,c.n_acertos,c.n_participantes,c.n_itens)
        ''').fetchone()[0]
        if errors:
            raise ValueError(f'{area}: {errors} divergências na amostra de controle')
    return db.execute('SELECT count(*) FROM amostra').fetchone()[0]


def check_totals(db):
    for source, scale, tol in [('escolar', 100, 0.005001), ('nacional', 1, 0.000000501)]:
        errors = db.execute(f'''
            SELECT count(*) FROM {source} WHERE (
                ano=2025 AND area IN ('CN','CH','LC','MT') AND skill_num BETWEEN 1 AND 30
                AND n_acertos BETWEEN 0 AND n_avaliacoes AND n_participantes>0
                AND n_avaliacoes BETWEEN n_participantes AND n_participantes*n_itens
                AND n_itens BETWEEN 1 AND n_avaliacoes
                AND (n_participantes<{MINIMUM})=abaixo_corte AND (n_itens=1)=item_unico
                AND limite_inf_95 BETWEEN 0 AND performance
                AND limite_sup_95 BETWEEN performance AND {scale}
                AND abs(performance-{scale}.*n_acertos/n_avaliacoes)<={tol}
            ) IS NOT TRUE
        ''').fetchone()[0]
        if errors:
            raise ValueError(f'{source}: {errors} indicadores inconsistentes')
    if db.execute('''
        WITH grupos AS (
            SELECT cod,count(DISTINCT area) AS areas,max(n_participantes) AS max_n,
                   count(*) AS linhas,count(DISTINCT (area,skill_num)) AS chaves
            FROM escolar GROUP BY cod
        ) SELECT count(*) FROM grupos FULL JOIN candidatas USING(cod)
          WHERE areas IS DISTINCT FROM 4 OR n IS NULL OR max_n>n OR linhas<>chaves
    ''').fetchone()[0]:
        raise ValueError('Escola ausente, extra, duplicada ou sem as quatro áreas')
    if db.execute('''
        WITH pooled AS (
            SELECT area, skill_num, sum(n_avaliacoes) AS tentativas,
                   sum(n_acertos) AS acertos, sum(n_participantes) AS pessoas
            FROM escolar GROUP BY area, skill_num
        ) SELECT count(*) FROM pooled FULL JOIN nacional USING(area,skill_num)
          WHERE (tentativas,acertos,pessoas) IS DISTINCT FROM (n_avaliacoes,n_acertos,n_participantes)
    ''').fetchone()[0]:
        raise ValueError('Os totais escolares e nacionais não coincidem')


def sensitivity(db):
    """Mantém a coorte fixa e repõe apenas itens que o extrator anterior pontuaria."""
    db.execute("""CREATE TEMP TABLE excluidos AS
        SELECT SG_AREA AS area, CO_PROVA, CO_HABILIDADE::INTEGER AS skill_num,
               (CO_POSICAO::INTEGER-1)%45+1 AS pos
        FROM read_csv(?, delim=';', all_varchar=true, encoding='latin-1')
        WHERE IN_ITEM_ABAN='1' OR (SG_AREA='LC' AND CO_ITEM='158737')
    """, [str(RAW_DIR / 'ITENS_PROVA_2025.csv')])
    # Em LC, o único item em quarentena é comum aos dois idiomas (posição > 5).
    if db.execute("SELECT count(*) FROM excluidos WHERE area='LC' AND pos<=5").fetchone()[0]:
        raise ValueError('Rever o tratamento de idioma na análise de sensibilidade')
    queries = []
    for a in AREAS:
        queries.append(f"""
            SELECT area, skill_num, substr(TX_RESPOSTAS_{a},pos,1) AS resposta,
                   substr(TX_GABARITO_{a},pos+{5 if a == 'LC' else 0},1) AS chave
            FROM elegiveis JOIN candidatas USING(cod)
            JOIN excluidos ON CO_PROVA_{a}=CO_PROVA AND area='{a}'
        """)
    result = db.execute(f"""
        WITH extras AS (
            SELECT area, skill_num, count(*) AS n, count(*) FILTER(resposta=chave) AS acertos
            FROM ({' UNION ALL '.join(queries)}) WHERE chave IN ('A','B','C','D','E') GROUP BY ALL
        )
        SELECT area, skill_num, n AS reposicoes, round(100*a.performance,4) AS anterior_pct,
               round(100.*(n_acertos+acertos)/(n_avaliacoes+n),4) AS so_filtro_pct,
               round(100.*n_acertos/n_avaliacoes,4) AS candidata_pct
        FROM extras JOIN nacional USING(area,skill_num) JOIN read_csv(?) a USING(area,skill_num)
        ORDER BY area,skill_num
    """, [str(DATA_DIR / 'habilidades_2025.csv')])
    columns = [d[0] for d in result.description]
    return [dict(zip(columns, row)) for row in result.fetchall()]


def validate(db, local, national):
    db.execute('''CREATE TEMP TABLE escolar AS SELECT codigo_inep::VARCHAR AS cod,
               * EXCLUDE (codigo_inep) FROM read_csv(?, types={'codigo_inep':'VARCHAR'})''', [str(local)])
    db.execute('CREATE TEMP TABLE nacional AS FROM read_csv(?)', [str(national)])
    check_totals(db)
    sample = check_sample(db)
    db.execute('''CREATE TEMP TABLE anterior AS SELECT codigo_inep AS cod, area, skill_num, performance
               FROM read_csv(?, types={'codigo_inep':'VARCHAR'})''', [str(DATA_DIR / local.name)])
    summary = db.execute('''
        SELECT count(DISTINCT cod) AS escolas, count(*) AS registros,
               sum(n_avaliacoes) AS avaliacoes, sum(n_acertos) AS acertos,
               count(*) FILTER (abaixo_corte) AS menos_de_dez,
               count(*) FILTER (item_unico) AS um_item,
               count(*) FILTER (abaixo_corte OR item_unico) AS revisar,
               count(*) FILTER (limite_sup_95-limite_inf_95>50) AS amplitude_maior_50_pp
        FROM escolar
    ''')
    report = dict(zip([d[0] for d in summary.description], summary.fetchone()))
    report['participantes'] = db.execute('SELECT sum(n) FROM candidatas').fetchone()[0]
    report['escolas_excluidas'] = db.execute('SELECT count(*) FROM universo WHERE n<>mapeados').fetchone()[0]
    report['amostra_conferida'] = sample
    report['sensibilidade'] = sensitivity(db)
    report['comparacao_escolar'] = {}
    for area, common, mad, p95, big in db.execute('''
        WITH deltas AS (
            SELECT area,abs(e.performance-a.performance) AS delta FROM escolar e
            JOIN anterior a USING(cod,area,skill_num)
        ) SELECT area,count(*),round(avg(delta),4),round(quantile_cont(delta,0.95),4),
                 count(*) FILTER(delta>=4.999999) FROM deltas GROUP BY area ORDER BY area
    ''').fetchall():
        report['comparacao_escolar'][area] = {'pares': common, 'media_abs_pp': mad,
                                              'p95_abs_pp': p95, 'pelo_menos_5_pp': big}
    if db.execute('''SELECT count(*) FROM escolar ANTI JOIN anterior USING(cod,area,skill_num)''').fetchone()[0]:
        raise ValueError('A candidata tem habilidades sem correspondência na base anterior')
    report['comparacao_nacional'] = [dict(zip(['area','habilidade','participantes','delta_pp'], row))
        for row in db.execute('''
            SELECT area,skill_num,n_participantes,round(100*(n.performance-a.performance),4) AS delta
            FROM nacional n JOIN read_csv(?) a USING(area,skill_num)
            ORDER BY abs(delta) DESC,area,skill_num LIMIT 5
        ''', [str(DATA_DIR / national.name)]).fetchall()]
    report['baixa_cobertura_nacional'] = db.execute('''
        SELECT area,skill_num,n_participantes,n_itens FROM nacional
        WHERE n_participantes<(SELECT sum(n)/2 FROM candidatas) ORDER BY area,skill_num
    ''').fetchall()
    return report
