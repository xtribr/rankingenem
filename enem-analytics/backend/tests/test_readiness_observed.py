import asyncio
from unittest.mock import AsyncMock, MagicMock

import pandas as pd
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from api import health, observed_skills, skill_store


def test_readiness_fails_closed_without_leaking_exceptions(monkeypatch):
    app = FastAPI()
    app.include_router(health.router)
    app.state.readiness = health.Readiness()
    probe = AsyncMock(side_effect=RuntimeError('private'))
    monkeypatch.setattr(health, 'check_dependencies', probe)
    with TestClient(app) as client:
        assert client.get('/health').status_code == 200
        response = client.get('/ready')
        assert response.status_code == 503 and 'private' not in response.text
        assert client.get('/ready').status_code == 503
        probe.assert_awaited_once()
        probe.side_effect = None
        app.state.readiness.until = 0
        assert client.get('/ready').status_code == 200


def test_readiness_single_flight(monkeypatch):
    async def run():
        readiness = health.Readiness()
        return await asyncio.gather(*(readiness.probe() for _ in range(12)))
    check = AsyncMock()
    monkeypatch.setattr(health, 'check_dependencies', check)
    assert all(asyncio.run(run()))
    check.assert_awaited_once()


def test_observed_gaps_only_with_comparable_evidence(monkeypatch):
    school = dict(ano=2025, area='CN', performance=30., n_acertos=6, n_avaliacoes=20,
                  n_participantes=10, n_itens=2, limite_inf_95=10, limite_sup_95=60, descricao='Item')
    rows = [dict(school, skill_num=n) for n in (1, 25)]
    refs = pd.DataFrame([dict(row, performance=.5, n_acertos=10, limite_inf_95=.3, limite_sup_95=.7)
                         for row in rows])
    client = MagicMock()
    monkeypatch.setattr(observed_skills, 'get_client', lambda: client)
    monkeypatch.setattr(observed_skills, 'get_skills_df', lambda year: refs)
    fetch = MagicMock(return_value=rows)
    monkeypatch.setattr(observed_skills, 'fetch', fetch)
    diagnosis = {'codigo_inep': '10000000', 'school_info': {'ano': 2025}, 'skill_gaps': ['estimated']}
    result = observed_skills.enrich_diagnosis(diagnosis)
    fetch.assert_called_once_with(client, '10000000', 2025)
    item, = result['skill_gaps']
    assert item['skill_code'] == 'CN_H1' and item['gap'] == -20 and item['priority_score'] == 0
    assert item['source'] == 'observed' and item['n_itens'] == 2
    fetch.return_value = []
    assert observed_skills.enrich_diagnosis(diagnosis)['skill_gaps'] == []
    fetch.side_effect = HTTPException(503)
    assert observed_skills.enrich_diagnosis(diagnosis)['skill_evidence'] == 'unavailable'


def test_failed_school_query_is_not_missing_data():
    client = MagicMock()
    client.table.side_effect = TimeoutError()
    with pytest.raises(HTTPException) as exc:
        skill_store.fetch(client, '10000000')
    assert exc.value.status_code == 503
