from pydantic import BaseModel


class OperacaoRequest(BaseModel):
    tipo: str  # "DEBITO" ou "CREDITO"
    id_conta: int
    valor: float


class PrepararRequest(BaseModel):
    tx_id: str
    operacao: OperacaoRequest
    coordenador: int
    vetor_envio: list[int] | None = None


class PrepararResponse(BaseModel):
    voto: str  # "SIM" ou "NAO"
    motivo: str | None = None
    vetor_envio: list[int]


class DecidirRequest(BaseModel):
    tx_id: str
    decisao: str  # "COMMIT" ou "ABORT"
    vetor_envio: list[int] | None = None


class DecidirResponse(BaseModel):
    ok: bool
    vetor_envio: list[int] | None = None


class StatusTransacaoResponse(BaseModel):
    decisao: str
    observacao: str | None = None


class CoordenarRequest(BaseModel):
    id_origem: int
    id_destino: int
    valor: float


class CoordenarResponse(BaseModel):
    tx_id: str
    resultado: str  # COMMIT ou ABORT
    motivos: list[str] = []
    pendentes_de_confirmacao: list[int] = []


class TransacoesResponse(BaseModel):
    coordenacoes: list[dict]
    participacoes: list[dict]
    vetor: list[int]
