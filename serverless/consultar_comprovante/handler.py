"""Sprint 4, Parte F - segunda funcao Lambda: consulta de comprovante.

Exposta por um API Gateway REST (ver localstack/init.sh) em
GET /comprovantes/{tx_id}. Le do DynamoDB (indice rapido por tx_id) e, se
nao encontrar nada, tenta o S3 (o comprovante completo) antes de responder
404 - a mesma dupla gravacao feita por gerar_comprovante.handler.
"""

import json
import os
from decimal import Decimal

import boto3
from botocore.exceptions import ClientError

BUCKET = os.environ.get("BUCKET", "iceibank-comprovantes")
TABELA = os.environ.get("TABELA", "comprovantes")
ENDPOINT = os.environ.get("AWS_ENDPOINT_URL")

s3 = boto3.client("s3", endpoint_url=ENDPOINT)
dynamo = boto3.resource("dynamodb", endpoint_url=ENDPOINT)


class _CodificadorDecimal(json.JSONEncoder):
    """O boto3 devolve numeros do DynamoDB como Decimal, que o json padrao
    nao sabe serializar - converte para int quando exato, senao float."""

    def default(self, o):
        if isinstance(o, Decimal):
            return int(o) if o % 1 == 0 else float(o)
        return super().default(o)


def _resposta(status: int, corpo: dict) -> dict:
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(corpo, ensure_ascii=False, cls=_CodificadorDecimal),
    }


def handler(event, context):
    tx_id = (event.get("pathParameters") or {}).get("tx_id")
    if not tx_id:
        return _resposta(400, {"erro": "Informe o tx_id na rota (/comprovantes/{tx_id})."})

    tabela = dynamo.Table(TABELA)
    item = tabela.get_item(Key={"tx_id": tx_id}).get("Item")
    if item is not None:
        return _resposta(200, item)

    # Indice ainda nao propagou (ou foi perdido) - tenta o S3 como fallback,
    # ja que o comprovante completo tambem fica la (ver gerar_comprovante).
    try:
        objeto = s3.get_object(Bucket=BUCKET, Key=f"comprovantes/{tx_id}.json")
        comprovante = json.loads(objeto["Body"].read().decode("utf-8"))
        return _resposta(200, comprovante)
    except ClientError as erro:
        if erro.response.get("Error", {}).get("Code") in ("NoSuchKey", "404"):
            return _resposta(404, {"erro": "Comprovante não encontrado para este tx_id."})
        raise
