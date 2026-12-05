from pydantic import BaseModel, Field


class TransferenciaRequest(BaseModel):
    id_origem: int
    id_destino: int
    valor: float = Field(gt=0)


class TransferenciaResponse(BaseModel):
    """Sprint 4: a transferencia agora e sempre sincrona - o 2PC decide
    COMMIT ou ABORT dentro da propria requisicao (ver protocolo_controller
    e transferencias_controller). Nao ha mais estado 'PENDENTE' para
    acompanhar via polling (Sprint 2)."""

    mensagem: str
    tx_id: str
    status: str  # "CONCLUIDA" ou "ABORTADA"
    motivos: list[str] = []
