"""Contrato, validação e hardening de POST /api/contact."""

import asyncio
import logging
import secrets
import threading
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.requests import Request


BASE = {
    "nome": "Ana Silva",
    "telefone": "(11) 98888-7777",
    "nome_escola": "Escola Teste",
    "cargo": "Diretor(a)",
    "conhecia_xtri": True,
    "comentarios": "Comentario valido",
}


@pytest.fixture
def contact_env(monkeypatch):
    import api.routes.contact as contact

    contact._contact_limiter.clear()
    monkeypatch.setenv("RESEND_API_KEY", "re_synthetic_key")
    sent = []
    monkeypatch.setattr(contact, "send_email", lambda params: sent.append(params))
    app = FastAPI()
    app.include_router(contact.router)
    return TestClient(app), contact, sent


def test_payload_anterior_sem_email(contact_env):
    client, _, sent = contact_env
    resp = client.post("/api/contact", json=BASE)
    assert resp.status_code == 200
    assert resp.json() == {"success": True, "message": "Mensagem enviada com sucesso"}
    assert len(sent) == 1
    assert "E-mail" not in sent[0]["html"]


def test_email_valido_invalido_vazio_e_ausente(contact_env):
    client, _, sent = contact_env
    ok = client.post("/api/contact", json={**BASE, "email": "pessoa@escola-sintetica.com"})
    assert ok.status_code == 200
    assert "pessoa@escola-sintetica.com" in sent[0]["html"]

    invalid = client.post("/api/contact", json={**BASE, "email": "invalido"})
    assert invalid.status_code == 422

    empty = client.post("/api/contact", json={**BASE, "email": ""})
    assert empty.status_code == 200
    assert "E-mail" not in sent[1]["html"]


@pytest.mark.parametrize("field", ["nome", "telefone", "nome_escola", "cargo"])
@pytest.mark.parametrize("value", ["", "   ", None])
def test_campos_obrigatorios_ausentes_ou_espacos(contact_env, field, value):
    client, _, _ = contact_env
    payload = dict(BASE)
    if value is None:
        payload.pop(field)
    else:
        payload[field] = value
    resp = client.post("/api/contact", json=payload)
    assert resp.status_code == 422


@pytest.mark.parametrize(
    "field,value,expected",
    [
        ("nome", "A", 422),
        ("nome", "A" * 120, 200),
        ("nome", "A" * 121, 422),
        ("nome_escola", "E", 422),
        ("nome_escola", "E" * 200, 200),
        ("nome_escola", "E" * 201, 422),
        ("cargo", "", 422),
        ("cargo", "C" * 100, 200),
        ("cargo", "C" * 101, 422),
        ("comentarios", "", 200),
        ("comentarios", "C" * 2000, 200),
        ("comentarios", "C" * 2001, 422),
    ],
)
def test_limites_minimos_e_maximos(contact_env, field, value, expected):
    client, _, _ = contact_env
    resp = client.post("/api/contact", json={**BASE, field: value})
    assert resp.status_code == expected


@pytest.mark.parametrize(
    "telefone,expected",
    [
        ("(11) 98888-7777", 200),
        ("11988887777", 200),
        ("+55 11 98888-7777", 200),
        ("1234567", 422),
        ("1234567890123456", 422),
        ("12345678x", 422),
        ("abcdefgh", 422),
    ],
)
def test_telefone_formatado_e_invalido(contact_env, telefone, expected):
    client, _, _ = contact_env
    resp = client.post("/api/contact", json={**BASE, "telefone": telefone})
    assert resp.status_code == expected


def test_comentario_multilinha_valido(contact_env):
    client, _, sent = contact_env
    resp = client.post("/api/contact", json={**BASE, "comentarios": "linha 1\nlinha 2"})
    assert resp.status_code == 200
    assert "linha 1\nlinha 2" in sent[0]["html"]


@pytest.mark.parametrize("field", ["nome", "telefone", "nome_escola", "cargo"])
def test_rejeita_quebra_de_linha_em_campos_de_assunto(contact_env, field):
    client, _, _ = contact_env
    value = "Escola\nBcc: x" if field != "telefone" else "11988887777\nx"
    resp = client.post("/api/contact", json={**BASE, field: value})
    assert resp.status_code == 422


def test_escape_html_em_todos_os_campos_interpolados(contact_env):
    client, _, sent = contact_env
    payload = {
        **BASE,
        "nome": "<script>alert(1)</script>",
        "nome_escola": "Escola & <Cia>",
        "cargo": "Diretor & <x>",
        "comentarios": "<b>ok</b> & \"x\" 'y'",
    }
    resp = client.post("/api/contact", json=payload)
    assert resp.status_code == 200
    html = sent[0]["html"]
    assert "<script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "Escola &amp; &lt;Cia&gt;" in html
    assert "Diretor &amp; &lt;x&gt;" in html
    assert "&lt;b&gt;ok&lt;/b&gt; &amp; &quot;x&quot; &#x27;y&#x27;" in html
    assert "<Cia>" not in sent[0]["subject"]


def test_sexta_tentativa_bloqueada(contact_env):
    client, _, _ = contact_env
    for _ in range(5):
        assert client.post("/api/contact", json=BASE).status_code == 200
    blocked = client.post("/api/contact", json=BASE)
    assert blocked.status_code == 429
    assert blocked.json()["detail"] == "Muitas tentativas. Tente novamente mais tarde."


def test_x_forwarded_for_nao_renova_limite(contact_env):
    client, _, _ = contact_env
    for index in range(5):
        resp = client.post(
            "/api/contact",
            json=BASE,
            headers={"X-Forwarded-For": f"198.51.100.{index}"},
        )
        assert resp.status_code == 200
    blocked = client.post(
        "/api/contact",
        json=BASE,
        headers={"X-Forwarded-For": "203.0.113.200"},
    )
    assert blocked.status_code == 429


def test_servico_ausente_503(contact_env, monkeypatch):
    client, contact, sent = contact_env
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    resp = client.post("/api/contact", json=BASE)
    assert resp.status_code == 503
    assert resp.json()["detail"] == "Serviço de contato indisponível."
    assert sent == []


def test_servico_ausente_503_nao_consome_cota(contact_env, monkeypatch):
    client, contact, sent = contact_env
    monkeypatch.delenv("RESEND_API_KEY", raising=False)

    for _ in range(6):
        resp = client.post("/api/contact", json=BASE)
        assert resp.status_code == 503

    assert sent == []
    monkeypatch.setenv("RESEND_API_KEY", "re_synthetic_key")
    ok = client.post("/api/contact", json=BASE)
    assert ok.status_code == 200
    assert len(sent) == 1


def test_email_unavailable_503(contact_env, monkeypatch):
    client, contact, _ = contact_env

    def raise_unavailable(_params):
        raise contact.EmailUnavailable()

    monkeypatch.setattr(contact, "send_email", raise_unavailable)
    resp = client.post("/api/contact", json=BASE)
    assert resp.status_code == 503


def test_falha_de_entrega_500_seguro(contact_env, monkeypatch, caplog):
    client, contact, _ = contact_env
    marker = secrets.token_hex(16)

    def fail(_params):
        raise RuntimeError(marker)

    monkeypatch.setattr(contact, "send_email", fail)
    with caplog.at_level(logging.ERROR):
        resp = client.post("/api/contact", json=BASE)

    assert resp.status_code == 500
    assert resp.json()["detail"] == "Não foi possível enviar a mensagem."
    assert marker not in resp.text
    assert marker not in caplog.text


def test_timeout_global_503(contact_env, monkeypatch):
    client, contact, _ = contact_env
    monkeypatch.setattr(contact, "send_email", lambda _params: time.sleep(0.2))
    original_wait_for = asyncio.wait_for

    async def fast_wait_for(coro, timeout):
        return await original_wait_for(coro, 0.01)

    monkeypatch.setattr(contact.asyncio, "wait_for", fast_wait_for)
    try:
        resp = client.post("/api/contact", json=BASE)
    finally:
        monkeypatch.setattr(contact.asyncio, "wait_for", original_wait_for)

    assert resp.status_code == 503
    assert resp.json()["detail"] == "Serviço de contato indisponível."


def test_transporte_em_thread_separada(contact_env, monkeypatch):
    _, contact, _ = contact_env
    main_ident = threading.get_ident()
    captured = {}

    def fake_send(params):
        captured["ident"] = threading.get_ident()
        captured["params"] = params

    monkeypatch.setattr(contact, "send_email", fake_send)
    contact._contact_limiter.clear()

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/contact",
        "headers": [],
        "client": ("203.0.113.9", 1234),
        "server": ("testserver", 80),
        "scheme": "http",
        "root_path": "",
        "query_string": b"",
    }
    form = contact.ContactForm(**BASE)
    response = asyncio.run(contact.send_contact(form, Request(scope)))

    assert response["success"] is True
    assert captured["ident"] != main_ident
