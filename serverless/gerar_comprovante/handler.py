"""Sprint 4, Parte F - Lambda acionada pela fila SQS 'comprovantes'.

Cada mensagem e o resultado de uma transferencia (publicado pela agencia
coordenadora via SNS - ver app/services/eventos_nuvem.py, com
RawMessageDelivery=true, entao o corpo da mensagem JA E o evento, sem
envelope do SNS). Para cada uma:
  1. grava o comprovante (JSON) num bucket S3;
  2. registra um indice no DynamoDB, com chave tx_id.

SQS entrega "pelo menos uma vez", entao a funcao precisa ser IDEMPOTENTE -
ver a condicao attribute_not_exists(tx_id) abaixo.
"""

import json
import os
from datetime import datetime, timezone

import boto3

BUCKET = os.environ.get("BUCKET", "iceibank-comprovantes")
TABELA = os.environ.get("TABELA", "comprovantes")
ENDPOINT = os.environ.get("AWS_ENDPOINT_URL")  # definido no LocalStack; ausente na AWS real

s3 = boto3.client("s3", endpoint_url=ENDPOINT)
dynamo = boto3.resource("dynamodb", endpoint_url=ENDPOINT)


def _ler_evento(corpo: str) -> dict:
    externo = json.loads(corpo)
    # Sem "raw message delivery" o SNS embrulharia o evento num envelope com
    # o campo Message - aqui o init.sh liga RawMessageDelivery, entao o
    # corpo ja e o evento. Mantemos o fallback por seguranca.
    if isinstance(externo, dict) and "Message" in externo and "tx_id" not in externo:
        return json.loads(externo["Message"])
    return externo


def handler(event, context):
    falhas = []
    tabela = dynamo.Table(TABELA)

    for registro in event.get("Records", []):
        message_id = registro.get("messageId")
        try:
            evento = _ler_evento(registro["body"])
            emitido_em = datetime.now(timezone.utc).isoformat()
            comprovante = {
                **evento,
                "emitido_em": emitido_em,
                "mensagem": "Transferência concluída." if evento["resultado"] == "COMMIT" else "Transferência não realizada.",
            }

            s3.put_object(
                Bucket=BUCKET,
                Key=f"comprovantes/{evento['tx_id']}.json",
                Body=json.dumps(comprovante, ensure_ascii=False).encode("utf-8"),
                ContentType="application/json",
            )

            try:
                tabela.put_item(
                    Item={
                        "tx_id": evento["tx_id"],
                        "resultado": evento["resultado"],
                        "valor": str(evento["valor"]),
                        "id_origem": evento["id_origem"],
                        "id_destino": evento["id_destino"],
                        "emitido_em": emitido_em,
                    },
                    ConditionExpression="attribute_not_exists(tx_id)",  # reentrega da mesma mensagem: ignora
                )
            except dynamo.meta.client.exceptions.ConditionalCheckFailedException:
                pass
        except Exception as erro:  # noqa: BLE001 - precisa isolar so esta mensagem do lote
            print(f"falha ao processar {message_id}: {erro}")
            falhas.append({"itemIdentifier": message_id})

    return {"batchItemFailures": falhas}
