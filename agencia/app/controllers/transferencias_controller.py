"""Sprint 4 - transferencia entre contas via Two-Phase Commit.

Ate o Sprint 3, uma transferencia entre agencias debitava a origem e so
depois publicava o credito no RabbitMQ (Sprint 2): se a agencia de origem
caisse, ou a mensagem se perdesse, entre essas duas etapas, o dinheiro saia
de uma conta e nunca chegava na outra (ver ROTEIRO_SPRINT_1.md). Agora toda
transferencia - mesmo entre contas da MESMA agencia - passa pelo 2PC,
coordenado pela agencia que o Bully elegeu lider: qualquer agencia pode
RECEBER o pedido do cliente, mas so a lider COORDENA.
"""

from fastapi import APIRouter, Depends, HTTPException, Request

from app import config
from app.security import get_id_conta_autenticada
from app.services import cliente_interno
from app.views.transferencia_view import TransferenciaRequest, TransferenciaResponse

router = APIRouter(tags=["transferencias"])


@router.post("/transferencias", response_model=TransferenciaResponse)
def transferir(
    body: TransferenciaRequest, request: Request, id_autenticado: int = Depends(get_id_conta_autenticada)
):
    if body.id_origem != id_autenticado:
        raise HTTPException(status_code=403, detail="Você só pode transferir a partir da sua própria conta.")
    if body.id_origem == body.id_destino:
        raise HTTPException(status_code=400, detail="Origem e destino devem ser diferentes.")

    state = request.app.state
    lider = state.bully.lider_atual()
    if lider is None:
        raise HTTPException(status_code=503, detail="Sem líder eleito no momento. Tente novamente.")

    if lider == state.id_agencia:
        resultado = state.coordenador.coordenar(body.id_origem, body.id_destino, body.valor)
    else:
        url_lider = next(a for a in config.AGENCIAS if a["id"] == lider)["url"]
        try:
            resposta = cliente_interno.post(
                url_lider,
                "/2pc/coordenar",
                {"id_origem": body.id_origem, "id_destino": body.id_destino, "valor": body.valor},
                timeout=15.0,
            )
            resultado = resposta.json()
        except Exception:
            raise HTTPException(
                status_code=503,
                detail="Coordenador indisponível. Nada foi aplicado localmente; tente novamente.",
            )

    if resultado["resultado"] == "COMMIT":
        return TransferenciaResponse(mensagem="Transferência concluída.", tx_id=resultado["tx_id"], status="CONCLUIDA")

    # Sprint 4 - detail como string simples (nao um dict), para ficar
    # consistente com todo o resto da API (o exception_handler global em
    # main.py devolve {"erro": detail} - um dict aqui vazaria como objeto
    # para o frontend em vez de uma mensagem legivel).
    motivos = resultado.get("motivos", [])
    mensagem = "Transferência abortada." + (f" {' '.join(motivos)}" if motivos else "")
    raise HTTPException(status_code=422, detail=mensagem)
