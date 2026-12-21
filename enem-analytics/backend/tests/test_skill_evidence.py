import asyncio

import pandas as pd
import pytest
from fastapi import HTTPException

from api.routes import schools
from api.skill_report import national_item, school_report
from data.skill_evidence import comparable_national, evidence


def row(number=1, **overrides):
    base = dict(ano=2025, area='CH', skill_num=number, performance=50, descricao='Descrição',
                n_participantes=10, n_avaliacoes=20, n_acertos=10, n_itens=2,
                limite_inf_95=10, limite_sup_95=90)
    return {**base, **overrides}


def ref(number=1, **overrides):
    return {**row(number, performance=0.6, n_acertos=12, limite_inf_95=0.25, limite_sup_95=0.99),
            **overrides}


@pytest.mark.parametrize('bad', [dict(n_participantes=9, abaixo_corte=False), dict(n_acertos=None),
    dict(n_itens=0), dict(n_avaliacoes=30), dict(limite_sup_95=49), dict(n_acertos=11),
    dict(n_participantes=10.5), dict(limite_inf_95=float('nan'))])
def test_reject_weak_or_invalid_rows(bad):
    assert evidence(row(**bad)) == ('suppressed', {})


@pytest.mark.parametrize('area,number', [('CN',25), ('MT',22), ('LC',8), ('MT',21)])
def test_review_pending_does_not_enter_comparisons(area, number):
    df = pd.DataFrame([ref(number, area=area)])
    assert comparable_national(df).empty
    report = school_report([row(number, area=area)], df, 10)
    assert report['descriptive_only'][0]['evidence'] == 'pending_review'
    assert not report['worst_overall']
    assert not report['by_area'][area]


def test_filter_before_limit_and_never_emit_small_counts(monkeypatch):
    rows = [row(1, n_participantes=9, performance=0, n_acertos=0, limite_inf_95=0),
            row(2, n_itens=1, n_avaliacoes=10, n_acertos=1, performance=10), row(3)]
    df = pd.DataFrame([ref(1),ref(2),ref(3)])
    monkeypatch.setattr(schools, 'fetch_school_skills_from_supabase', lambda *a, **kw: rows)
    monkeypatch.setattr(schools, 'get_skills_df', lambda year: df)
    monkeypatch.setattr(schools, 'get_available_years', lambda code: [])
    result = asyncio.run(schools.get_school_skills('10000001', ano=2025, limit=1, _=None))
    assert result['total_skills'] == 2 and result['comparable_skills'] == 1
    assert result['worst_overall'] == result['by_area']['CH']
    assert result['worst_overall'][0]['skill_num'] == 3
    assert result['worst_overall'][0]['diff'] == -10
    only, = result['descriptive_only']
    assert only['skill_num'] == 2 and only['evidence'] == 'single_item'
    assert not {'diff','status','national_avg'} & only.keys()


def test_legacy_national_not_used_for_new_indicators():
    with pytest.raises(HTTPException) as exc:
        school_report([row()], pd.DataFrame([{'ano': 2025, 'area': 'CH'}]), 10)
    assert exc.value.status_code == 503


def test_national_limited_evidence_not_used_in_school_or_worst(monkeypatch):
    weak = ref(1, n_itens=1, n_avaliacoes=10, n_acertos=6)
    df = pd.DataFrame([weak, ref(2)])
    monkeypatch.setattr(schools, 'get_skills_df', lambda: df)
    monkeypatch.setattr(schools, 'get_skills_year', lambda: 2025)
    result = asyncio.run(schools.get_worst_skills(area='CH', limit=1, _=None))
    assert result['skills_by_area']['CH'][0]['skill_num'] == 2
    assert national_item(weak)['limite_inf_95'] == 25
    assert national_item(weak)['evidence'] == 'single_item'
    report = school_report([row()], df, 10)
    assert report['descriptive_only'][0]['evidence'] == 'limited_reference'
    assert report['comparable_skills'] == 0


def test_old_national_file_is_descriptive_only_for_admin(monkeypatch):
    frame = pd.DataFrame([dict(area='CH', ano=2025, performance=0.5, skill_num=1, descricao='H1')])
    monkeypatch.setattr(schools, 'get_skills_df', lambda: frame)
    monkeypatch.setattr(schools, 'get_skills_year', lambda: 2025)
    result = asyncio.run(schools.get_all_skills(area='CH', _=None))
    assert result['skills'][0]['evidence'] == 'unverified'
    with pytest.raises(HTTPException) as exc:
        asyncio.run(schools.get_worst_skills(area='CH', limit=1, _=None))
    assert exc.value.status_code == 503


@pytest.mark.parametrize('year,expected', [(2024, ['historical']), (2025, [])])
def test_no_skill_inference_from_area_score_for_new_cycles(year, expected):
    from ml.diagnosis_engine import DiagnosisEngine

    engine = DiagnosisEngine.__new__(DiagnosisEngine)
    engine.df = pd.DataFrame([dict(codigo_inep='10000001', ano=year, nota_cn=480)])
    engine.get_school_info = lambda code: {'ano': year}
    engine.get_peer_stats = lambda code: {}
    engine._stats_by_year = {}
    engine._get_skill_gaps = lambda areas, year: ['historical']
    engine._content_gaps_for_area = lambda area, score: []
    result = engine.diagnose('10000001')
    assert result['area_analysis']
    assert result['skill_gaps'] == expected


def test_historical_school_never_receives_future_area_or_skill_statistics(tmp_path):
    from ml.diagnosis_engine import DiagnosisEngine

    df = pd.DataFrame([dict(codigo_inep='10000001', ano=2024, nota_cn=480, nome_escola='A'),
                       dict(codigo_inep='10000002', ano=2024, nota_cn=520, nome_escola='B'),
                       dict(codigo_inep='10000003', ano=2025, nota_cn=900, nome_escola='C')])
    df.to_csv(tmp_path / 'enem_2018_2025_completo.csv', index=False)
    pd.DataFrame([dict(ano=2024, area='CN', skill_num=1, performance=.35)]).to_csv(
        tmp_path / 'habilidades_2024.csv', index=False)
    engine = DiagnosisEngine(tmp_path)
    assert engine.skill_averages == {}
    assert engine.get_peer_stats('10000001')['CN']['mean'] == 500
    result = engine.diagnose('10000001')
    assert result['area_analysis'][0]['national_avg'] == 500
    assert result['skill_gaps'][0]['national_avg'] == 35
