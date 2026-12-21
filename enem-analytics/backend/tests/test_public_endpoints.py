"""Fase 1 — vitrine pública.

Garante que os endpoints de leitura (ranking/lista/busca/stats/resumo) são
acessíveis SEM token, enquanto os endpoints gated (compare, skills escolares)
continuam exigindo autenticação. A camada de dados é mockada — não toca Supabase.
"""

import sys

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(monkeypatch):
    # test_gliner_insights stuba módulos de auth em sys.modules (via setdefault, sem
    # teardown e sem get_optional_user). Purga-os para importar os módulos REAIS,
    # garantindo o comportamento de auth correto (get_current_admin levanta 403).
    for _name in (
        "api.main", "api.routes", "api.routes.schools", "api.routes.gliner_insights",
        "api.auth.supabase_dependencies", "api.auth.authorization", "api.auth",
    ):
        sys.modules.pop(_name, None)

    import api.main as main_module
    from data import supabase_store

    # Evita conexão real ao Supabase no startup (lifespan).
    monkeypatch.setattr(main_module, "init_supabase", lambda: None)

    # Mocka a camada de dados usada pelos handlers públicos.
    monkeypatch.setattr(
        supabase_store, "list_schools",
        lambda **kw: [{"codigo_inep": "11111111", "nome_escola": "Escola Teste", "uf": "RN"}],
    )
    monkeypatch.setattr(
        supabase_store, "get_top_schools",
        lambda **kw: [{"codigo_inep": "11111111", "nome_escola": "Escola Teste", "nota_media": 700.0, "ranking": 1}],
    )
    monkeypatch.setattr(
        supabase_store, "search_schools",
        lambda **kw: [{"codigo_inep": "11111111", "nome_escola": "Escola Teste"}],
    )
    monkeypatch.setattr(supabase_store, "list_municipios", lambda **kw: ["Natal"])
    monkeypatch.setattr(
        supabase_store, "get_school_detail",
        lambda inep: {
            "codigo_inep": inep,
            "nome_escola": "Escola Teste",
            "uf": "RN",
            "tipo_escola": "Privada",
            "historico": [{
                "ano": 2024, "nota_media": 700.0, "ranking_brasil": 1,
                "nota_cn": 700, "nota_ch": 700, "nota_lc": 700, "nota_mt": 700, "nota_redacao": 700,
            }],
        },
    )
    monkeypatch.setattr(supabase_store, "get_stats", lambda: {"total_schools": 1})

    return TestClient(main_module.app)


PUBLIC_PATHS = [
    "/api/stats",
    "/api/schools/skills/all",
    "/api/schools/skills/worst",
    "/api/schools/?limit=3",
    "/api/schools/top?limit=3",
    "/api/schools/municipios?ano=2025&uf=RN",
    "/api/schools/search?q=col",
    "/api/schools/11111111/summary",
]

GATED_PATHS = [
    "/api/schools/31350664",
    "/api/schools/31350664/history",
    "/api/schools/compare/11111111/22222222",
    "/api/schools/31350664/skills",
    "/api/predictions/31350664",
    "/api/diagnosis/31350664",
    "/api/recommendations/31350664",
    "/api/gliner/school/31350664/concepts",
    "/api/admin/leads",
]


@pytest.mark.parametrize("path", PUBLIC_PATHS)
def test_public_endpoint_sem_token_retorna_200(client, path):
    resp = client.get(path)
    assert resp.status_code == 200, f"{path} deveria ser público (200), veio {resp.status_code}"


@pytest.mark.parametrize("path", GATED_PATHS)
def test_endpoint_gated_exige_auth(client, path):
    resp = client.get(path)
    assert resp.status_code in (401, 403), f"{path} deveria exigir auth, veio {resp.status_code}"


def test_list_schools_repassa_filtro_municipio(client, monkeypatch):
    from data import supabase_store

    captured = {}

    def fake_list_schools(**kwargs):
        captured.update(kwargs)
        return [{
            "codigo_inep": "11111111",
            "nome_escola": "Escola Teste",
            "uf": "RN",
            "municipio": "Natal",
        }]

    monkeypatch.setattr(supabase_store, "list_schools", fake_list_schools)

    resp = client.get("/api/schools/?limit=3&uf=RN&municipio=Natal")

    assert resp.status_code == 200
    assert captured["uf"] == "RN"
    assert captured["municipio"] == "Natal"
    assert resp.json()[0]["municipio"] == "Natal"


def test_top_schools_repassa_filtro_municipio(client, monkeypatch):
    from data import supabase_store

    captured = {}

    def fake_top_schools(**kwargs):
        captured.update(kwargs)
        return {"ano": 2025, "total": 0, "schools": []}

    monkeypatch.setattr(supabase_store, "get_top_schools", fake_top_schools)

    resp = client.get("/api/schools/top?ano=2025&uf=RN&municipio=Natal")

    assert resp.status_code == 200
    assert captured["ano"] == 2025
    assert captured["uf"] == "RN"
    assert captured["municipio"] == "Natal"


def test_aggregates_expose_only_national_data(client):
    result = client.get('/api/schools/skills/all').json()
    assert result['ano'] == 2025 and result['total'] == 120
    assert all('codigo_inep' not in row and 'nome_escola' not in row for row in result['skills'])
    reviewed = {(r['area'], r['skill_num']) for r in result['skills'] if r['evidence'] == 'pending_review'}
    assert reviewed == {('CN', 25), ('MT', 21), ('MT', 22), ('LC', 8)}
    worst = client.get('/api/schools/skills/worst?limit=30').json()
    assert all(r['evidence'] == 'eligible' for rows in worst['skills_by_area'].values() for r in rows)


def test_skills_for_another_school_are_rejected_before_query(client, monkeypatch):
    from api.auth.supabase_dependencies import get_current_user, UserProfile
    from api.routes import schools
    user = UserProfile('test', 'test@example.org', '11111111', 'Escola Teste')
    client.app.dependency_overrides[get_current_user] = lambda: user
    monkeypatch.setattr(schools, 'fetch_school_skills_from_supabase', lambda *a, **kw: pytest.fail('consulta indevida'))
    try:
        assert client.get('/api/schools/22222222/skills?ano=2025').status_code == 403
    finally:
        client.app.dependency_overrides.clear()
