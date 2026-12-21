"""Verificações locais em microdados sintéticos, sem dependência das bases reais."""

import csv

import numpy as np
import pytest

duckdb = pytest.importorskip('duckdb')
from scripts.recalculate_skills_2025 import AREAS, cohort
from scripts.skill_scoring_2025 import AreaScores, checked_positions, load_maps
from scripts.validate_skills_2025 import check_totals


def test_lc_uses_language_and_common_keys_and_rejects_new_conflict():
    for lang, letter in [('0', 'A'), ('1', 'B')]:
        items = [(str(i), 1, letter if i < 5 else 'C', True) for i in range(45)]
        key = 'AAAAABBBBB' + 'C' * 40
        assert len(checked_positions('LC', lang, key, items)) == 45
        with pytest.raises(ValueError, match='Novo conflito'):
            checked_positions('LC', lang, key[:-1] + 'D', items)
    with pytest.raises(ValueError, match='Língua'):
        checked_positions('LC', '2', key, items)


def test_quarantine_abandoned_and_known_conflict(tmp_path):
    path = tmp_path / 'items.csv'
    with path.open('w', newline='') as f:
        writer = csv.writer(f, delimiter=';')
        writer.writerow('SG_AREA CO_PROVA TP_LINGUA CO_POSICAO CO_ITEM CO_HABILIDADE TX_GABARITO IN_ITEM_ABAN'.split())
        for area, start in [('LC', 1), ('CH', 46), ('CN', 91), ('MT', 136)]:
            for pos in range(start, start + 45):
                for lang in (['0', '1'] if pos <= 5 else ['']):
                    item = '158737' if pos == 10 else str(pos)
                    writer.writerow([area, area, lang, pos, item, 1, 'B', int(pos == 11)])
    _, maps = load_maps(path)
    for key in ('B' * 50, 'B' * 14 + 'D' + 'B' * 35):
        positions = checked_positions('LC', '1', key, maps['LC', 'LC', '1'])
        assert len(positions) == 43
        assert not {9, 10} & {p[0] for p in positions}


def test_students_are_clusters_and_national_is_pooled_not_average_of_percentages():
    scores = AreaScores('CH', ['10000001', '10000002'])
    positions = [(0, 'a', 1, 'A'), (1, 'b', 1, 'C')]
    scores.add(np.array([0, 0, 1]), ['AC' + '.' * 43, 'AC' + '.' * 43, '.*' + '.' * 43], positions)
    scores.add(np.array([0]), ['A' * 45], positions[:1])
    school, national = scores.frames()
    assert list(school.performance) == [100, 0]
    assert list(school.n_participantes) == [3, 1]
    assert list(school.n_avaliacoes) == [5, 2]
    assert list(school.n_itens) == [2, 2]
    assert national.iloc[0].performance == round(5 / 7, 6)
    assert national.iloc[0].n_itens == 2
    assert national.iloc[0].n_participantes == 4
    assert national.iloc[0].abaixo_corte


def test_bound_does_not_narrow_with_more_items_for_the_same_people():
    scores = AreaScores('CN', ['10000001'])
    scores.add(np.zeros(100, dtype=int), ['AAA' + '.' * 42, 'BBB' + '.' * 42] * 50,
               [(0, 'a', 1, 'A'), (1, 'b', 2, 'A'), (2, 'c', 2, 'A')])
    school, _ = scores.frames()
    assert list(school.item_unico) == [True, False]
    assert list(school.limite_inf_95) == [36.42, 36.42]
    assert list(school.limite_sup_95) == [63.58, 63.58]


@pytest.mark.parametrize('bad', ['B' * 44, '?' * 45])
def test_malformed_response_stops_scoring(bad):
    with pytest.raises(ValueError):
        AreaScores('MT', ['10000001']).add(np.array([0]), [bad], [(0, 'a', 1, 'B')])


def test_cohort_requires_all_mapped_and_reconciles_counts(tmp_path):
    path = tmp_path / 'results.csv'
    header = 'CO_ESCOLA NU_SEQUENCIAL NU_ANO TP_LINGUA TP_STATUS_REDACAO NU_NOTA_REDACAO'
    for area in AREAS:
        header += f' TP_PRESENCA_{area} NU_NOTA_{area} CO_PROVA_{area} TX_RESPOSTAS_{area} TX_GABARITO_{area}'
    with path.open('w', newline='') as f:
        writer = csv.writer(f, delimiter=';')
        writer.writerow(header.split())
        for i in range(21):
            row = ['10000001' if i < 11 else '10000002', i, 2025, 0, 1, 0 if i == 10 else 600]
            for area in AREAS:
                row.extend([1, 500, 'BAM' if i == 20 and area == 'MT' else area, 'A', 'A'])
            writer.writerow(row)
    with duckdb.connect() as db:
        db.execute("CREATE TABLE ranking AS SELECT * FROM (VALUES ('10000001',10),('10000002',10)) t(cod,participantes)")
        assert cohort(db, path, {a: {a} for a in AREAS}) == (('10000001',), (10,))


def test_check_totals_detects_mismatched_national_counts():
    with duckdb.connect() as db:
        db.execute("CREATE TABLE candidatas AS SELECT '10000001' AS cod, 10 AS n")
        db.execute('''CREATE TABLE escolar AS SELECT '10000001' AS cod, unnest(['CN','CH','MT','LC']) AS area,
            1 AS skill_num, 2025 AS ano, 50 AS performance, 5 AS n_acertos, 10 AS n_avaliacoes,
            10 AS n_participantes, 1 AS n_itens, false AS abaixo_corte, true AS item_unico,
            0 AS limite_inf_95, 100 AS limite_sup_95''')
        db.execute('''CREATE TABLE nacional AS SELECT * REPLACE(0.5 AS performance,1 AS limite_sup_95)
                      FROM escolar''')
        check_totals(db)
        db.execute("UPDATE nacional SET n_acertos=6, performance=0.6 WHERE area='CN'")
        with pytest.raises(ValueError, match='totais'):
            check_totals(db)
