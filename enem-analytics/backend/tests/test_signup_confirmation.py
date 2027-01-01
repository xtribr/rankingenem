"""Confirmação de e-mail: segredo obrigatório, JWT e contratos HTTP."""

import logging
import secrets
import sys
import time
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from jose import jwt


class _Resp:
    def __init__(self, data=None):
        self.data = data


class _Tbl:
    def __init__(self, parent):
        self.parent = parent
        self._op = "select"
        self._row = None
        self._filters = {}

    def select(self, *_a, **_k):
        self._op = "select"
        return self

    def eq(self, field, value):
        self._filters[field] = value
        return self

    def limit(self, *_a, **_k):
        return self

    def insert(self, row):
        self._op = "insert"
        self._row = row
        return self

    def update(self, row):
        self._op = "update"
        self._row = row
        return self

    def delete(self):
        self._op = "delete"
        return self

    def execute(self):
        self.parent.calls.append((self._op, self._row, dict(self._filters)))
        if self._op == "select":
            return _Resp(self.parent.existing)
        if self._op == "insert":
            if self.parent.insert_error:
                raise self.parent.insert_error
            self.parent.inserts.append(self._row)
            return _Resp([self._row])
        if self._op == "update":
            if self.parent.update_error:
                raise self.parent.update_error
            self.parent.updates.append((self._row, dict(self._filters)))
            return _Resp([self._row])
        if self._op == "delete":
            self.parent.profile_deleted = True
            return _Resp(self.parent.existing)
        return _Resp([{}])


class _Admin:
    def __init__(self, parent):
        self.parent = parent

    def create_user(self, payload):
        if self.parent.create_error:
            raise self.parent.create_error
        self.parent.created = payload
        return SimpleNamespace(user=SimpleNamespace(id="uuid-sintetico-1"))

    def delete_user(self, user_id):
        self.parent.deleted.append(user_id)


class _Auth:
    def __init__(self, parent):
        self.admin = _Admin(parent)


class FakeSupabase:
    def __init__(self, existing=None):
        self.existing = existing or []
        self.calls = []
        self.inserts = []
        self.updates = []
        self.deleted = []
        self.created = None
        self.profile_deleted = False
        self.create_error = None
        self.insert_error = None
        self.update_error = None
        self.auth = _Auth(self)

    def table(self, _name):
        return _Tbl(self)


VALID = {
    "codigo_inep": "00000001",
    "nome_escola": "Escola Sintetica",
    "nome_contato": "Pessoa Sintetica",
    "cargo": "Diretor(a)",
    "email": "pessoa@escola-sintetica.com",
    "telefone": "(11) 90000-0000",
    "senha": "senha-sintetica",
    "aceite_termos": True,
    "website": "",
}


@pytest.fixture
def signup_ctx(monkeypatch):
    for name in (
        "api.auth",
        "api.auth.signup",
        "api.auth.supabase_service",
        "api.auth.supabase_dependencies",
        "api.auth.authorization",
    ):
        sys.modules.pop(name, None)

    import api.auth.signup as signup_module

    app = FastAPI()
    app.include_router(signup_module.router)
    secret = secrets.token_urlsafe(48)
    monkeypatch.setenv("SUPABASE_SERVICE_KEY", secret)
    monkeypatch.setattr(signup_module, "_dns_resolver", None)
    monkeypatch.setattr(signup_module, "_send_welcome_email", lambda *a, **k: None)
    signup_module._signup_limiter.clear()
    return TestClient(app), signup_module, secret


def test_signup_sem_segredo_nao_cria_conta(signup_ctx, monkeypatch):
    client, signup_module, _ = signup_ctx
    fake = FakeSupabase(existing=[{"id": "inativa", "is_active": False}])
    monkeypatch.setattr(signup_module, "get_supabase", lambda: fake)
    monkeypatch.delenv("SUPABASE_SERVICE_KEY", raising=False)

    resp = client.post("/api/auth/signup", json=VALID)

    assert resp.status_code == 503
    assert fake.created is None
    assert fake.inserts == []
    assert fake.deleted == []
    assert fake.profile_deleted is False


def test_signup_segredo_vazio_nao_cria_conta(signup_ctx, monkeypatch):
    client, signup_module, _ = signup_ctx
    fake = FakeSupabase()
    monkeypatch.setattr(signup_module, "get_supabase", lambda: fake)
    monkeypatch.setenv("SUPABASE_SERVICE_KEY", "   ")

    resp = client.post("/api/auth/signup", json=VALID)

    assert resp.status_code == 503
    assert fake.created is None
    assert fake.inserts == []


def test_signup_sucesso_mantem_email_nao_verificado(signup_ctx, monkeypatch):
    client, signup_module, secret = signup_ctx
    fake = FakeSupabase()
    monkeypatch.setattr(signup_module, "get_supabase", lambda: fake)
    captured = {}
    monkeypatch.setattr(
        signup_module,
        "_send_welcome_email",
        lambda email, nome, url: captured.update(email=email, nome=nome, url=url),
    )

    resp = client.post("/api/auth/signup", json=VALID)

    assert resp.status_code == 201
    profile = fake.inserts[0]
    assert profile["email_verified"] is False
    assert profile["is_admin"] is False
    token = captured["url"].split("token=", 1)[1]
    claims = jwt.decode(token, secret, algorithms=["HS256"])
    assert claims["exp"] - claims["iat"] == 86400
    assert claims["purpose"] == "email_confirm"
    assert claims["sub"] == "uuid-sintetico-1"
    assert set(claims) == {"sub", "purpose", "iat", "exp"}


def test_signup_ignora_host_header_no_link_de_confirmacao(signup_ctx, monkeypatch):
    client, signup_module, _ = signup_ctx
    fake = FakeSupabase()
    monkeypatch.setattr(signup_module, "get_supabase", lambda: fake)
    monkeypatch.delenv("PUBLIC_API_URL", raising=False)
    captured = {}
    monkeypatch.setattr(
        signup_module,
        "_send_welcome_email",
        lambda email, nome, url: captured.update(url=url),
    )

    resp = client.post(
        "/api/auth/signup",
        json=VALID,
        headers={"Host": "evil.example"},
    )

    assert resp.status_code == 201
    assert "evil.example" not in captured["url"]
    assert captured["url"].startswith(
        "https://api.rankingenem.com/api/auth/confirm?token="
    )


def test_signup_usa_public_api_url_configurada(signup_ctx, monkeypatch):
    client, signup_module, _ = signup_ctx
    fake = FakeSupabase()
    monkeypatch.setattr(signup_module, "get_supabase", lambda: fake)
    monkeypatch.setenv("PUBLIC_API_URL", "https://api.staging.example/")
    captured = {}
    monkeypatch.setattr(
        signup_module,
        "_send_welcome_email",
        lambda email, nome, url: captured.update(url=url),
    )

    resp = client.post(
        "/api/auth/signup",
        json=VALID,
        headers={"Host": "evil.example"},
    )

    assert resp.status_code == 201
    assert "evil.example" not in captured["url"]
    assert captured["url"].startswith(
        "https://api.staging.example/api/auth/confirm?token="
    )


@pytest.mark.parametrize(
    "value",
    [
        "not-a-url",
        "ftp://api.example",
        "https://user:pass@api.example",
        "https://api.example?x=1",
        "https://api.example#frag",
        "https:///sem-host",
    ],
)
def test_signup_public_api_url_invalida_503(signup_ctx, monkeypatch, value):
    client, signup_module, _ = signup_ctx
    fake = FakeSupabase()
    monkeypatch.setattr(signup_module, "get_supabase", lambda: fake)
    monkeypatch.setenv("PUBLIC_API_URL", value)

    resp = client.post("/api/auth/signup", json=VALID)

    assert resp.status_code == 503
    assert resp.json()["detail"] == "Serviço de cadastro indisponível."
    assert fake.created is None
    assert fake.inserts == []


def test_signup_sem_segredo_503_nao_consome_cota(signup_ctx, monkeypatch):
    client, signup_module, _ = signup_ctx
    fake = FakeSupabase()
    monkeypatch.setattr(signup_module, "get_supabase", lambda: fake)
    monkeypatch.delenv("SUPABASE_SERVICE_KEY", raising=False)

    for _ in range(6):
        resp = client.post("/api/auth/signup", json=VALID)
        assert resp.status_code == 503

    assert fake.created is None
    monkeypatch.setenv("SUPABASE_SERVICE_KEY", secrets.token_urlsafe(48))
    resp = client.post("/api/auth/signup", json=VALID)
    assert resp.status_code == 201


def test_signup_public_api_url_invalida_503_nao_consome_cota(signup_ctx, monkeypatch):
    client, signup_module, _ = signup_ctx
    fake = FakeSupabase()
    monkeypatch.setattr(signup_module, "get_supabase", lambda: fake)
    monkeypatch.setenv("PUBLIC_API_URL", "ftp://invalido")

    for _ in range(6):
        resp = client.post("/api/auth/signup", json=VALID)
        assert resp.status_code == 503

    assert fake.created is None
    monkeypatch.delenv("PUBLIC_API_URL", raising=False)
    resp = client.post("/api/auth/signup", json=VALID)
    assert resp.status_code == 201


def test_confirm_sem_segredo_503(signup_ctx, monkeypatch):
    client, signup_module, _ = signup_ctx
    fake = FakeSupabase()
    monkeypatch.setattr(signup_module, "get_supabase", lambda: fake)
    monkeypatch.delenv("SUPABASE_SERVICE_KEY", raising=False)

    resp = client.get("/api/auth/confirm", params={"token": "qualquer"}, follow_redirects=False)

    assert resp.status_code == 503
    assert fake.updates == []


def test_confirm_valido_redireciona_sem_seguir(signup_ctx, monkeypatch):
    client, signup_module, secret = signup_ctx
    fake = FakeSupabase()
    monkeypatch.setattr(signup_module, "get_supabase", lambda: fake)
    token = signup_module._make_confirm_token("usuario-sintetico", secret)

    resp = client.get("/api/auth/confirm", params={"token": token}, follow_redirects=False)

    assert resp.status_code == 307
    assert resp.headers["location"].endswith("/?email_confirmado=1")
    assert fake.updates == [({"email_verified": True}, {"id": "usuario-sintetico"})]


def test_confirm_token_expirado_400_e_sem_escrita(signup_ctx, monkeypatch):
    client, signup_module, secret = signup_ctx
    fake = FakeSupabase()
    monkeypatch.setattr(signup_module, "get_supabase", lambda: fake)
    now = int(time.time())
    token = jwt.encode(
        {"sub": "u", "purpose": "email_confirm", "iat": now - 100, "exp": now - 10},
        secret,
        algorithm="HS256",
    )
    resp = client.get("/api/auth/confirm", params={"token": token}, follow_redirects=False)
    assert resp.status_code == 400
    assert fake.updates == []


def test_confirm_token_sem_exp_400(signup_ctx):
    client, signup_module, secret = signup_ctx
    token = jwt.encode(
        {"sub": "u", "purpose": "email_confirm"},
        secret,
        algorithm="HS256",
    )
    resp = client.get("/api/auth/confirm", params={"token": token}, follow_redirects=False)
    assert resp.status_code == 400


def test_confirm_token_malformado_ou_assinatura_invalida_400(signup_ctx):
    client, signup_module, secret = signup_ctx
    malformed = client.get("/api/auth/confirm", params={"token": "invalido"}, follow_redirects=False)
    assert malformed.status_code == 400

    token = jwt.encode(
        {"sub": "u", "purpose": "email_confirm", "exp": int(time.time()) + 60},
        "outro-segredo",
        algorithm="HS256",
    )
    bad_sig = client.get("/api/auth/confirm", params={"token": token}, follow_redirects=False)
    assert bad_sig.status_code == 400


def test_confirm_purpose_incorreto_400(signup_ctx):
    client, signup_module, secret = signup_ctx
    token = jwt.encode(
        {"sub": "u", "purpose": "outro", "exp": int(time.time()) + 60},
        secret,
        algorithm="HS256",
    )
    resp = client.get("/api/auth/confirm", params={"token": token}, follow_redirects=False)
    assert resp.status_code == 400


@pytest.mark.parametrize(
    "claims",
    [
        {"purpose": "email_confirm", "exp": int(time.time()) + 60},
        {"sub": "", "purpose": "email_confirm", "exp": int(time.time()) + 60},
        {"sub": "   ", "purpose": "email_confirm", "exp": int(time.time()) + 60},
        {"sub": 123, "purpose": "email_confirm", "exp": int(time.time()) + 60},
    ],
)
def test_confirm_sub_invalido_400(signup_ctx, claims):
    client, signup_module, secret = signup_ctx
    token = jwt.encode(claims, secret, algorithm="HS256")
    resp = client.get("/api/auth/confirm", params={"token": token}, follow_redirects=False)
    assert resp.status_code == 400


def test_confirm_exp_tipo_invalido_400(signup_ctx, monkeypatch):
    client, signup_module, secret = signup_ctx
    token = jwt.encode(
        {"sub": "u", "purpose": "email_confirm", "exp": int(time.time()) + 60},
        secret,
        algorithm="HS256",
    )
    # Substitui o payload decodificado para simular exp de tipo inválido.
    original_decode = signup_module.jwt.decode
    monkeypatch.setattr(
        signup_module.jwt,
        "decode",
        lambda *a, **k: {"sub": "u", "purpose": "email_confirm", "exp": "60"},
    )
    try:
        resp = client.get("/api/auth/confirm", params={"token": token}, follow_redirects=False)
    finally:
        monkeypatch.setattr(signup_module.jwt, "decode", original_decode)
    assert resp.status_code == 400


def test_confirm_fronteira_exata_de_expiracao_e_exclusiva(signup_ctx, monkeypatch):
    _, signup_module, secret = signup_ctx
    now = int(time.time())
    token = jwt.encode(
        {"sub": "u", "purpose": "email_confirm", "exp": now + 3600},
        secret,
        algorithm="HS256",
    )
    monkeypatch.setattr(signup_module.time, "time", lambda: now + 3600)
    with pytest.raises(signup_module.HTTPException) as exc_info:
        signup_module._decode_confirm_token(token, secret)
    assert exc_info.value.status_code == 400

    monkeypatch.setattr(signup_module.time, "time", lambda: now + 3599)
    assert signup_module._decode_confirm_token(token, secret) == "u"


def test_confirm_falha_perfil_500_seguro(signup_ctx, monkeypatch, caplog):
    client, signup_module, secret = signup_ctx
    marker = secrets.token_hex(16)
    fake = FakeSupabase()
    fake.update_error = RuntimeError(marker)
    monkeypatch.setattr(signup_module, "get_supabase", lambda: fake)
    token = signup_module._make_confirm_token("usuario-sintetico", secret)

    with caplog.at_level(logging.ERROR):
        resp = client.get("/api/auth/confirm", params={"token": token}, follow_redirects=False)

    assert resp.status_code == 500
    assert resp.json()["detail"] == "Erro ao confirmar e-mail."
    assert marker not in resp.text
    assert marker not in caplog.text
