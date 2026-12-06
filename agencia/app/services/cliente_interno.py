"""Sprint 4 - cliente HTTP para chamadas agencia-a-agencia (Bully e 2PC).

Centraliza o cabecalho do segredo compartilhado (o mesmo que /interno/* usa
desde o Sprint 2 - ver app/security.verificar_segredo_interno) para que
nenhuma chamada interna saia sem ele.
"""

import concurrent.futures

import httpx

from app import config

CABECALHO_SEGREDO = "X-Internal-Secret"

# O timeout do httpx cobre a conexao TCP e a leitura, mas NAO cobre, em todos
# os casos, uma resolucao de DNS que trava - observado na pratica contra uma
# agencia derrubada de verdade (`docker compose stop`): o DNS interno do
# Docker para de resolver o nome do servico, e essa falha de getaddrinfo pode
# demorar bem mais que os 2s configurados para ser reportada (chegou a ~12s
# em teste real). Por isso a chamada roda numa thread separada e o prazo e
# imposto de fora, pelo relogio de parede (ThreadPoolExecutor.result), nao
# apenas pelo que a biblioteca HTTP decide respeitar por dentro.
_EXECUTOR = concurrent.futures.ThreadPoolExecutor(max_workers=16, thread_name_prefix="cliente-interno")


def _cabecalhos() -> dict:
    return {CABECALHO_SEGREDO: config.TOKEN_INTERNO}


def _com_prazo_rigoroso(chamada, timeout: float):
    futuro = _EXECUTOR.submit(chamada)
    try:
        return futuro.result(timeout=timeout)
    except concurrent.futures.TimeoutError as erro:
        raise TimeoutError(f"Agência não respondeu dentro do prazo ({timeout}s).") from erro


def post(url: str, caminho: str, corpo: dict, timeout: float | None = None) -> httpx.Response:
    timeout = config.TWO_PC_TIMEOUT_HTTP if timeout is None else timeout
    return _com_prazo_rigoroso(
        lambda: httpx.post(f"{url}{caminho}", json=corpo, headers=_cabecalhos(), timeout=timeout), timeout
    )


def get(url: str, caminho: str, timeout: float | None = None) -> httpx.Response:
    timeout = config.TWO_PC_TIMEOUT_HTTP if timeout is None else timeout
    return _com_prazo_rigoroso(
        lambda: httpx.get(f"{url}{caminho}", headers=_cabecalhos(), timeout=timeout), timeout
    )
