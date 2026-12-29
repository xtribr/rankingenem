"""Respostas e logs seguros: nenhuma exceção interna vaza para o cliente."""

import asyncio
import logging
import secrets
import sys
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from starlette.requests import Request


class _Resp:
    def __init__(self, data=None):
        self.data = data


class _Tbl:
    def __init__(self, fake):
        self.fake = fake
        self._op = "select"

    def select(self, *_a, **_k):
        self._op = "select"
        return self

    def eq(self, *_a, **_k):
        return self

    def insert(self, row):
        self._op = "insert"
        self._row = row
        return self

    def execute(self):
        if self._op == "select":
            return _Resp([])
        return _Resp([self._row])


class _AdminAuth:
    def __init__(self, fake):
        self.fake = fake

    def create_user(self, payload):
        raise self.fake.create_error

    def update_user_by_id(self, *_a, **_k):
        raise self.fake.update_error


class _FakeAdminSupabase:
    def __init__(self, create_error=None, update_error=None):
        self.create_error = create_error or RuntimeError("falha")
        self.update_error = update_error or RuntimeError("falha")
        self.auth = SimpleNamespace(admin=_AdminAuth(self))

    def table(self, _name):
        return _Tbl(self)


@pytest.fixture
def mods():
    for name in list(sys.modules):
        if name == "api.auth" or name.startswith("api.auth."):
            sys.modules.pop(name, None)
    for name in (
        "api.routes.contact",
        "api.routes.diagnosis",
        "api.routes.gliner_insights",
        "api.routes.predictions",
        "api.routes.tri_lists",
        "api.admin",
        "api.admin.router",
    ):
        sys.modules.pop(name, None)

    import importlib
    admin_router = importlib.import_module("api.admin.router")
    import api.routes.contact as contact
    import api.routes.diagnosis as diagnosis
    import api.routes.gliner_insights as gliner
    import api.routes.predictions as predictions
    import api.routes.tri_lists as tri_lists
    import ml.prediction_model as prediction_model

    return SimpleNamespace(
        admin_router=admin_router,
        contact=contact,
        diagnosis=diagnosis,
        gliner=gliner,
        predictions=predictions,
        tri_lists=tri_lists,
        prediction_model=prediction_model,
    )


def _request():
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/contact",
            "headers": [],
            "client": ("203.0.113.7", 1234),
            "server": ("testserver", 80),
            "scheme": "http",
            "root_path": "",
            "query_string": b"",
        }
    )


def _fake_model(**methods):
    return SimpleNamespace(**methods)


async def _admin_create_user(mods, monkeypatch, marker):
    fake = _FakeAdminSupabase(create_error=RuntimeError(marker))
    monkeypatch.setattr(mods.admin_router, "get_supabase", lambda: fake)
    user_data = mods.admin_router.UserCreate(
        codigo_inep="00000001",
        nome_escola="Escola Sintetica",
        email="pessoa@escola-sintetica.com",
        password="senha-sintetica",
    )
    await mods.admin_router.create_user(user_data, _=object())


async def _admin_update_password(mods, monkeypatch, marker):
    fake = _FakeAdminSupabase(update_error=RuntimeError(marker))
    monkeypatch.setattr(mods.admin_router, "get_supabase", lambda: fake)
    user_data = mods.admin_router.UserUpdate(password="nova-senha")
    await mods.admin_router.update_user_endpoint("uid-1", user_data, _=object())


async def _contact_send(mods, monkeypatch, marker):
    monkeypatch.setenv("RESEND_API_KEY", "re_synthetic_key")
    mods.contact._contact_limiter.clear()

    def fail(_params):
        raise RuntimeError(marker)

    monkeypatch.setattr(mods.contact, "send_email", fail)
    form = mods.contact.ContactForm(
        nome="Ana Silva",
        telefone="(11) 98888-7777",
        nome_escola="Escola Teste",
        cargo="Diretor(a)",
        conhecia_xtri=True,
        comentarios="Comentario",
    )
    await mods.contact.send_contact(form, _request())


async def _diagnosis_compare(mods, monkeypatch, marker):
    def fail():
        raise RuntimeError(marker)

    monkeypatch.setattr(mods.diagnosis, "get_diagnosis_engine", fail)
    await mods.diagnosis.compare_schools("11111111", "22222222", _=object())


def _raise_model(marker):
    class BrokenModel:
        def __init__(self):
            raise RuntimeError(marker)

    return BrokenModel


async def _gliner_concepts(mods, monkeypatch, marker):
    monkeypatch.setattr(
        mods.prediction_model,
        "ENEMPredictionModel",
        _raise_model(marker),
    )
    await mods.gliner.get_school_concept_analysis("11111111", top_n=20, _=object())


async def _gliner_skill_concepts(mods, monkeypatch, marker):
    monkeypatch.setattr(
        mods.prediction_model,
        "ENEMPredictionModel",
        _raise_model(marker),
    )
    await mods.gliner.get_skill_concept_mapping("11111111", area=None, _=object())


async def _gliner_study_focus(mods, monkeypatch, marker):
    monkeypatch.setattr(
        mods.prediction_model,
        "ENEMPredictionModel",
        _raise_model(marker),
    )
    await mods.gliner.get_study_focus("11111111", _=object())


async def _prediction_comparison_404(mods, monkeypatch, marker):
    def fail(_codigo):
        raise ValueError(marker)

    model = _fake_model(predict_all_scores=fail)
    monkeypatch.setattr(mods.predictions, "get_prediction_model", lambda: model)
    await mods.predictions.get_prediction_comparison("11111111", _=object())


async def _prediction_single_404(mods, monkeypatch, marker):
    def fail(*_a):
        raise ValueError(marker)

    model = _fake_model(predict=fail)
    monkeypatch.setattr(mods.predictions, "get_prediction_model", lambda: model)
    await mods.predictions.predict_single_score("11111111", target="cn", _=object())


async def _prediction_single_500(mods, monkeypatch, marker):
    def fail(*_a):
        raise RuntimeError(marker)

    model = _fake_model(predict=fail)
    monkeypatch.setattr(mods.predictions, "get_prediction_model", lambda: model)
    await mods.predictions.predict_single_score("11111111", target="cn", _=object())


async def _prediction_school_404(mods, monkeypatch, marker):
    def fail(_codigo):
        raise ValueError(marker)

    model = _fake_model(
        get_supported_target_year=lambda: 2026,
        predict_all_scores=fail,
    )
    monkeypatch.setattr(mods.predictions, "get_prediction_model", lambda: model)
    await mods.predictions.predict_school_scores("11111111", target_year=None, _=object())


async def _prediction_school_500(mods, monkeypatch, marker):
    def fail(_codigo):
        raise RuntimeError(marker)

    model = _fake_model(
        get_supported_target_year=lambda: 2026,
        predict_all_scores=fail,
    )
    monkeypatch.setattr(mods.predictions, "get_prediction_model", lambda: model)
    await mods.predictions.predict_school_scores("11111111", target_year=None, _=object())


async def _tri_recommend_500(mods, monkeypatch, marker):
    def fail(_codigo):
        raise RuntimeError(marker)

    model = _fake_model(predict_all_scores=fail)
    monkeypatch.setattr(mods.tri_lists, "_get_prediction_model", lambda: model)
    await mods.tri_lists.get_recommended_content("11111111", limit_per_area=15, _=object())


async def _tri_materials_500(mods, monkeypatch, marker):
    def fail(_codigo):
        raise RuntimeError(marker)

    model = _fake_model(predict_all_scores=fail)
    monkeypatch.setattr(mods.tri_lists, "_get_prediction_model", lambda: model)
    await mods.tri_lists.get_school_materials("11111111", _=object())


async def _tri_export_500(mods, monkeypatch, marker):
    def fail(_codigo):
        raise RuntimeError(marker)

    model = _fake_model(predict_all_scores=fail)
    monkeypatch.setattr(mods.tri_lists, "_get_prediction_model", lambda: model)
    await mods.tri_lists.export_improvement_plan("11111111", _=object())


CASES = [
    (_admin_create_user, 500, "Não foi possível criar o usuário."),
    (_admin_update_password, 400, "Não foi possível atualizar a senha."),
    (_contact_send, 500, "Não foi possível enviar a mensagem."),
    (_diagnosis_compare, 500, "Não foi possível comparar as escolas."),
    (_gliner_concepts, 500, "Não foi possível gerar a análise."),
    (_gliner_skill_concepts, 500, "Não foi possível gerar a análise."),
    (_gliner_study_focus, 500, "Não foi possível gerar a análise."),
    (_prediction_comparison_404, 404, "Escola não encontrada ou com dados insuficientes."),
    (_prediction_single_404, 404, "Escola não encontrada ou com dados insuficientes."),
    (_prediction_single_500, 500, "Não foi possível gerar a previsão."),
    (_prediction_school_404, 404, "Escola não encontrada ou com dados insuficientes."),
    (_prediction_school_500, 500, "Não foi possível gerar a previsão."),
    (_tri_recommend_500, 500, "Não foi possível consultar os materiais."),
    (_tri_materials_500, 500, "Não foi possível consultar os materiais."),
    (_tri_export_500, 500, "Não foi possível gerar o plano."),
]


@pytest.mark.parametrize(
    "case,expected_status,expected_detail",
    CASES,
    ids=[case.__name__ for case, _, _ in CASES],
)
def test_excecoes_internas_nao_vazam(
    mods,
    monkeypatch,
    caplog,
    case,
    expected_status,
    expected_detail,
):
    marker = secrets.token_hex(16)

    with caplog.at_level(logging.ERROR):
        with pytest.raises(HTTPException) as exc_info:
            asyncio.run(case(mods, monkeypatch, marker))

    assert exc_info.value.status_code == expected_status
    assert exc_info.value.detail == expected_detail
    assert marker not in str(exc_info.value.detail)
    assert marker not in caplog.text


async def _tri_404_recommend(mods, monkeypatch):
    model = _fake_model(
        predict_all_scores=lambda _codigo: {"scores": {}, "error": "Dados funcionais"}
    )
    monkeypatch.setattr(mods.tri_lists, "_get_prediction_model", lambda: model)
    await mods.tri_lists.get_recommended_content("11111111", limit_per_area=15, _=object())


async def _tri_404_materials(mods, monkeypatch):
    model = _fake_model(
        predict_all_scores=lambda _codigo: {"scores": {}, "error": "Dados funcionais"}
    )
    monkeypatch.setattr(mods.tri_lists, "_get_prediction_model", lambda: model)
    await mods.tri_lists.get_school_materials("11111111", _=object())


async def _tri_404_export(mods, monkeypatch):
    model = _fake_model(
        predict_all_scores=lambda _codigo: {"scores": {}, "error": "Dados funcionais"}
    )
    monkeypatch.setattr(mods.tri_lists, "_get_prediction_model", lambda: model)
    await mods.tri_lists.export_improvement_plan("11111111", _=object())


@pytest.mark.parametrize(
    "case",
    [_tri_404_recommend, _tri_404_materials, _tri_404_export],
    ids=lambda fn: fn.__name__,
)
def test_tri_preserva_404_funcional(mods, monkeypatch, case):
    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(case(mods, monkeypatch))

    assert exc_info.value.status_code == 404
    assert exc_info.value.detail == "Dados funcionais"
