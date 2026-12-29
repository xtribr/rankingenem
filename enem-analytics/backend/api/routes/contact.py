"""Contact form endpoint"""
import asyncio
import html
import logging
import os

from fastapi import APIRouter, HTTPException, Request
from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
)

from api.email_service import EmailUnavailable, send_email
from api.rate_limit import SlidingWindowLimiter, client_ip
from api.safe_logging import log_failure

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/contact", tags=["Contact"])

_contact_limiter = SlidingWindowLimiter(limit=5, window_seconds=3600)


class ContactForm(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    nome: str = Field(min_length=2, max_length=120)
    telefone: str = Field(min_length=8, max_length=32)
    nome_escola: str = Field(min_length=2, max_length=200)
    cargo: str = Field(min_length=1, max_length=100)
    conhecia_xtri: bool
    comentarios: str = Field(default="", max_length=2000)
    email: EmailStr | None = None

    @field_validator("email", mode="before")
    @classmethod
    def empty_email_is_none(cls, value):
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("nome", "telefone", "nome_escola", "cargo")
    @classmethod
    def reject_header_breaks(cls, value: str) -> str:
        if any(char in value for char in ("\r", "\n", "\x00")):
            raise ValueError("Campo inválido.")
        return value

    @field_validator("telefone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        digits = "".join(c for c in value if c.isascii() and c.isdigit())
        if not 8 <= len(digits) <= 15:
            raise ValueError("Telefone inválido.")
        if any(c not in "0123456789 ()+-." for c in value):
            raise ValueError("Telefone inválido.")
        return value


@router.post("")
async def send_contact(form: ContactForm, request: Request):
    """Send contact form via email"""
    if _contact_limiter.is_limited(client_ip(request)):
        raise HTTPException(
            status_code=429,
            detail="Muitas tentativas. Tente novamente mais tarde.",
        )

    if not os.getenv("RESEND_API_KEY", "").strip():
        raise HTTPException(
            status_code=503,
            detail="Serviço de contato indisponível.",
        )

    nome = html.escape(form.nome)
    telefone = html.escape(form.telefone)
    nome_escola = html.escape(form.nome_escola)
    cargo = html.escape(form.cargo)
    comentarios = html.escape(form.comentarios) if form.comentarios else "Nenhum comentário"
    email = html.escape(form.email) if form.email else ""

    email_row = ""
    if email:
        email_row = f"""
            <tr>
                <td style="padding: 8px; border: 1px solid #ddd;"><strong>E-mail</strong></td>
                <td style="padding: 8px; border: 1px solid #ddd;">{email}</td>
            </tr>"""

    html_content = f"""
        <h2>Novo Contato - X-TRI Escolas</h2>
        <table style="border-collapse: collapse; width: 100%;">
            <tr>
                <td style="padding: 8px; border: 1px solid #ddd;"><strong>Nome</strong></td>
                <td style="padding: 8px; border: 1px solid #ddd;">{nome}</td>
            </tr>
            <tr>
                <td style="padding: 8px; border: 1px solid #ddd;"><strong>Telefone/WhatsApp</strong></td>
                <td style="padding: 8px; border: 1px solid #ddd;">{telefone}</td>
            </tr>
            <tr>
                <td style="padding: 8px; border: 1px solid #ddd;"><strong>Escola</strong></td>
                <td style="padding: 8px; border: 1px solid #ddd;">{nome_escola}</td>
            </tr>
            <tr>
                <td style="padding: 8px; border: 1px solid #ddd;"><strong>Cargo</strong></td>
                <td style="padding: 8px; border: 1px solid #ddd;">{cargo}</td>
            </tr>{email_row}
            <tr>
                <td style="padding: 8px; border: 1px solid #ddd;"><strong>Conhecia a XTRI?</strong></td>
                <td style="padding: 8px; border: 1px solid #ddd;">{"Sim" if form.conhecia_xtri else "Não"}</td>
            </tr>
        </table>

        <h3>Comentários</h3>
        <p style="background: #f5f5f5; padding: 12px; border-radius: 8px;">
            {comentarios}
        </p>
        """

    params = {
        "from": "X-TRI Escolas <contato@xtri.online>",
        "to": ["contato@xtri.online"],
        "subject": f"Novo Contato - {nome_escola}",
        "html": html_content,
    }

    try:
        await asyncio.wait_for(
            asyncio.to_thread(send_email, params),
            timeout=12.0,
        )
    except EmailUnavailable:
        logger.warning("Serviço de contato indisponível.")
        raise HTTPException(
            status_code=503,
            detail="Serviço de contato indisponível.",
        ) from None
    except asyncio.TimeoutError:
        logger.exception("Timeout no contato.", exc_info=False)
        raise HTTPException(
            status_code=503,
            detail="Serviço de contato indisponível.",
        ) from None
    except Exception as exc:
        log_failure(logger, "Falha no contato", exc)
        raise HTTPException(
            status_code=500,
            detail="Não foi possível enviar a mensagem.",
        ) from None

    return {"success": True, "message": "Mensagem enviada com sucesso"}
