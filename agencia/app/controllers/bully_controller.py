import threading

from fastapi import APIRouter, Depends, Request

from app.security import verificar_segredo_interno
from app.services.historico_lideranca import construir_historico
from app.views.bully_view import (
    AgenciasAtivasResponse,
    CoordenadorRequest,
    EleicaoRequest,
    EleicaoResponse,
    ForcarEleicaoResponse,
    HistoricoLiderancaResponse,
    LiderResponse,
)

router = APIRouter(prefix="/bully", tags=["bully"])


@router.post("/eleicao", response_model=EleicaoResponse, dependencies=[Depends(verificar_segredo_interno)])
def receber_eleicao(body: EleicaoRequest, request: Request):
    # Sprint 4, Parte A: ate o Sprint 3 esta rota era proposital e SEM
    # autenticacao (trafego agencia-a-agencia). Agora que existem rotas que
    # movimentam dinheiro (/2pc/*), fechamos tambem as do Bully com o mesmo
    # segredo compartilhado - ver RESPOSTAS.md para os limites dessa
    # protecao (Pergunta 4 da Parte A).
    bully = request.app.state.bully
    resultado = bully.receber_eleicao(body.id_agencia, body.vetor)
    return EleicaoResponse(**resultado)


@router.post("/coordenador", dependencies=[Depends(verificar_segredo_interno)])
def receber_coordenador(body: CoordenadorRequest, request: Request):
    bully = request.app.state.bully
    bully.receber_coordenador(body.id_agencia, body.vetor)
    return {"ok": True}


@router.get("/lider", response_model=LiderResponse)
def consultar_lider(request: Request):
    bully = request.app.state.bully
    return LiderResponse(id_agencia=bully.id_agencia, lider_atual=bully.lider_atual())


@router.post("/eleicao/forcar", response_model=ForcarEleicaoResponse)
def forcar_eleicao(request: Request):
    """Funcionalidade adicional: eleicao sob demanda. Dispara a eleicao numa
    thread separada e responde na hora - a eleicao em si pode levar ate
    alguns segundos (depende de quantas agencias nao respondem a tempo)."""
    bully = request.app.state.bully
    threading.Thread(target=bully.iniciar_eleicao, daemon=True).start()
    return ForcarEleicaoResponse(mensagem="Nova eleição disparada.")


@router.get("/agencias-ativas", response_model=AgenciasAtivasResponse)
def agencias_ativas(request: Request):
    """Funcionalidade adicional: quais das 3 agências estão respondendo
    agora, não só quem é a líder."""
    bully = request.app.state.bully
    return AgenciasAtivasResponse(agencias=bully.agencias_ativas())


@router.get("/historico", response_model=HistoricoLiderancaResponse)
def historico_lideranca(request: Request):
    """Funcionalidade adicional: histórico de líderes na tela. Reaproveita a
    mesma lógica de domínio usada pelo script historico_lideranca.py."""
    return HistoricoLiderancaResponse(**construir_historico())
