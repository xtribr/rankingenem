"""Serviço de e-mail, DNS fora do loop e escape do template de boas-vindas."""

import asyncio
import logging
import secrets
import sys
import threading
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.background import BackgroundTasks
from starlette.requests import Request

from api import email_service


def test_send_email_http_mockado(monkeypatch):
    monkeypatch.setenv("RESEND_API_KEY", "re_synthetic_key")
    captured = {}

    def fake_post(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return SimpleNamespace(status_code=200)

    monkeypatch.setattr(email_service.requests, "post", fake_post)
    params = {"from": "a@example.invalid", "to": ["b@example.invalid"], "subject": "s", "html": "h"}
    email_service.send_email(params)

    assert captured["url"] == "https://api.resend.com/emails"
    assert captured["headers"] == {"Authorization": "Bearer re_synthetic_key"}
    assert captured["json"] == params
    assert captured["timeout"] == (3.0, 7.0)
    assert captured["allow_redirects"] is False


def test_send_email_sem_configuracao_nao_chama_transporte(monkeypatch):
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    called = []
    monkeypatch.setattr(
        email_service.requests,
        "post",
        lambda *a, **k: called.append(1) or SimpleNamespace(status_code=200),
    )
    with pytest.raises(email_service.EmailUnavailable):
        email_service.send_email({"to": []})
    assert called == []


@pytest.mark.parametrize("status", [302, 400, 429, 500])
def test_send_email_status_fora_da_faixa(monkeypatch, status):
    monkeypatch.setenv("RESEND_API_KEY", "re_synthetic_key")
    monkeypatch.setattr(
        email_service.requests,
        "post",
        lambda *a, **k: SimpleNamespace(status_code=status),
    )
    with pytest.raises(email_service.EmailUnavailable):
        email_service.send_email({"to": []})


def test_send_email_status_2xx(monkeypatch):
    monkeypatch.setenv("RESEND_API_KEY", "re_synthetic_key")
    monkeypatch.setattr(
        email_service.requests,
        "post",
        lambda *a, **k: SimpleNamespace(status_code=201),
    )
    email_service.send_email({"to": []})


def test_send_email_nenhum_redirect_seguido(monkeypatch):
    monkeypatch.setenv("RESEND_API_KEY", "re_synthetic_key")
    captured = {}

    def fake_post(url, **kwargs):
        captured.update(kwargs)
        return SimpleNamespace(status_code=200)

    monkeypatch.setattr(email_service.requests, "post", fake_post)
    email_service.send_email({"to": []})
    assert captured["allow_redirects"] is False


@pytest.fixture
def signup_module(monkeypatch):
    for name in (
        "api.auth",
        "api.auth.signup",
        "api.auth.supabase_service",
        "api.auth.supabase_dependencies",
        "api.auth.authorization",
    ):
        sys.modules.pop(name, None)
    import api.auth.signup as module

    monkeypatch.setenv("SUPABASE_SERVICE_KEY", secrets.token_urlsafe(48))
    monkeypatch.setattr(module, "_dns_resolver", None)
    module._signup_limiter.clear()
    return module


def test_email_service_ausente_sem_logs_sensiveis(monkeypatch, signup_module, caplog):
    marker = secrets.token_hex(16)
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    monkeypatch.setenv("SUPABASE_SERVICE_KEY", marker)
    monkeypatch.setattr(
        signup_module,
        "_send_welcome_email",
        lambda *a, **k: email_service.send_email({"to": []}),
    )
    with caplog.at_level(logging.ERROR):
        asyncio.run(
            signup_module._deliver_welcome(
                "destino@example.invalid",
                "Escola",
                "https://example.invalid/confirm",
            )
        )
    assert marker not in caplog.text
    assert "destino@example.invalid" not in caplog.text


def test_dns_opcional_ausente(signup_module):
    assert signup_module._email_domain_ok("pessoa@example.invalid") is True


def test_dns_dominio_descartavel(signup_module):
    assert signup_module._email_domain_ok("pessoa@mailinator.com") is False


def test_dns_resposta_positiva_vazia_excecao_e_timeout(signup_module, monkeypatch):
    class Resolver:
        def __init__(self, result=None, exc=None):
            self.result = result
            self.exc = exc
            self.calls = []

        def resolve(self, domain, record, **kwargs):
            self.calls.append((domain, record, kwargs))
            if self.exc:
                raise self.exc
            return self.result

    positive = Resolver(result=["mx1.example.invalid"])
    monkeypatch.setattr(signup_module, "_dns_resolver", positive)
    assert signup_module._email_domain_ok("a@example.invalid") is True
    assert positive.calls == [("example.invalid", "MX", {"lifetime": 3.0})]

    monkeypatch.setattr(signup_module, "_dns_resolver", Resolver(result=[]))
    assert signup_module._email_domain_ok("a@example.invalid") is False

    monkeypatch.setattr(signup_module, "_dns_resolver", Resolver(exc=RuntimeError("boom")))
    assert signup_module._email_domain_ok("a@example.invalid") is False

    monkeypatch.setattr(signup_module, "_dns_resolver", Resolver(exc=TimeoutError("slow")))
    assert signup_module._email_domain_ok("a@example.invalid") is False


def test_dns_timeout_no_loop_vira_400(signup_module, monkeypatch):
    fake = _FakeSupabase()
    monkeypatch.setattr(signup_module, "get_supabase", lambda: fake)
    monkeypatch.setattr(signup_module, "_send_welcome_email", lambda *a, **k: None)

    original_wait_for = asyncio.wait_for

    async def fake_wait_for(coro, timeout):
        coro.close()
        raise asyncio.TimeoutError()

    monkeypatch.setattr(signup_module.asyncio, "wait_for", fake_wait_for)
    try:
        app = FastAPI()
        app.include_router(signup_module.router)
        client = TestClient(app)
        resp = client.post("/api/auth/signup", json=_VALID)
    finally:
        monkeypatch.setattr(signup_module.asyncio, "wait_for", original_wait_for)

    assert resp.status_code == 400


def test_welcome_email_escapa_html(signup_module, monkeypatch):
    captured = {}
    monkeypatch.setattr(signup_module, "send_email", lambda params: captured.update(params))
    school = "<script>Escola & \"Citações\" 'aspas'</script>"
    url = "https://example.invalid/confirm?token=a&b=<tag>"

    signup_module._send_welcome_email("destino@example.invalid", school, url)

    html = captured["html"]
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert "&amp;" in html
    assert "&quot;" in html
    assert "&#x27;" in html
    assert 'href="https://example.invalid/confirm?token=a&amp;b=&lt;tag&gt;"' in html
    assert captured["to"] == ["destino@example.invalid"]


class _Resp:
    def __init__(self, data):
        self.data = data


class _Tbl:
    def __init__(self, fake):
        self.fake = fake

    def select(self, *_a, **_k):
        return self

    def eq(self, *_a, **_k):
        return self

    def limit(self, *_a, **_k):
        return self

    def insert(self, row):
        self.fake.inserted.append(row)
        return self

    def execute(self):
        if self.fake.existing and self.fake.inserted:
            return _Resp([self.fake.inserted[-1]])
        return _Resp(self.fake.existing)


class _Admin:
    def __init__(self, fake):
        self.fake = fake

    def create_user(self, payload):
        self.fake.created = payload
        return SimpleNamespace(user=SimpleNamespace(id="uuid-1"))

    def delete_user(self, user_id):
        self.fake.deleted.append(user_id)


class _FakeSupabase:
    def __init__(self, existing=None):
        self.existing = existing or []
        self.inserted = []
        self.created = None
        self.deleted = []
        self.auth = SimpleNamespace(admin=_Admin(self))

    def table(self, _name):
        return _Tbl(self)


_VALID = {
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


def test_falha_do_welcome_mantem_cadastro_201(signup_module, monkeypatch, caplog):
    fake = _FakeSupabase()
    monkeypatch.setattr(signup_module, "get_supabase", lambda: fake)
    marker = secrets.token_hex(16)

    def failing_welcome(*_a, **_k):
        raise RuntimeError(marker)

    monkeypatch.setattr(signup_module, "_send_welcome_email", failing_welcome)
    app = FastAPI()
    app.include_router(signup_module.router)
    client = TestClient(app)

    with caplog.at_level(logging.ERROR):
        resp = client.post("/api/auth/signup", json=_VALID)

    assert resp.status_code == 201
    assert marker not in resp.text
    assert marker not in caplog.text
    assert "pessoa@example.invalid" not in caplog.text


def test_falha_no_cadastro_nao_agenda_email(signup_module, monkeypatch):
    fake = _FakeSupabase(existing=[{"id": "existente", "is_active": True}])
    monkeypatch.setattr(signup_module, "get_supabase", lambda: fake)
    called = []
    monkeypatch.setattr(signup_module, "_send_welcome_email", lambda *a, **k: called.append(1))
    app = FastAPI()
    app.include_router(signup_module.router)
    client = TestClient(app)

    resp = client.post("/api/auth/signup", json=_VALID)

    assert resp.status_code == 409
    assert called == []
    assert fake.created is None


def test_dns_e_envio_executados_fora_da_thread_do_loop(signup_module, monkeypatch):
    fake = _FakeSupabase()
    monkeypatch.setattr(signup_module, "get_supabase", lambda: fake)
    idents = {}
    main_ident = threading.get_ident()

    def fake_dns(email):
        idents["dns"] = threading.get_ident()
        return True

    def fake_welcome(email, nome, url):
        idents["welcome"] = threading.get_ident()

    monkeypatch.setattr(signup_module, "_email_domain_ok", fake_dns)
    monkeypatch.setattr(signup_module, "_send_welcome_email", fake_welcome)

    async def run():
        scope = {
            "type": "http",
            "method": "POST",
            "path": "/api/auth/signup",
            "headers": [],
            "client": ("203.0.113.1", 1234),
            "server": ("testserver", 80),
            "scheme": "http",
            "root_path": "",
            "query_string": b"",
        }
        request = Request(scope)
        background_tasks = BackgroundTasks()
        response = await signup_module.signup(
            signup_module.SignupRequest(**_VALID),
            request,
            background_tasks,
        )
        await background_tasks()
        return response

    response = asyncio.run(run())

    assert response["success"] is True
    assert idents["dns"] != main_ident
    assert idents["welcome"] != main_ident
