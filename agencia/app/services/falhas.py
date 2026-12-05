"""Sprint 4, Parte D - injecao de falhas para os testes de recuperacao do 2PC.

Derruba o PROCESSO (os._exit) num ponto exato do protocolo, UMA unica vez: um
arquivo marcador no volume de dados impede que a agencia caia de novo toda
vez que for reiniciada (o que causaria um loop de quedas em vez de uma queda
seguida de recuperacao).

Uso (PowerShell, fora de container): $env:FALHA_2PC = "participante-apos-votar"
Em Docker Compose: variavel FALHA_2PC_0 / FALHA_2PC_1 / FALHA_2PC_2 no .env,
mapeada para FALHA_2PC dentro de cada container (ver docker-compose.yml).

Para repetir um cenario, apague o marcador em disco:
    rm agencia/data/falha-<id>-<ponto>.consumida
(ou, em Docker: docker compose exec agencia-0 rm -f /dados/falha-*.consumida)
"""

import os
from pathlib import Path

from app import config

PONTOS_VALIDOS = {
    "participante-apos-votar",
    "participante-antes-de-aplicar",
    "coordenador-antes-de-decidir",
    "coordenador-apos-decidir",
}


def falhar(ponto: str) -> None:
    if config.FALHA_2PC != ponto:
        return
    if ponto not in PONTOS_VALIDOS:
        print(f"[FALHA_2PC] ponto desconhecido ignorado: {ponto}")
        return

    marcador = Path(config.DATA_DIR) / f"falha-{config.AGENCIA_ID}-{ponto}.consumida"
    if marcador.exists():
        return  # ja consumida - nao cai de novo (evita loop de quedas no restart automatico)

    marcador.parent.mkdir(parents=True, exist_ok=True)
    marcador.write_text(ponto, encoding="utf-8")
    print(f"[FALHA INJETADA] {ponto}: derrubando a agência {config.AGENCIA_ID} agora", flush=True)
    os._exit(1)  # derruba o processo de fato - sys.exit seria capturado por quem chamou
