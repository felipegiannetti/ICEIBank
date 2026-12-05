import os
from pathlib import Path

from dotenv import load_dotenv

# Carrega agencia/.env se existir (nao versionado - ver .env.example).
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

# TODO: substitua pelo seu OFFSET pessoal (dois ultimos digitos da
# matricula/RA), necessario apenas se for rodar em uma maquina
# compartilhada do laboratorio.
OFFSET = 0

AGENCIA_ID = int(os.environ.get("AGENCIA_ID", "0"))

NUMERO_AGENCIAS = 3
PORTA_BASE = int(os.environ.get("PORTA_BASE", str(4000 + OFFSET)))

# Sprint 4 - em containers, as agencias se enxergam pelo nome do servico
# Docker Compose (ex.: agencia-1), nao por localhost. AGENCIAS_HOSTS traz um
# hostname por agencia (id 0, 1, 2, nessa ordem); fora de containers, tudo e
# localhost (valor default). AGENCIA_URL_<id> permite sobrescrever a URL
# inteira de uma agencia (util na nuvem, onde cada uma tem uma URL publica
# propria) e tem prioridade sobre AGENCIAS_HOSTS.
_HOSTS = os.environ.get("AGENCIAS_HOSTS", "localhost,localhost,localhost").split(",")


def _url_agencia(id_agencia: int) -> str:
    sobrescrita = os.environ.get(f"AGENCIA_URL_{id_agencia}")
    if sobrescrita:
        return sobrescrita
    return f"http://{_HOSTS[id_agencia]}:{PORTA_BASE + id_agencia}"


AGENCIAS = [{"id": i, "url": _url_agencia(i)} for i in range(NUMERO_AGENCIAS)]

# Sprint 4 - onde ficam os arquivos que precisam sobreviver a um reinicio
# (estado durável das contas e das transacoes 2PC, e os logs de eventos). Em
# containers, aponte para um volume (ex.: /dados).
DATA_DIR = Path(os.environ.get("DATA_DIR", str(Path(__file__).resolve().parent.parent / "data")))

# Segredos - lidos do ambiente, com defaults apenas para desenvolvimento local.
JWT_SECRET_KEY = os.environ.get("ICEI_JWT_SECRET", "dev-secret-troque-em-producao-tamanho-minimo-32-bytes")
JWT_EXPIRE_MINUTES = int(os.environ.get("ICEI_JWT_EXPIRE_MINUTES", "30"))
# Segredo compartilhado entre as agencias para as rotas internas (Bully e
# 2PC) - o roteiro do Sprint 4 chama isso de "token interno"; reaproveitamos
# o mesmo segredo que ja protegia /interno/* desde o Sprint 2.
INTERNAL_SHARED_SECRET = os.environ.get("ICEI_INTERNAL_SECRET", "dev-internal-secret-troque-em-producao")
TOKEN_INTERNO = INTERNAL_SHARED_SECRET

DEFAULT_LIMITE_DIARIO = 1000.0

# Sprint 2 - mensageria (RabbitMQ). Sem valor padrao: preferimos falhar
# rapido e com uma mensagem clara a conectar "por acidente" em algum broker
# que nao e o do aluno.
RABBITMQ_URL = os.environ.get("RABBITMQ_URL")

# Topologia (ver README para o desenho completo): uma exchange "topic"
# principal para credito entre agencias, confirmacoes e alertas; uma
# exchange "direct" auxiliar para onde vao as mensagens mortas (dead-letter).
EXCHANGE_EVENTOS = "iceibank.eventos"
EXCHANGE_DLX = "iceibank.dlx"

# Funcionalidade adicional - notificacao de saldo baixo: abaixo deste valor,
# a agencia publica um alerta (so no cruzamento, nao a cada operacao).
SALDO_BAIXO_LIMITE = float(os.environ.get("ICEI_SALDO_BAIXO_LIMITE", "50"))

# Sprint 3 - eleicao de lider (Bully). Timeout por chamada HTTP entre
# agencias (eleicao/coordenador/heartbeat) e intervalo do loop de heartbeat.
# Configuraveis por variavel de ambiente (funcionalidade adicional).
BULLY_TIMEOUT_HTTP = float(os.environ.get("ICEI_BULLY_TIMEOUT_HTTP", "1.0"))
BULLY_HEARTBEAT_INTERVALO = float(os.environ.get("ICEI_BULLY_HEARTBEAT_INTERVALO", "3"))


def agencia_responsavel(id_conta: int) -> int:
    return id_conta % NUMERO_AGENCIAS


def fila_creditos(id_agencia: int) -> str:
    return f"fila-agencia-{id_agencia}"


def fila_confirmacoes(id_agencia: int) -> str:
    return f"fila-confirmacoes-agencia-{id_agencia}"


def fila_alertas(id_agencia: int) -> str:
    return f"fila-alertas-agencia-{id_agencia}"


def fila_dlq(id_agencia: int) -> str:
    return f"dlq-agencia-{id_agencia}"


def routing_key_credito(id_agencia: int) -> str:
    return f"agencia.{id_agencia}.creditar"


def routing_key_confirmacao(id_agencia: int) -> str:
    return f"agencia.{id_agencia}.confirmacao"


def routing_key_alerta(id_agencia: int) -> str:
    return f"alerta.saldo_baixo.{id_agencia}"


def routing_key_morta(id_agencia: int) -> str:
    return f"agencia.{id_agencia}.morta"


# Sprint 4 - Two-Phase Commit. Timeout por chamada HTTP entre agencias
# (preparar/decidir/status) e intervalos dos loops de reentrega (coordenador)
# e de resolucao de transacoes em duvida (participante).
TWO_PC_TIMEOUT_HTTP = float(os.environ.get("ICEI_2PC_TIMEOUT_HTTP", "2.0"))
TWO_PC_INTERVALO_REENTREGA = float(os.environ.get("ICEI_2PC_INTERVALO_REENTREGA", "3"))
TWO_PC_INTERVALO_RESOLUCAO = float(os.environ.get("ICEI_2PC_INTERVALO_RESOLUCAO", "3"))

# Sprint 4 - injecao de falhas para os testes de recuperacao da Parte D (ver
# services/falhas.py). Nome do ponto exato do protocolo onde esta agencia
# deve cair uma unica vez; vazio (default) significa "nunca cair".
FALHA_2PC = os.environ.get("FALHA_2PC", "")

# Sprint 4 - nuvem local (LocalStack). Com SNS_TOPIC_ARN vazio, a agencia
# simplesmente nao publica eventos de transferencia concluida (ver
# services/eventos_nuvem.py) - a nuvem fica fora do caminho critico.
SNS_TOPIC_ARN = os.environ.get("SNS_TOPIC_ARN", "")
AWS_ENDPOINT_URL = os.environ.get("AWS_ENDPOINT_URL") or None
AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")
