"""Reconciliação offline de 2025. Executar com python -m scripts.audit_skills_2025."""

import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

import duckdb

from scripts.update_enem_year import (
    DATA_DIR, DEFAULT_REPORT_DIR, DEFAULT_STAGING_DIR, INEP_RAW_MIN_PARTICIPANTS,
    INEP_RAW_PRESENCE_COLUMNS, INEP_RAW_SCORE_COLUMNS, INEP_RAW_VALID_REDACTION_STATUS,
)

AREAS = ('CN', 'CH', 'LC', 'MT')
MINIMUM = INEP_RAW_MIN_PARTICIPANTS
RAW_DIR = DEFAULT_STAGING_DIR / 'microdados_enem_2025' / 'DADOS'


def item_codes(path: Path) -> dict[str, set[str]]:
    """Só considerar cadernos com mapa completo, inclusive as duas opções de LC."""
    positions = defaultdict(set)
    with path.open(encoding='latin-1', newline='') as f:
        for row in csv.DictReader(f, delimiter=';'):
            key = (row['SG_AREA'], row['CO_PROVA'])
            position = (int(row['CO_POSICAO']), row['TP_LINGUA'])
            if position in positions[key] or not 1 <= int(row['CO_HABILIDADE']) <= 30:
                raise ValueError(f'Item inválido ou duplicado: {key}, {position}')
            positions[key].add(position)
    codes = {a: set() for a in AREAS}
    for (area, code), actual in positions.items():
        start = {'CN': 91, 'MT': 136, 'CH': 46, 'LC': 1}[area]
        expected = {(p, lang) for p in range(start, start + 45)
                    for lang in (('0', '1') if p <= 5 else ('',))}
        if not code or actual != expected:
            raise ValueError(f'Mapa incompleto: {area}/{code}')
        codes[area].add(code)
    if not all(codes.values()):
        raise ValueError('Área sem cadernos')
    return codes


def load_sources(db, ranking: Path, skills: Path):
    db.execute("""
        CREATE TEMP TABLE ranking AS
        SELECT codigo_inep AS cod, nome_escola, qt_matriculas::DOUBLE AS participantes
        FROM read_csv(?, all_varchar=true)
        WHERE ano='2025'
    """, [str(ranking)])
    valid = db.execute("""
        SELECT count(*) > 0 AND count(*) = count(DISTINCT cod)
            AND bool_and(regexp_full_match(cod, '[0-9]{8}') AND trim(nome_escola) <> '')
            AND count(nome_escola) = count(*) FROM ranking
    """).fetchone()[0]
    if not valid:
        raise ValueError('Ranking vazio, sem nome, com código inválido ou duplicado')
    db.execute("""
        CREATE TEMP TABLE skills AS
        SELECT codigo_inep AS cod, count(*) AS linhas,
            sum(n_avaliacoes::BIGINT) AS avaliacoes,
            count(DISTINCT (area, skill_num::INTEGER)) AS chaves,
            count(*) FILTER (WHERE (
                ano='2025' AND regexp_full_match(codigo_inep, '[0-9]{8}')
                AND area IN ('CN','CH','LC','MT') AND skill_num::INTEGER BETWEEN 1 AND 30
                AND performance::DOUBLE BETWEEN 0 AND 100 AND n_avaliacoes::BIGINT > 0
            ) IS NOT TRUE) AS erros
        FROM read_csv(?, all_varchar=true) GROUP BY codigo_inep
    """, [str(skills)])
    if db.execute('SELECT count(*)=0 OR bool_or(erros>0 OR linhas<>chaves) FROM skills').fetchone()[0]:
        raise ValueError('Habilidades vazias, inválidas ou duplicadas')


def aggregate(db, results: Path, codes: dict[str, set[str]]):
    """Uma leitura de RESULTADOS. Não persiste identificadores nem respostas."""
    present = ' AND '.join(f"{c}='1'" for c in INEP_RAW_PRESENCE_COLUMNS)
    scores = ' AND '.join(f'try_cast({c} AS DOUBLE) IS NOT NULL' for c in INEP_RAW_SCORE_COLUMNS)
    fields = []
    for a in AREAS:
        lang = "AND TP_LINGUA IN ('0','1')" if a == 'LC' else ''
        key = ('(CASE WHEN TP_LINGUA=\'0\' THEN left(TX_GABARITO_LC,5) '
               'ELSE substr(TX_GABARITO_LC,6,5) END || substr(TX_GABARITO_LC,11))'
               if a == 'LC' else f'TX_GABARITO_{a}')
        fields.append(f"""
            CASE WHEN TP_PRESENCA_{a}='1' THEN CO_PROVA_{a} END AS prova_{a},
            CASE WHEN TP_PRESENCA_{a}='1' AND CO_PROVA_{a} IN (SELECT unnest(?))
                 AND length(TX_RESPOSTAS_{a})=45
                 AND length(TX_GABARITO_{a})={50 if a == 'LC' else 45} {lang}
                 THEN length(regexp_replace({key}, '[X*.]', '', 'g')) ELSE 0 END AS n_{a}
        """)
    # Agrupar antes de conferir códigos ausentes; os campos de prova são por área.
    db.execute(f"""
        CREATE TEMP TABLE grupos AS
        WITH base AS (
            SELECT CO_ESCOLA AS cod, NO_MUNICIPIO_ESC AS municipio, NU_ANO,
                ({present}) AS presente, ({scores}) AS notas,
                (TP_STATUS_REDACAO=? AND try_cast(NU_NOTA_REDACAO AS DOUBLE)>0) AS redacao,
                {','.join(fields)}
            FROM read_csv(?, delim=';', header=true, encoding='latin-1', all_varchar=true)
        )
        SELECT *, (presente AND notas AND redacao) IS TRUE AS elegivel,
            (n_CN>0 AND n_CH>0 AND n_LC>0 AND n_MT>0) AS completo,
            n_CN+n_CH+n_LC+n_MT AS avaliacoes, count(*) AS qtd
        FROM base GROUP BY ALL
    """, [INEP_RAW_VALID_REDACTION_STATUS, *(sorted(codes[a]) for a in AREAS), str(results)])
    if db.execute("""
        SELECT count(*)=0 OR bool_or(NU_ANO IS DISTINCT FROM '2025' OR
            (cod IS NOT NULL AND NOT regexp_full_match(cod, '[0-9]{8}'))) FROM grupos
    """).fetchone()[0]:
        raise ValueError('Resultados vazios, ano ou código de escola incorreto')
    db.execute("""
        CREATE TEMP TABLE escolas AS
        SELECT cod, min(municipio) AS municipio, sum(qtd * avaliacoes) AS esperado,
            sum(IF(presente,qtd,0)) AS presentes,
            sum(IF(presente AND NOT notas,qtd,0)) AS sem_notas,
            sum(IF(elegivel,qtd,0)) AS elegiveis,
            sum(IF(elegivel AND completo,qtd,0)) AS completos,
            sum(IF(elegivel AND avaliacoes>0,qtd,0)) AS com_alguma_area,
            sum(IF(NOT elegivel,qtd * avaliacoes,0)) AS fora_coorte
        FROM grupos WHERE cod IS NOT NULL GROUP BY cod
    """)


def reconcile(db, codes):
    for source, condition in [('ranking', 'elegiveis >= ?'),
                              ('skills', 'presentes >= ? AND esperado > 0')]:
        mismatches = db.execute(f"""
            SELECT count(*) FROM escolas FULL JOIN {source} USING(cod)
            WHERE ({condition}) IS TRUE <> ({source}.cod IS NOT NULL)
        """, [MINIMUM]).fetchone()[0]
        if mismatches:
            raise ValueError(f'{source}: {mismatches} escolas sem explicação nos microdados')
    if db.execute("""
        SELECT count(*) FROM escolas JOIN ranking USING(cod)
        WHERE elegiveis IS DISTINCT FROM participantes
    """).fetchone()[0]:
        raise ValueError('Contagem de participantes divergente do ranking')
    if db.execute("""
        SELECT count(*) FROM escolas JOIN skills USING(cod) WHERE esperado<>avaliacoes
    """).fetchone()[0]:
        raise ValueError('Total de avaliações por escola não reproduzido')

    # Não confundir respostas malformadas com códigos ausentes do mapa de itens.
    missing = {}
    for a in AREAS:
        invalid = db.execute(f"""
            SELECT sum(qtd) FROM grupos JOIN ranking USING(cod)
            WHERE elegivel AND (prova_{a} IS NULL OR
                (prova_{a} IN (SELECT unnest(?)) AND n_{a}=0))
        """, [sorted(codes[a])]).fetchone()[0]
        if invalid:
            raise ValueError(f'{a}: {invalid} participantes com caderno ou respostas inválidas')
        seen = db.execute(f"SELECT DISTINCT prova_{a} FROM grupos WHERE prova_{a} IS NOT NULL")
        missing[a] = sorted({row[0] for row in seen.fetchall()} - codes[a])
    rows = db.execute("""
        SELECT cod, municipio, presentes, sem_notas, elegiveis, completos, com_alguma_area,
            fora_coorte, coalesce(linhas,0), esperado
        FROM escolas LEFT JOIN skills USING(cod) WHERE presentes>=? ORDER BY cod
    """, [MINIMUM]).fetchall()
    counts, cities, coverage = Counter(), Counter(), Counter()
    flags, ranked, participants = [], [], []
    for cod, city, present, bad, eligible, complete, some, outside, lines, total in rows:
        counts['linhas_csv'] += lines
        if eligible < MINIMUM:
            status = 'so_habilidades' if lines else 'fora_de_ambos'
            if lines:
                counts['linhas_fora_ranking'] += lines
                counts['presentes_so_habilidades'] += present
                counts['elegiveis_so_habilidades'] += eligible
                counts['sem_nota_so_habilidades'] += bad
            flags.append((cod, status, 'fora_ranking'))
        else:
            ranked.append(cod)
            participants.append(f'{cod}:{eligible}')
            status = 'ambos' if lines else 'so_ranking'
            if not lines:
                cities[city] += 1
                counts['elegiveis_so_ranking'] += eligible
            counts['elegiveis_ranking'] += eligible
            counts['sem_mapa_em_nenhuma_area'] += eligible - some
            counts['mapa_parcial'] += some - complete
            counts['avaliacoes_fora_coorte'] += outside
            counts['escolas_com_avaliacoes_fora_coorte'] += int(outside > 0)
            counts['avaliacoes_escolas_ranking'] += total
            if complete == eligible:
                level = 'integral'
            elif not complete:
                level = 'nenhum_completo'
            elif complete < MINIMUM:
                level = 'abaixo_corte'
            else:
                level = 'parcial_com_minimo'
            coverage[level] += 1
            if level != 'integral':
                flags.append((cod, status, level))
        counts[status] += 1
    return {
        'ranking_sha256': hashlib.sha256('\n'.join(ranked).encode()).hexdigest(),
        'participantes_sha256': hashlib.sha256('\n'.join(participants).encode()).hexdigest(),
        'totais': dict(counts), 'cobertura_ranking': dict(coverage),
        'municipios_so_ranking': dict(cities), 'provas_ausentes': missing,
    }, flags


def audit(results: Path, items: Path, ranking: Path, skills: Path):
    codes = item_codes(items)
    with duckdb.connect(config={'threads': 4, 'memory_limit': '2GB'}) as db:
        load_sources(db, ranking, skills)
        aggregate(db, results, codes)
        return reconcile(db, codes)


def main():
    summary, flags = audit(RAW_DIR / 'RESULTADOS_2025.csv', RAW_DIR / 'ITENS_PROVA_2025.csv',
                           DATA_DIR / 'enem_2018_2025_completo.csv', DATA_DIR / 'school_skills_2025.csv')
    DEFAULT_REPORT_DIR.mkdir(parents=True, exist_ok=True)
    report = json.dumps(summary, ensure_ascii=False, indent=2)
    (DEFAULT_REPORT_DIR / 'audit_skills_2025.json').write_text(report + '\n', encoding='utf-8')
    with (DEFAULT_REPORT_DIR / 'audit_skills_2025.csv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['codigo_inep', 'presenca_nas_bases', 'cobertura_cadernos'])
        writer.writerows(flags)
    print(report)


if __name__ == '__main__':
    main()
