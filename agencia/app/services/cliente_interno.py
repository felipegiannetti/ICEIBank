"""Sprint 4 - cliente HTTP para chamadas agencia-a-agencia (Bully e 2PC).

Centraliza o cabecalho do segredo compartilhado (o mesmo que /interno/* usa
desde o Sprint 2 - ver app/security.verificar_segredo_interno) para que
nenhuma chamada interna saia sem ele.
"""

import httpx

from app import config

CABECALHO_SEGREDO = "X-Internal-Secret"


def _cabecalhos() -> dict:
    return {CABECALHO_SEGREDO: config.TOKEN_INTERNO}


def post(url: str, caminho: str, corpo: dict, timeout: float | None = None) -> httpx.Response:
    timeout = config.TWO_PC_TIMEOUT_HTTP if timeout is None else timeout
    return httpx.post(f"{url}{caminho}", json=corpo, headers=_cabecalhos(), timeout=timeout)


def get(url: str, caminho: str, timeout: float | None = None) -> httpx.Response:
    timeout = config.TWO_PC_TIMEOUT_HTTP if timeout is None else timeout
    return httpx.get(f"{url}{caminho}", headers=_cabecalhos(), timeout=timeout)
