"""Cenários sintéticos: não dependem de microdados nem de credenciais."""

import csv
import hashlib

import pytest

pytest.importorskip('duckdb')  # Ferramenta offline, não instalada na imagem da API.
from scripts.audit_skills_2025 import AREAS, audit


def write(path, header, rows, raw=False):
    with path.open('w', newline='', encoding='latin-1' if raw else 'utf-8') as f:
        writer = csv.writer(f, delimiter=';' if raw else ',')
        writer.writerow(header.split())
        writer.writerows(rows)
    return path


def participant(code, *, missing=(), valid=True):
    row = [code, 'Belém', 2025, 1 if valid else 4, 600 if valid else 0, 0]
    for area in AREAS:
        # LC: a opção 0 tem um item anulado, a opção 1 não.
        key = 'X' + 'A' * 49 if area == 'LC' else 'A' * 45
        row.extend([1, 500, '9999' if area in missing else area, 'A' * 45, key])
    return row


@pytest.fixture
def sources(tmp_path):
    items = []
    for area, start in [('CN', 91), ('CH', 46), ('MT', 136), ('LC', 1)]:
        for pos in range(start, start + 45):
            for lang in (['0', '1'] if pos <= 5 else ['']):
                items.append([area, area, pos, lang, 1])
    item_file = write(tmp_path / 'items.csv', 'SG_AREA CO_PROVA CO_POSICAO TP_LINGUA CO_HABILIDADE',
                      items, raw=True)
    header = 'CO_ESCOLA NO_MUNICIPIO_ESC NU_ANO TP_STATUS_REDACAO NU_NOTA_REDACAO TP_LINGUA'
    for a in AREAS:
        header += f' TP_PRESENCA_{a} NU_NOTA_{a} CO_PROVA_{a} TX_RESPOSTAS_{a} TX_GABARITO_{a}'
    rows = ([participant('10000001')] * 9 + [participant('10000001', valid=False)]
            + [participant('10000002', missing=AREAS)] * 10
            + [participant('10000003')] * 9 + [participant('10000003', missing=('MT',))]
            + [participant('10000004')] * 10 + [participant('10000004', valid=False)])
    results = write(tmp_path / 'results.csv', header, rows, raw=True)
    ranking = write(tmp_path / 'ranking.csv', 'ano codigo_inep nome_escola qt_matriculas',
                    [(2025, code, 'Escola', 10) for code in ('10000002', '10000003', '10000004')])
    # Denominadores consolidados em uma linha por escola para testar o total, não acertos.
    skills = write(tmp_path / 'skills.csv', 'codigo_inep ano area skill_num performance n_avaliacoes',
                   [('10000001', 2025, 'CN', 1, 50, 1790),
                    ('10000003', 2025, 'CN', 1, 50, 1745),
                    ('10000004', 2025, 'CN', 1, 50, 1969)])
    return results, item_file, ranking, skills


def test_reconcile_filters_missing_books_and_partial_coverage(sources):
    report, flags = audit(*sources)
    assert flags == [('10000001', 'so_habilidades', 'fora_ranking'),
                     ('10000002', 'so_ranking', 'nenhum_completo'),
                     ('10000003', 'ambos', 'abaixo_corte')]
    assert report['municipios_so_ranking'] == {'Belém': 1}
    assert report['provas_ausentes'] == {a: ['9999'] for a in AREAS}
    assert report['totais']['avaliacoes_fora_coorte'] == 179
    assert report['totais']['mapa_parcial'] == 1
    assert report['totais']['sem_mapa_em_nenhuma_area'] == 10
    assert report['cobertura_ranking']['integral'] == 1
    key = b'10000002:10\n10000003:10\n10000004:10'
    assert report['participantes_sha256'] == hashlib.sha256(key).hexdigest()


@pytest.mark.parametrize('source,old,new,error', [
    (0, '2025', '2024', 'ano'),
    (1, 'CN;CN;91;', 'CN;CN;92;', 'duplicado'),
    (2, '10000002', '10000009', 'sem explicação'),
    (2, 'Escola,10', 'Escola,11', 'participantes'),
    (3, '1790', '1791', 'avaliações'),
    (3, '2025', '2024', 'Habilidades'),
    (3, ',50,', ',101,', 'Habilidades'),
])
def test_reject_inconsistent_sources(sources, source, old, new, error):
    path = sources[source]
    path.write_bytes(path.read_bytes().replace(old.encode(), new.encode(), 1))
    with pytest.raises(ValueError, match=error):
        audit(*sources)
