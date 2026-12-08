"""Cliente do sistema de RH, para as perguntas sobre a situação do próprio colaborador."""

import re

import httpx

from . import config

# Os serviços internos (uvicorn) fecham conexões ociosas após 5 s. Expirar antes evita
# reaproveitar uma conexão já fechada pelo servidor ("Connection reset by peer").
KEEPALIVE = httpx.Limits(keepalive_expiry=2.0)

_client = httpx.Client(base_url=config.HR_BASE_URL, timeout=5.0, limits=KEEPALIVE)

PERSONAL = re.compile(r"\b(eu|meu|minha|meus|minhas)\b", re.IGNORECASE)


def is_personal(question: str) -> bool:
    return bool(PERSONAL.search(question))


def get_employee(tenant_id: str, employee_id: str) -> dict | None:
    path = f"/tenants/{tenant_id}/employees/{employee_id}"
    try:
        response = _client.get(path)
    except (httpx.ReadError, httpx.RemoteProtocolError):
        # GET é idempotente: uma nova tentativa numa conexão nova é segura.
        response = _client.get(path)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.json()
