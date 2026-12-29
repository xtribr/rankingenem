"""Rate-limit compartilhado: janela, memória e identidade do cliente."""

from concurrent.futures import ThreadPoolExecutor
import threading

import pytest
from starlette.requests import Request

from api.rate_limit import SlidingWindowLimiter, client_ip


class FakeClock:
    def __init__(self, now: float = 0.0):
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def _request(client=("203.0.113.10", 1234), headers=None):
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/",
        "headers": headers or [],
        "client": client,
    }
    return Request(scope)


def test_cinco_tentativas_admitidas_e_sexta_bloqueada():
    limiter = SlidingWindowLimiter(limit=5, window_seconds=3600, clock=FakeClock())
    assert [limiter.is_limited("cliente") for _ in range(5)] == [False] * 5
    assert limiter.is_limited("cliente") is True


def test_headers_de_proxy_nao_alteram_identidade():
    request = _request(
        client=("203.0.113.10", 1234),
        headers=[
            (b"x-forwarded-for", b"198.51.100.1"),
            (b"x-real-ip", b"198.51.100.2"),
            (b"forwarded", b"for=198.51.100.3"),
        ],
    )
    assert client_ip(request) == "203.0.113.10"


def test_clientes_distintos_tem_janelas_independentes():
    limiter = SlidingWindowLimiter(limit=2, window_seconds=60, clock=FakeClock())
    assert limiter.is_limited("a") is False
    assert limiter.is_limited("a") is False
    assert limiter.is_limited("a") is True
    assert limiter.is_limited("b") is False


def test_request_sem_client_usa_bucket_unknown():
    assert client_ip(_request(client=None)) == "unknown"
    request = Request({"type": "http", "headers": [], "client": None})
    assert client_ip(request) == "unknown"


def test_fronteira_exata_da_janela_libera():
    clock = FakeClock(100.0)
    limiter = SlidingWindowLimiter(limit=1, window_seconds=3600, clock=clock)
    assert limiter.is_limited("x") is False
    clock.advance(3599.9)
    assert limiter.is_limited("x") is True
    clock.advance(0.1)
    assert limiter.is_limited("x") is False


def test_requisicoes_rejeitadas_nao_prolongam_janela():
    clock = FakeClock(0.0)
    limiter = SlidingWindowLimiter(limit=1, window_seconds=10, clock=clock)
    assert limiter.is_limited("x") is False
    clock.advance(9.0)
    assert limiter.is_limited("x") is True
    clock.advance(1.0)
    assert limiter.is_limited("x") is False


def test_capacidade_esgotada_nao_remove_entrada_ativa():
    clock = FakeClock(0.0)
    limiter = SlidingWindowLimiter(
        limit=2,
        window_seconds=60,
        max_clients=2,
        clock=clock,
    )
    assert limiter.is_limited("a") is False
    assert limiter.is_limited("b") is False
    assert limiter.is_limited("c") is True
    assert len(limiter) == 2
    assert limiter.is_limited("a") is False


def test_entradas_expiradas_sao_removidas():
    clock = FakeClock(0.0)
    limiter = SlidingWindowLimiter(
        limit=1,
        window_seconds=10,
        max_clients=1,
        clock=clock,
    )
    assert limiter.is_limited("a") is False
    clock.advance(10.0)
    assert limiter.is_limited("b") is False
    assert len(limiter) == 1


def test_dois_limitadores_independentes():
    clock = FakeClock(0.0)
    one = SlidingWindowLimiter(limit=1, window_seconds=60, clock=clock)
    two = SlidingWindowLimiter(limit=1, window_seconds=60, clock=clock)
    assert one.is_limited("x") is False
    assert one.is_limited("x") is True
    assert two.is_limited("x") is False
    one.clear()
    assert len(one) == 0
    assert len(two) == 1


def test_chamadas_concorrentes_admitem_no_maximo_cinco():
    limiter = SlidingWindowLimiter(limit=5, window_seconds=60, clock=FakeClock())
    barrier = threading.Barrier(12)

    def attempt():
        barrier.wait()
        return limiter.is_limited("concorrente")

    with ThreadPoolExecutor(max_workers=12) as executor:
        results = list(executor.map(lambda _: attempt(), range(12)))

    assert results.count(False) == 5
    assert results.count(True) == 7
