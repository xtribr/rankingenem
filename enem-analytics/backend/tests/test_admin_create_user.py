"""Criação administrativa de usuários e compensação no Supabase Auth."""

import logging
import secrets
import sys
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient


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
            self.fake.history.append(("select",))
            return _Resp(self.fake.existing)
        self.fake.history.append(("insert", self._row))
        if self.fake.insert_error:
            raise self.fake.insert_error
        self.fake.inserted.append(self._row)
        return _Resp(self.fake.insert_data if self.fake.insert_data is not None else [self._row])


class _AdminAuth:
    def __init__(self, fake):
        self.fake = fake

    def create_user(self, payload):
        self.fake.history.append(("create_user", payload))
        self.fake.created = payload
        if self.fake.create_error:
            raise self.fake.create_error
        if self.fake.user_response is not None:
            return self.fake.user_response
        return SimpleNamespace(user=SimpleNamespace(id=self.fake.created_id))

    def delete_user(self, user_id):
        self.fake.history.append(("delete_user", user_id))
        if self.fake.delete_error:
            raise self.fake.delete_error


class FakeAdminSupabase:
    def __init__(
        self,
        existing=None,
        created_id="novo-usuario-1",
        user_response=None,
        create_error=None,
        insert_error=None,
        delete_error=None,
        insert_data=None,
    ):
        self.existing = existing or []
        self.created_id = created_id
        self.user_response = user_response
        self.create_error = create_error
        self.insert_error = insert_error
        self.delete_error = delete_error
        self.insert_data = insert_data
        self.history = []
        self.created = None
        self.inserted = []
        self.auth = SimpleNamespace(admin=_AdminAuth(self))

    def table(self, _name):
        return _Tbl(self)


PAYLOAD = {
    "codigo_inep": "00000001",
    "nome_escola": "Escola Sintetica",
    "email": "pessoa@escola-sintetica.com",
    "password": "senha-sintetica",
    "is_admin": True,
}


@pytest.fixture
def admin_env(monkeypatch):
    for name in (
        "api.auth",
        "api.auth.supabase_dependencies",
        "api.auth.supabase_service",
        "api.auth.authorization",
        "api.admin",
        "api.admin.router",
    ):
        sys.modules.pop(name, None)

    import importlib
    admin_router = importlib.import_module("api.admin.router")
    from api.auth.supabase_dependencies import (
        UserProfile,
        get_current_admin,
        get_current_user,
    )

    app = FastAPI()
    app.include_router(admin_router.router)
    admin = UserProfile(
        id="admin-1",
        email="admin@example.invalid",
        codigo_inep="",
        nome_escola="XTRI",
        is_admin=True,
    )
    app.dependency_overrides[get_current_admin] = lambda: admin
    client = TestClient(app)
    return {
        "client": client,
        "app": app,
        "router": admin_router,
        "admin": admin,
        "get_current_admin": get_current_admin,
        "get_current_user": get_current_user,
        "UserProfile": UserProfile,
    }


def _wire(env, monkeypatch, fake):
    monkeypatch.setattr(env["router"], "get_supabase", lambda: fake)


def test_inep_existente_400_sem_criacao(admin_env, monkeypatch):
    env = admin_env
    fake = FakeAdminSupabase(existing=[{"id": "existente"}])
    _wire(env, monkeypatch, fake)

    resp = env["client"].post("/api/admin/users", json=PAYLOAD)

    assert resp.status_code == 400
    assert resp.json()["detail"] == "Código INEP já cadastrado"
    assert fake.created is None
    assert not any(step[0] == "create_user" for step in fake.history)


def test_auth_falha_500_sem_compensacao(admin_env, monkeypatch, caplog):
    env = admin_env
    marker = secrets.token_hex(16)
    fake = FakeAdminSupabase(create_error=RuntimeError(marker))
    _wire(env, monkeypatch, fake)

    with caplog.at_level(logging.ERROR):
        resp = env["client"].post("/api/admin/users", json=PAYLOAD)

    assert resp.status_code == 500
    assert resp.json()["detail"] == "Não foi possível criar o usuário."
    assert marker not in resp.text
    assert marker not in caplog.text
    assert not any(step[0] == "delete_user" for step in fake.history)


def test_auth_duplicidade_400(admin_env, monkeypatch):
    env = admin_env
    fake = FakeAdminSupabase(create_error=Exception("Email already registered"))
    _wire(env, monkeypatch, fake)

    resp = env["client"].post("/api/admin/users", json=PAYLOAD)

    assert resp.status_code == 400
    assert resp.json()["detail"] == "Email já cadastrado"
    assert not any(step[0] == "delete_user" for step in fake.history)


@pytest.mark.parametrize(
    "user_response",
    [
        SimpleNamespace(user=None),
        SimpleNamespace(user=SimpleNamespace(id="")),
        SimpleNamespace(user=SimpleNamespace(id=None)),
    ],
)
def test_auth_sem_usuario_ou_id_400_sem_delecao(admin_env, monkeypatch, user_response):
    env = admin_env
    fake = FakeAdminSupabase(user_response=user_response)
    _wire(env, monkeypatch, fake)

    resp = env["client"].post("/api/admin/users", json=PAYLOAD)

    assert resp.status_code == 400
    assert resp.json()["detail"] == "Erro ao criar usuário"
    assert not any(step[0] == "delete_user" for step in fake.history)


def test_insercao_falha_500_compensa_id_recem_criado(admin_env, monkeypatch, caplog):
    env = admin_env
    marker = secrets.token_hex(16)
    fake = FakeAdminSupabase(insert_error=RuntimeError(marker), created_id="novo-42")
    _wire(env, monkeypatch, fake)
    monkeypatch.setattr(env["router"], "get_user_profile", lambda _uid: None)

    with caplog.at_level(logging.ERROR):
        resp = env["client"].post("/api/admin/users", json=PAYLOAD)

    assert resp.status_code == 500
    assert resp.json()["detail"] == "Não foi possível criar o usuário."
    assert marker not in resp.text
    assert marker not in caplog.text
    assert ("delete_user", "novo-42") in fake.history


def test_insercao_sem_representacao_500_compensa(admin_env, monkeypatch):
    env = admin_env
    fake = FakeAdminSupabase(insert_data=[], created_id="novo-43")
    _wire(env, monkeypatch, fake)
    monkeypatch.setattr(env["router"], "get_user_profile", lambda _uid: None)

    resp = env["client"].post("/api/admin/users", json=PAYLOAD)

    assert resp.status_code == 500
    assert ("delete_user", "novo-43") in fake.history


def test_insercao_e_compensacao_falham_500_original_e_dois_logs(admin_env, monkeypatch, caplog):
    env = admin_env
    marker = secrets.token_hex(16)
    fake = FakeAdminSupabase(
        insert_error=RuntimeError(marker),
        delete_error=RuntimeError(marker),
        created_id="novo-44",
    )
    _wire(env, monkeypatch, fake)

    with caplog.at_level(logging.ERROR):
        resp = env["client"].post("/api/admin/users", json=PAYLOAD)

    assert resp.status_code == 500
    assert resp.json()["detail"] == "Não foi possível criar o usuário."
    assert marker not in resp.text
    assert marker not in caplog.text
    messages = "\n".join(caplog.messages)
    assert "Falha ao inserir perfil" in messages
    assert "Falha ao compensar criação no Auth" in messages


def test_insercao_e_leitura_funcionam_201_sem_delecao(admin_env, monkeypatch):
    env = admin_env
    fake = FakeAdminSupabase(created_id="novo-45")
    _wire(env, monkeypatch, fake)
    UserProfile = env["UserProfile"]
    profile = UserProfile(
        id="novo-45",
        email=PAYLOAD["email"],
        codigo_inep=PAYLOAD["codigo_inep"],
        nome_escola=PAYLOAD["nome_escola"],
        is_admin=True,
        is_active=True,
    )
    monkeypatch.setattr(env["router"], "get_user_profile", lambda _uid: profile)

    resp = env["client"].post("/api/admin/users", json=PAYLOAD)

    assert resp.status_code == 201
    assert resp.json() == {
        "id": "novo-45",
        "codigo_inep": PAYLOAD["codigo_inep"],
        "nome_escola": PAYLOAD["nome_escola"],
        "email": PAYLOAD["email"],
        "is_admin": True,
        "is_active": True,
    }
    assert not any(step[0] == "delete_user" for step in fake.history)
    assert fake.inserted[0]["is_admin"] is True
    assert "is_admin" not in fake.created["user_metadata"]
    assert "is_admin" not in fake.created["user_metadata"].get("is_admin", "")


@pytest.mark.parametrize("mode", ["none", "raise"])
def test_perfil_inserido_leitura_indisponivel_201_fallback(admin_env, monkeypatch, mode):
    env = admin_env
    fake = FakeAdminSupabase(created_id="novo-46")
    _wire(env, monkeypatch, fake)

    if mode == "none":
        monkeypatch.setattr(env["router"], "get_user_profile", lambda _uid: None)
    else:
        def fail_read(_uid):
            raise RuntimeError("leitura indisponível")

        monkeypatch.setattr(env["router"], "get_user_profile", fail_read)

    resp = env["client"].post("/api/admin/users", json=PAYLOAD)

    assert resp.status_code == 201
    assert resp.json() == {"id": "novo-46", "email": PAYLOAD["email"]}
    assert not any(step[0] == "delete_user" for step in fake.history)


def test_usuario_nao_admin_403(admin_env, monkeypatch):
    env = admin_env
    fake = FakeAdminSupabase()
    _wire(env, monkeypatch, fake)
    UserProfile = env["UserProfile"]
    regular = UserProfile(
        id="user-1",
        email="user@example.invalid",
        codigo_inep="00000001",
        nome_escola="Escola",
        is_admin=False,
    )
    env["app"].dependency_overrides.pop(env["get_current_admin"])
    env["app"].dependency_overrides[env["get_current_user"]] = lambda: regular

    resp = env["client"].post("/api/admin/users", json=PAYLOAD)

    assert resp.status_code == 403
    assert fake.created is None


def test_requisicao_nao_autenticada_401_ou_403(admin_env, monkeypatch):
    env = admin_env
    fake = FakeAdminSupabase()
    _wire(env, monkeypatch, fake)
    env["app"].dependency_overrides.clear()

    resp = env["client"].post("/api/admin/users", json=PAYLOAD)

    assert resp.status_code in (401, 403)
    assert fake.created is None
