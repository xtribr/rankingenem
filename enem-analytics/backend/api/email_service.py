import os

import requests


class EmailUnavailable(RuntimeError):
    pass


def send_email(params: dict) -> None:
    api_key = os.getenv("RESEND_API_KEY", "").strip()
    if not api_key:
        raise EmailUnavailable()

    response = requests.post(
        "https://api.resend.com/emails",
        headers={"Authorization": f"Bearer {api_key}"},
        json=params,
        timeout=(3.0, 7.0),
        allow_redirects=False,
    )

    if not 200 <= response.status_code < 300:
        raise EmailUnavailable()
