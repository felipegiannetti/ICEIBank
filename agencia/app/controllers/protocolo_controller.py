"""Sprint 4 - rotas internas do 2PC (chamadas apenas por outras agencias,
protegidas pelo mesmo segredo compartilhado de /interno/*)."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.security import verificar_segredo_interno
from app.views.protocolo_view import (
    CoordenarRequest,
    DecidirRequest,
    PrepararRequest,
    StatusTransacaoResponse,
    TransacoesResponse,
)

router = APIRouter(prefix="/2pc", tags=["2pc"], dependencies=[Depends(verificar_segredo_interno)])


@router.post("/preparar")
def preparar(body: PrepararRequest, request: Request):
    participante = request.app.state.participante
    resultado = participante.preparar(
        body.tx_id, body.operacao.model_dump(), body.coordenador, body.vetor_envio
    )
    return resultado


@router.post("/decidir")
def decidir(body: DecidirRequest, request: Request):
    participante = request.app.state.participante
    resultado = participante.decidir(body.tx_id, body.decisao, body.vetor_envio)
    if "erro" in resultado:
        return JSONResponse(status_code=409, content=resultado)
    return resultado


@router.post("/coordenar")
def coordenar_a_requisicao(body: CoordenarRequest, request: Request):
    """Outra agencia pede para ESTA (que ela acredita ser a lider) coordenar
    a transferencia. Se esta agencia nao for mais a lider (eleicao em
    andamento), recusa - quem chamou tenta de novo e descobre a lider atual."""
    state = request.app.state
    if state.bully.lider_atual() != state.id_agencia:
        return JSONResponse(status_code=409, content={"erro": "Esta agência não é a líder."})
    coordenador = state.coordenador
    resultado = coordenador.coordenar(body.id_origem, body.id_destino, body.valor)
    status_code = 200 if resultado["resultado"] == "COMMIT" else 422
    return JSONResponse(status_code=status_code, content=resultado)


@router.get("/status/{tx_id}", response_model=StatusTransacaoResponse)
def status(tx_id: str, request: Request):
    coordenador = request.app.state.coordenador
    return coordenador.status_de(tx_id)


@router.get("/transacoes", response_model=TransacoesResponse)
def transacoes(request: Request):
    state = request.app.state
    return TransacoesResponse(
        coordenacoes=list(state.estado.coordenacoes.values()),
        participacoes=list(state.estado.participacoes.values()),
        vetor=state.relogio.obter_vetor_atual(),
    )
