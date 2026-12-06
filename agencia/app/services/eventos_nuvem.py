"""Sprint 4, Parte F - nuvem local (LocalStack).

Publica, num topico SNS, o resultado de cada transferencia decidida pelo
2PC. E uma notificacao "melhor esforco", FORA do caminho critico da
transferencia: se a nuvem estiver fora do ar, a transferencia nao e afetada
- so o comprovante (gerado pela Lambda do outro lado, ver
serverless/gerar_comprovante) deixa de ser emitido.

So fica ativo se SNS_TOPIC_ARN estiver definido. O endpoint (LocalStack) vem
de AWS_ENDPOINT_URL.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from app import config

try:
    import boto3
    from botocore.config import Config as BotoConfig
except ImportError:  # boto3 e opcional - so e necessario quando a Parte F esta ativa
    boto3 = None


class EventosNuvem:
    def __init__(self, id_agencia: int, relogio, registro):
        self.id_agencia = id_agencia
        self._relogio = relogio
        self._registro = registro
        self._cliente = None
        if config.SNS_TOPIC_ARN and boto3 is not None:
            self._cliente = boto3.client(
                "sns",
                region_name=config.AWS_REGION,
                endpoint_url=config.AWS_ENDPOINT_URL,
                # Falha rapido se a nuvem estiver fora do ar - mesmo rodando
                # numa thread propria (coordenador.py), nao ha motivo para
                # segurar a thread por mais que alguns segundos.
                config=BotoConfig(connect_timeout=2, read_timeout=3, retries={"max_attempts": 0}),
            )

    def publicar_decisao(self, coord: dict, id_origem: int, id_destino: int, valor: float) -> None:
        if self._cliente is None:
            return
        evento = {
            "tx_id": coord["txId"],
            "resultado": coord["decisao"],  # COMMIT ou ABORT
            "id_origem": id_origem,
            "id_destino": id_destino,
            "valor": valor,
            "coordenador": self.id_agencia,
            "decidida_em": datetime.now(timezone.utc).isoformat(),
        }
        try:
            self._cliente.publish(
                TopicArn=config.SNS_TOPIC_ARN,
                Message=json.dumps(evento, ensure_ascii=False),
            )
            vetor = self._relogio.evento_local()
            self._registro.registrar("NUVEM_EVENTO_PUBLICADO", vetor, {"txId": coord["txId"]})
        except Exception as erro:
            # best-effort: a publicacao nunca pode propagar um erro para o
            # coordenador, que ja decidiu e ja respondeu ao cliente.
            vetor = self._relogio.evento_local()
            self._registro.registrar(
                "NUVEM_PUBLICACAO_FALHOU", vetor, {"txId": coord["txId"], "erro": type(erro).__name__}
            )
