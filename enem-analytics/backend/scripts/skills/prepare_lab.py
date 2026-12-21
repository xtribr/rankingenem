"""Valida a candidata e exporta duas projeções mínimas para o laboratório local."""
import json
import sys
from pathlib import Path

import duckdb

from scripts.skills.check_candidate import check
from scripts.update_enem_year import DATA_DIR, DEFAULT_REPORT_DIR


def prepare(target: Path):
    folder = DEFAULT_REPORT_DIR / 'candidata_habilidades_2025'
    result = check(folder)
    if result['escolares'] != {'comparar': 1302522, 'descritivo': 1409711, 'suprimir': 9222}:
        raise ValueError('Revisar a política e o volume da edição antes do ensaio')
    print(json.dumps(result))
    with duckdb.connect(config={'threads': 2}) as db:
        df = db.execute('''SELECT codigo_inep, ano, nome_escola, qt_matriculas::int AS num_participantes
            FROM read_csv(?, types={'codigo_inep':'VARCHAR'})
            WHERE ano=2025 OR (ano=2024 AND regexp_full_match(codigo_inep,'[0-9]{8}'))''',
            [str(DATA_DIR / 'enem_2018_2025_completo.csv')]).df()
        df.to_csv(target / 'ranking.csv', index=False)
        db.read_csv(str(folder / 'habilidades_2025.csv')).project(
            'ano,area,skill_num,descricao').write_csv(str(target / 'refs.csv'), header=True)


if __name__ == '__main__':
    prepare(Path(sys.argv[1]))
