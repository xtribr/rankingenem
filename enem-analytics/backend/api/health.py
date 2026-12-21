"""Liveness sem dependências e prontidão limitada a uma consulta concorrente por worker."""
import asyncio
from functools import lru_cache
import logging
import os
from time import monotonic

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
import httpx

from data.release import verify

router = APIRouter()
logger = logging.getLogger('uvicorn.error')


@lru_cache(maxsize=1)
def release_year():
    # Imagem imutável: apenas resultados válidos ficam em cache.
    return verify()['results_year']


async def check_dependencies():
    year = await asyncio.to_thread(release_year)
    key = os.environ['SUPABASE_SERVICE_KEY']
    url = os.environ['SUPABASE_URL'].rstrip('/') + '/rest/v1/enem_results'
    async with httpx.AsyncClient(timeout=2.0) as client:
        result = await client.get(url, params={'select': 'ano', 'ano': f'eq.{year}', 'limit': 1},
                                  headers={'apikey': key, 'Authorization': 'Bearer ' + key})
        result.raise_for_status()
        if result.json() != [{'ano': year}]:
            raise ValueError('Edição do ranking indisponível')


class Readiness:
    def __init__(self):
        self.lock = asyncio.Lock()
        self.until = 0
        self.ok = None

    async def probe(self):
        async with self.lock:
            if monotonic() >= self.until:
                try:
                    await asyncio.wait_for(check_dependencies(), timeout=4)
                    ok = True
                except Exception as exc:
                    ok = False
                    if self.ok is not False:
                        logger.warning('readiness indisponível: %s', type(exc).__name__)
                if ok and self.ok is False:
                    logger.info('readiness recuperada')
                self.ok = ok
                self.until = monotonic() + (15 if ok else 3)
            return self.ok


@router.get('/health')
async def health():
    return {'status': 'healthy', 'service': 'enem-analytics-api'}


@router.get('/ready', responses={503: {'description': 'Dependência indisponível'}})
async def ready(request: Request):
    ok = await request.app.state.readiness.probe()
    return JSONResponse({'status': 'ready' if ok else 'unavailable'}, status_code=200 if ok else 503,
                        headers={'Cache-Control': 'no-store'})


async def monitor(request: Request, call_next):
    started = monotonic()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        elapsed = monotonic() - started
        if status >= 500 or elapsed >= 2:
            template = getattr(request.scope.get('route'), 'path', 'unmatched')
            logger.warning('http method=%s route=%s status=%d duration_ms=%.0f',
                           request.method, template, status, elapsed * 1000)
