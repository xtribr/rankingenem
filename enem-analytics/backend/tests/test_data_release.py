import asyncio
import json
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

from data.national_skills import get_skills_df, read_national_skills
from data.release import ROOT, verify


def test_release_matches_backend():
    manifest = verify()
    assert manifest['prediction_year'] == manifest['results_year'] + 1
    assert f"data/habilidades_{manifest['results_year']}.csv" in manifest['sha256']
    assert not any('school_skills_' in path for path in manifest['sha256'])


@pytest.fixture
def image(tmp_path):
    # Only link immutable files. Tests replace links, never write through them.
    manifest = json.loads((ROOT / 'data/release.json').read_text())
    for name in [*manifest['sha256'], 'data/release.json']:
        dest = tmp_path / name
        dest.parent.mkdir(exist_ok=True)
        dest.symlink_to(ROOT / name)
    return tmp_path


def test_missing_current_skills_blocks_build(image):
    (image / 'data/habilidades_2025.csv').unlink()
    with pytest.raises(ValueError, match='habilidades_2025.csv'):
        verify(image)


def test_modified_model_blocks_build_without_deserialization(image):
    model = image / 'models/prediction_mt.joblib'
    model.unlink()
    model.write_bytes(b'not the published model')
    with pytest.raises(ValueError, match='prediction_mt.joblib'):
        verify(image)


@pytest.mark.parametrize('column,value', [('ano', 2024), ('performance', 73), ('skill_num', 2)])
def test_invalid_national_skills(tmp_path, column, value):
    df = get_skills_df(2025).copy()
    df.loc[0, column] = value
    path = tmp_path / 'habilidades_2025.csv'
    df.to_csv(path, index=False)
    with pytest.raises(ValueError):
        read_national_skills(path)


def school_row(year):
    return dict(ano=year, area='CH', skill_num=1, performance=40.0, descricao='H1')


def call_route(monkeypatch, rows, year=None):
    from api.routes import schools

    query = MagicMock()
    query.select.return_value = query.eq.return_value = query
    query.not_.is_.return_value = query.order.return_value = query.limit.return_value = query
    query.execute.return_value.data = rows
    client = MagicMock()
    client.table.return_value = query
    monkeypatch.setattr(schools, 'get_supabase_store', lambda: client)
    monkeypatch.setattr(schools, 'get_available_years', lambda code: [])
    result = asyncio.run(schools.get_school_skills('00000000', ano=year, limit=10, _=None))
    if year is None:
        query.order.assert_called_once_with('ano', desc=True)
    return result


def test_default_never_combines_school_years(monkeypatch):
    from api.routes import schools

    # Candidata com evidência: a referência sem denominadores não é comparável.
    national = get_skills_df(2025).copy()
    national.loc[(national.area == 'CH') & (national.skill_num == 1), 'performance'] = 0.301
    national['n_avaliacoes'] = 1_000_000
    national['n_participantes'] = 500_000
    national['n_acertos'] = (national.performance * 1_000_000).round().astype(int)
    national['n_itens'] = 2
    national['limite_inf_95'], national['limite_sup_95'] = 0, 1
    monkeypatch.setattr(schools, 'get_skills_df', lambda year: national if year == 2025 else None)
    current = dict(school_row(2025), n_avaliacoes=20, n_participantes=10, n_acertos=8,
                   n_itens=2, limite_inf_95=0, limite_sup_95=90)
    result = call_route(monkeypatch, [current, school_row(2024)])
    assert result['ano'] == 2025
    assert result['total_skills'] == 1
    assert result['worst_overall'][0]['national_avg'] == 30.1


@pytest.mark.parametrize('year', [None, 2024])
def test_previous_year_keeps_its_own_reference(monkeypatch, year):
    result = call_route(monkeypatch, [school_row(2024)], year)
    assert result['ano'] == 2024
    assert result['available_years'] == [2024]
    assert result['by_area']['CH'][0]['national_avg'] == 31.9
    assert result['worst_overall'][0]['diff'] == 8.1


def test_missing_reference_does_not_use_another_edition(monkeypatch):
    with pytest.raises(HTTPException) as error:
        call_route(monkeypatch, [school_row(2023)])
    assert error.value.status_code == 503


def test_explicit_missing_school_year_does_not_fall_back(monkeypatch):
    with pytest.raises(HTTPException) as error:
        call_route(monkeypatch, [], 2025)
    assert error.value.status_code == 404
