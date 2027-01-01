"""Cadastro self-service (vitrine pública / funil de leads) — modelo A.

Cria o usuário no Supabase Auth (service key) com a senha informada e o perfil
em `profiles` (is_admin=False), liberando acesso imediato. O e-mail de
boas-vindas (confirmação) é NÃO-bloqueante. Higiene: honeypot, e-mails
descartáveis, MX (se dnspython instalado) e rate-limit por IP.
"""

import asyncio
import html
import logging
import os
import time
from urllib.parse import urlsplit

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from jose import JWTError, jwt
from pydantic import BaseModel, EmailStr, Field

from ..email_service import send_email
from ..rate_limit import SlidingWindowLimiter, client_ip
from ..safe_logging import log_failure
from .supabase_service import get_supabase

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["Cadastro"])

_CONFIRM_TTL_SECONDS = 24 * 60 * 60

# E-mails descartáveis (lista curta; ampliável).
DISPOSABLE_DOMAINS = {
    "mailinator.com", "tempmail.com", "10minutemail.com", "guerrillamail.com",
    "yopmail.com", "trashmail.com", "getnada.com", "throwawaymail.com",
    "temp-mail.org", "fakeinbox.com", "sharklasers.com", "maildrop.cc",
    "dispostable.com", "mailnesia.com",
}

# Checagem de MX só se dnspython estiver disponível (opcional, sem nova dependência).
try:  # pragma: no cover - depende do ambiente
    import dns.resolver as _dns_resolver
except Exception:  # noqa: BLE001
    _dns_resolver = None

_signup_limiter = SlidingWindowLimiter(limit=5, window_seconds=3600)


class SignupRequest(BaseModel):
    codigo_inep: str = Field(..., min_length=1)
    nome_escola: str = Field(..., min_length=1)
    nome_contato: str = Field(..., min_length=2)
    cargo: str = Field(..., min_length=1)
    email: EmailStr
    telefone: str = Field(..., min_length=8)
    senha: str = Field(..., min_length=6)
    aceite_termos: bool
    website: str = ""  # honeypot — deve chegar vazio


def _get_confirm_secret() -> str:
    secret = os.getenv("SUPABASE_SERVICE_KEY", "").strip()
    if not secret:
        raise HTTPException(
            status_code=503,
            detail="Serviço de confirmação indisponível.",
        )
    return secret


def _public_api_base_url() -> str:
    raw = os.getenv("PUBLIC_API_URL", "").strip()
    if not raw:
        return "https://api.rankingenem.com"

    try:
        parts = urlsplit(raw)
    except ValueError:
        valid = False
    else:
        valid = (
            parts.scheme in {"http", "https"}
            and bool(parts.netloc)
            and bool(parts.hostname)
            and parts.username is None
            and parts.password is None
            and not parts.query
            and not parts.fragment
            and "?" not in raw
            and "#" not in raw
        )

    if not valid:
        raise HTTPException(
            status_code=503,
            detail="Serviço de cadastro indisponível.",
        )
    return raw.rstrip("/")


def _email_domain_ok(email: str) -> bool:
    domain = email.rsplit("@", 1)[-1].lower()
    if domain in DISPOSABLE_DOMAINS:
        return False
    if _dns_resolver is not None:
        try:
            answers = _dns_resolver.resolve(
                domain,
                "MX",
                lifetime=3.0,
            )
            return len(answers) > 0
        except Exception:  # noqa: BLE001 - domínio sem MX / inexistente
            return False
    return True


def _make_confirm_token(user_id: str, secret: str) -> str:
    now = int(time.time())
    return jwt.encode(
        {
            "sub": user_id,
            "purpose": "email_confirm",
            "iat": now,
            "exp": now + _CONFIRM_TTL_SECONDS,
        },
        secret,
        algorithm="HS256",
    )


def _decode_confirm_token(token: str, secret: str) -> str:
    try:
        claims = jwt.decode(
            token,
            secret,
            algorithms=["HS256"],
            options={
                "require_exp": True,
                "verify_exp": True,
                "require_sub": True,
            },
        )

        subject = claims.get("sub")
        expiration = claims.get("exp")

        if (
            claims.get("purpose") != "email_confirm"
            or not isinstance(subject, str)
            or not subject.strip()
            or type(expiration) is not int
            or expiration <= int(time.time())
        ):
            raise ValueError()

        return subject

    except (JWTError, ValueError, TypeError, OverflowError):
        raise HTTPException(
            status_code=400,
            detail="Token inválido ou expirado.",
        ) from None


def _send_welcome_email(email: str, nome_escola: str, confirm_url: str) -> None:
    """Envia o e-mail de boas-vindas via serviço de e-mail."""
    safe_school = html.escape(nome_escola, quote=True)
    safe_url = html.escape(confirm_url, quote=True)
    params = {
        "from": "X-TRI Escolas <contato@xtri.online>",
        "to": [email],
        "subject": "Bem-vindo ao Ranking ENEM XTRI",
        "html": (
            f"<p>Olá! O acesso da <strong>{safe_school}</strong> ao Ranking ENEM XTRI "
            f"já está ativo.</p>"
            f"<p>Para confirmar seu e-mail, clique aqui: "
            f"<a href=\"{safe_url}\">confirmar e-mail</a>.</p>"
            f"<p>Se você não solicitou este cadastro, ignore esta mensagem.</p>"
        ),
    }
    send_email(params)


async def _deliver_welcome(
    email: str,
    nome_escola: str,
    confirm_url: str,
) -> None:
    try:
        await asyncio.wait_for(
            asyncio.to_thread(
                _send_welcome_email,
                email,
                nome_escola,
                confirm_url,
            ),
            timeout=12.0,
        )
    except Exception:
        logger.exception(
            "Falha no envio da confirmação.",
            exc_info=False,
        )


@router.post("/signup", status_code=status.HTTP_201_CREATED)
async def signup(
    payload: SignupRequest,
    request: Request,
    background_tasks: BackgroundTasks,
):
    """Cadastro self-service — cria a conta e libera acesso imediato (modelo A)."""
    # Honeypot anti-bot
    if payload.website:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cadastro inválido.")

    if not payload.aceite_termos:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="É necessário aceitar os Termos de Uso.",
        )

    secret = _get_confirm_secret()
    api_base = _public_api_base_url()

    if _signup_limiter.is_limited(client_ip(request)):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Muitas tentativas. Tente novamente mais tarde.",
        )

    try:
        domain_ok = await asyncio.wait_for(
            asyncio.to_thread(_email_domain_ok, str(payload.email)),
            timeout=4.0,
        )
    except asyncio.TimeoutError:
        domain_ok = False

    if not domain_ok:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Use um e-mail válido e não descartável.",
        )

    supabase = get_supabase()

    # 1 escola : 1 perfil — mas um cadastro ANTERIOR removido/desativado não pode
    # bloquear um novo cadastro (auto-cura). Só perfis ATIVOS barram.
    existing = (
        supabase.table("profiles")
        .select("id, is_active")
        .eq("codigo_inep", payload.codigo_inep)
        .limit(1)
        .execute()
    )
    if existing.data:
        prev = existing.data[0]
        if prev.get("is_active"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Esta escola já está cadastrada. Faça login ou fale com o suporte.",
            )
        # Resíduo de um cadastro removido/inativo → limpa (perfil + usuário de auth)
        # para liberar o código INEP e evitar conflito de unicidade.
        try:
            supabase.table("profiles").delete().eq("id", prev["id"]).execute()
            supabase.auth.admin.delete_user(prev["id"])
        except Exception as exc:  # noqa: BLE001 - melhor-esforço; segue o cadastro
            log_failure(logger, "Falha ao limpar cadastro inativo", exc)

    # Cria usuário no Supabase Auth (acesso imediato → email_confirm=True).
    # NÃO gravamos is_admin no user_metadata (is_admin vem só da tabela profiles).
    try:
        auth_response = supabase.auth.admin.create_user(
            {
                "email": str(payload.email),
                "password": payload.senha,
                "email_confirm": True,
                "user_metadata": {
                    "codigo_inep": payload.codigo_inep,
                    "nome_escola": payload.nome_escola,
                },
            }
        )
    except Exception as exc:  # noqa: BLE001
        if "already" in str(exc).lower():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Este e-mail já está cadastrado. Faça login.",
            )
        log_failure(logger, "Falha ao criar usuário no Supabase Auth", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erro ao criar a conta.",
        ) from None

    if not auth_response.user:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erro ao criar a conta.",
        )

    user_id = auth_response.user.id

    # Perfil (lead) — is_admin SEMPRE False.
    try:
        supabase.table("profiles").insert(
            {
                "id": user_id,
                "codigo_inep": payload.codigo_inep,
                "nome_escola": payload.nome_escola,
                "is_admin": False,
                "is_active": True,
                "nome_contato": payload.nome_contato,
                "cargo": payload.cargo,
                "telefone": payload.telefone,
                "email_verified": False,
                "origem": "cadastro_publico",
            }
        ).execute()
    except Exception as exc:  # noqa: BLE001
        log_failure(logger, "Falha ao criar perfil", exc)
        try:
            supabase.auth.admin.delete_user(user_id)
        except Exception:  # noqa: BLE001
            pass
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erro ao criar o perfil da escola.",
        ) from None

    # Welcome email (não-bloqueante).
    token = _make_confirm_token(user_id, secret)
    confirm_url = f"{api_base}/api/auth/confirm?token={token}"
    background_tasks.add_task(
        _deliver_welcome,
        str(payload.email),
        payload.nome_escola,
        confirm_url,
    )

    return {"success": True, "codigo_inep": payload.codigo_inep, "email": str(payload.email)}


@router.get("/confirm")
async def confirm_email(token: str):
    """Confirma o e-mail (flag não-bloqueante) e redireciona para a vitrine."""
    secret = _get_confirm_secret()
    subject = _decode_confirm_token(token, secret)

    try:
        supabase = get_supabase()
        supabase.table("profiles").update({"email_verified": True}).eq(
            "id", subject
        ).execute()
    except Exception as exc:  # noqa: BLE001
        log_failure(logger, "Falha ao confirmar e-mail", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Erro ao confirmar e-mail."
        ) from None

    frontend = os.getenv("FRONTEND_PUBLIC_URL", "https://rankingenem.com")
    return RedirectResponse(url=f"{frontend}/?email_confirmado=1")
