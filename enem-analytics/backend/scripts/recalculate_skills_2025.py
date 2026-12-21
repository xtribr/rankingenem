"""Gera uma candidata local, nunca uma carga. python -m scripts.recalculate_skills_2025"""

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import numpy as np
import pandas as pd

from data.national_skills import read_national_skills
from scripts.audit_skills_2025 import AREAS, MINIMUM, RAW_DIR, load_sources
from scripts.skill_scoring_2025 import AreaScores, checked_positions, load_maps
from scripts.update_enem_year import (
    DATA_DIR, DEFAULT_REPORT_DIR, INEP_RAW_PRESENCE_COLUMNS, INEP_RAW_SCORE_COLUMNS,
    INEP_RAW_VALID_REDACTION_STATUS,
)


def cohort(db, results, codes):
    present = ' AND '.join(f"{c}='1'" for c in INEP_RAW_PRESENCE_COLUMNS)
    scores = ' AND '.join(f'isfinite(try_cast({c} AS DOUBLE))' for c in INEP_RAW_SCORE_COLUMNS)
    fields = ','.join(f'CO_PROVA_{a},TX_RESPOSTAS_{a},TX_GABARITO_{a}' for a in AREAS)
    mapped = ' AND '.join(f'CO_PROVA_{a} IN (SELECT unnest(?))' for a in AREAS)
    db.execute(f"""
        CREATE TEMP TABLE elegiveis AS
        SELECT CO_ESCOLA AS cod, NU_ANO, NU_SEQUENCIAL, TP_LINGUA, {fields},
               ({mapped}) IS TRUE AS completo
        FROM read_csv(?, delim=';', encoding='latin-1', header=true, all_varchar=true)
        WHERE CO_ESCOLA IS NOT NULL AND {present} AND {scores}
          AND TP_STATUS_REDACAO=? AND NU_NOTA_REDACAO::DOUBLE>0
    """, [*(sorted(codes[a]) for a in AREAS), str(results), INEP_RAW_VALID_REDACTION_STATUS])
    if db.execute("""
        SELECT count(*)<>count(DISTINCT NU_SEQUENCIAL) OR bool_or(NU_ANO IS DISTINCT FROM '2025')
        FROM elegiveis
    """).fetchone()[0]:
        raise ValueError('Edição incorreta ou identificação não única dos participantes')
    db.execute("""
        CREATE TEMP TABLE universo AS
        SELECT cod, count(*) AS n, count(*) FILTER (completo) AS mapeados
        FROM elegiveis GROUP BY cod HAVING count(*)>=?
    """, [MINIMUM])
    if db.execute('''SELECT count(*) FROM universo FULL JOIN ranking USING(cod)
                     WHERE n IS DISTINCT FROM participantes OR n IS NULL''').fetchone()[0]:
        raise ValueError('Participantes por escola divergem do ranking')
    db.execute('''CREATE TEMP TABLE candidatas AS
                  SELECT cod, n, row_number() OVER (ORDER BY cod)-1 AS idx
                  FROM universo WHERE n=mapeados''')
    schools = db.execute('SELECT cod,n FROM candidatas ORDER BY idx').fetchall()
    if not schools:
        raise ValueError('Nenhuma escola com cobertura integral')
    return tuple(zip(*schools))


def score_area(db, area, schools, expected, maps):
    scores = AreaScores(area, schools)
    language = 'TP_LINGUA' if area == 'LC' else "''"
    # Agrupar apenas dentro da coorte aprovada. Não exportar dados individuais.
    cur = db.execute(f"""
        SELECT CO_PROVA_{area} AS prova, {language} AS idioma, TX_GABARITO_{area} AS gab,
               idx, TX_RESPOSTAS_{area} AS resposta
        FROM elegiveis JOIN candidatas USING(cod) ORDER BY prova, idioma, gab, idx
    """)
    while rows := cur.fetchmany(50000):
        start = 0
        while start < len(rows):
            code, lang, key = group = rows[start][:3]
            end = start + 1
            while end < len(rows) and rows[end][:3] == group:
                end += 1
            if not key or (area, code, lang) not in maps:
                raise ValueError(f'Caderno, idioma ou gabarito ausente em {area}')
            pos = checked_positions(area, lang, key, maps[area, code, lang])
            batch = rows[start:end]
            indices = np.array([r[3] for r in batch])
            scores.add(indices, [r[4] or '' for r in batch], pos)
            start = end
    if not np.array_equal(scores.students, expected):
        raise ValueError(f'Participantes divergentes em {area}')
    return scores.frames()


def generate(db, output, raw=RAW_DIR, data=DATA_DIR):
    codes, maps = load_maps(raw / 'ITENS_PROVA_2025.csv')
    load_sources(db, data / 'enem_2018_2025_completo.csv', data / 'school_skills_2025.csv')
    schools, expected = cohort(db, raw / 'RESULTADOS_2025.csv', codes)
    print(f'{len(schools)} escolas; {sum(expected)} participantes', flush=True)
    local = output / 'school_skills_2025.csv'
    frames = []
    for area in AREAS:
        school, national = score_area(db, area, schools, expected, maps)
        print(area, len(school), 'registros', flush=True)
        school.to_csv(local, mode='a' if frames else 'x', index=False, header=not frames)
        frames.append(national)
        del school
    old = read_national_skills(data / 'habilidades_2025.csv')
    new = pd.concat(frames, ignore_index=True).merge(old[['area', 'skill_num', 'descricao']],
                                                    on=['area', 'skill_num'], validate='one_to_one')
    path = output / 'habilidades_2025.csv'
    new.sort_values(['area', 'skill_num']).to_csv(path, index=False)
    read_national_skills(path)
    return local, path


def main():
    from scripts.validate_skills_2025 import validate
    target = DEFAULT_REPORT_DIR / 'candidata_habilidades_2025'
    if target.exists():
        raise FileExistsError(f'Preserve ou mova a candidata existente antes de repetir: {target}')
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as tmp:
        output = Path(tmp)
        with duckdb.connect(config={'threads': 4, 'memory_limit': '2GB'}) as db:
            local, national = generate(db, output)
            report = validate(db, local, national)
        sources = [RAW_DIR / f'{f}_2025.csv' for f in ['RESULTADOS', 'ITENS_PROVA']]
        sources += [DATA_DIR / f for f in ['enem_2018_2025_completo.csv', local.name, national.name]]
        report['sha256'] = {}
        for path in [*sources, local, national]:
            label = ('entrada/' if path in sources else 'saida/') + path.name
            with path.open('rb') as f:
                report['sha256'][label] = hashlib.file_digest(f, 'sha256').hexdigest()
        text = json.dumps(report, indent=2, ensure_ascii=False)
        (output / 'validacao.json').write_text(text + '\n', encoding='utf-8')
        output.rename(target)
        print(text)


if __name__ == '__main__':
    main()
