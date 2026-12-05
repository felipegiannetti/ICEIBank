"""Sprint 4, Parte E - observabilidade das transacoes 2PC.

Consulta as 3 agencias e mostra, para cada uma, as transacoes que ela
conhece (como coordenadora e/ou como participante) e em que estado estao.

Uso (PowerShell):
    $env:ICEI_INTERNAL_SECRET = "seu-segredo"
    python transacoes.py

Fora de containers, as agencias estao em localhost (ver app/config.py); em
Docker Compose, defina AGENCIAS_HOSTS como o compose ja faz para a propria
agencia, ou rode este script de dentro de um container (ex.: docker compose
exec agencia-0 python transacoes.py).
"""

import httpx

from app import config


def main() -> None:
    for agencia in config.AGENCIAS:
        print(f"\n=== Agência {agencia['id']} ({agencia['url']}) ===")
        try:
            resposta = httpx.get(
                f"{agencia['url']}/2pc/transacoes",
                headers={"X-Internal-Secret": config.TOKEN_INTERNO},
                timeout=2.0,
            )
        except httpx.HTTPError:
            print("  fora do ar")
            continue

        if resposta.status_code != 200:
            print(f"  resposta {resposta.status_code} (token interno correto?)")
            continue

        dados = resposta.json()
        coordenacoes = dados.get("coordenacoes", [])
        participacoes = dados.get("participacoes", [])

        for c in coordenacoes:
            print(f"  [coordenador]  {c['txId'][:8]}  estado={c['estado']}  decisao={c['decisao']}")
        for p in participacoes:
            op = p["operacao"]
            print(
                f"  [participante] {p['txId'][:8]}  {op['tipo']} conta {op['id_conta']} "
                f"valor {op['valor']}  estado={p['estado']}"
            )
        if not coordenacoes and not participacoes:
            print("  (nenhuma transação)")


if __name__ == "__main__":
    main()
