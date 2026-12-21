"""Dry-run de elegibilidade, sem banco remoto. python -m scripts.skills.check_candidate"""

from collections import Counter
import hashlib
import json

import duckdb

from data.national_skills import read_national_skills
from data.skill_evidence import evidence
from scripts.update_enem_year import DATA_DIR, DEFAULT_REPORT_DIR


def check(folder=DEFAULT_REPORT_DIR / 'candidata_habilidades_2025'):
    report = json.loads((folder / 'validacao.json').read_text(encoding='utf-8'))
    local = folder / 'school_skills_2025.csv'
    national = folder / 'habilidades_2025.csv'
    ranking = DATA_DIR / 'enem_2018_2025_completo.csv'
    for key, path in [('entrada/', ranking), ('saida/', local), ('saida/', national)]:
        with path.open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != report['sha256'][key + path.name]:
                raise ValueError(f'Arquivo diferente do validado: {path.name}')
    refs = {(r['area'], r['skill_num']): evidence(r, national=True)[0]
            for r in read_national_skills(national).to_dict('records')}
    if 'suppressed' in refs.values():
        raise ValueError('Referência incompleta ou com contagens inválidas')
    counts, schools, comparable = Counter(), set(), set()
    with duckdb.connect(config={'threads': 3, 'memory_limit': '1GB'}) as db:
        cur = db.execute('''
            SELECT s.*,r.nome_escola,r.qt_matriculas
            FROM read_csv(?, types={'codigo_inep':'VARCHAR'}) s
            LEFT JOIN read_csv(?, types={'codigo_inep':'VARCHAR'}) r USING(codigo_inep,ano)
        ''', [str(local), str(ranking)])
        names = [col[0] for col in cur.description]
        while batch := cur.fetchmany(20000):
            for values in batch:
                row = dict(zip(names, values))
                code = row['codigo_inep']
                if (row['ano'] != 2025 or not (row['nome_escola'] or '').strip()
                        or len(row['nome_escola']) > 255 or not row['qt_matriculas']
                        or row['n_participantes'] > row['qt_matriculas']):
                    raise ValueError('Identificação ou número de participantes incompatível')
                schools.add(code)
                national_kind = refs[row['area'], row['skill_num']]
                kind, _ = evidence(row)
                if kind == 'suppressed':
                    if not row['abaixo_corte']:
                        raise ValueError('Evidência inválida acima do corte')
                    counts['suprimir'] += 1
                elif kind == national_kind == 'eligible':
                    counts['comparar'] += 1
                    comparable.add(code)
                else:
                    counts['descritivo'] += 1
    if counts.total() != report['registros'] or len(schools) != report['escolas']:
        raise ValueError('Quantidade de escolas ou registros não confere')
    return {'referencias': dict(Counter(refs.values())), 'escolares': dict(counts),
            'escolas_com_comparacao': len(comparable), 'escolas': len(schools)}


if __name__ == '__main__':
    print(json.dumps(check(), ensure_ascii=False, indent=2))
