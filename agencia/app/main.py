import os
import sys
import threading
from contextlib import asynccontextmanager
from urllib.parse import urlparse

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import config
from app.controllers import (
    auth_controller,
    bully_controller,
    contas_controller,
    interno_controller,
    protocolo_controller,
    transferencias_controller,
)
from app.models.conta import ContaStore
from app.services.armazenamento import EstadoDuravel
from app.services.bully_service import ServicoBully
from app.services.coordenador import Coordenador
from app.services.event_log import RegistroEventos
from app.services.eventos_nuvem import EventosNuvem
from app.services.handlers import processar_alerta
from app.services.mensageria import Consumidor, Publicador
from app.services.participante import Participante
from app.services.relogio_vetorial import RelogioVetorial


def criar_app() -> FastAPI:
    id_agencia = int(os.environ.get("AGENCIA_ID", "0"))
    agencia_cfg = next((a for a in config.AGENCIAS if a["id"] == id_agencia), None)
    if agencia_cfg is None:
        print(f"Agência {id_agencia} não configurada em config.py")
        sys.exit(1)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Publicador: uma conexao dedicada, reaproveitada por todas as
        # rotas que publicam (transferir, saldo baixo, confirmacoes).
        app.state.publicador = Publicador()

        # Consumidores: cada um roda numa thread daemon propria, com sua
        # propria conexao com o broker (ver services/mensageria.py).
        # Sprint 4: as filas de credito/confirmacao do Sprint 2 (usadas so
        # para transferencia entre agencias) saem de uso - essa travessia
        # agora e feita pelo 2PC (ver transferencias_controller.py e
        # RESPOSTAS.md, Parte C, Pergunta 4). A fila de alerta de saldo
        # baixo (funcionalidade adicional) continua.
        consumidores = [
            Consumidor(
                config.fila_alertas(id_agencia),
                lambda msg: processar_alerta(app, msg),
                nome=f"agencia-{id_agencia}-alertas",
            ),
        ]
        for consumidor in consumidores:
            consumidor.iniciar()
        app.state.consumidores = consumidores

        # Sprint 3 - eleicao de lider (Bully): dispara a eleicao inicial numa
        # thread separada (nao bloqueia o startup do uvicorn, ja que pode
        # levar ate BULLY_TIMEOUT_HTTP segundos por agencia de ID maior) e
        # inicia o loop de heartbeat que detecta a queda da lider.
        threading.Thread(target=app.state.bully.iniciar_eleicao, daemon=True).start()
        app.state.bully.iniciar_heartbeat_loop()

        # Sprint 4 - 2PC: loop de reentrega de decisoes (coordenador) e de
        # resolucao de transacoes em duvida (participante).
        app.state.coordenador.iniciar_reentrega()
        app.state.participante.iniciar_resolucao()

        yield

        app.state.participante.parar()
        app.state.coordenador.parar()
        app.state.bully.parar_heartbeat()
        for consumidor in consumidores:
            consumidor.parar()
        app.state.publicador.fechar()

    app = FastAPI(title=f"ICEIBank - Agência {id_agencia}", lifespan=lifespan)

    # Libera o frontend (rodando em outra origem, ex. localhost:5173 do Vite)
    # a chamar esta API. Sem credenciais/cookies (usa Bearer token no header),
    # entao allow_origins="*" nao traz risco de CSRF via cookie.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.state.id_agencia = id_agencia
    app.state.relogio = RelogioVetorial(id_agencia, config.NUMERO_AGENCIAS)
    app.state.registro = RegistroEventos(f"agencia-{id_agencia}", id_agencia)

    # Sprint 4 - estado duravel (contas, reservas e transacoes 2PC), gravado
    # em disco de forma atomica (ver services/armazenamento.py). ContaStore
    # agora e so uma vitrine por cima do mesmo dicionario: toda mutacao de
    # conta precisa ser seguida de app.state.estado.salvar().
    app.state.estado = EstadoDuravel(id_agencia)
    app.state.contas = ContaStore(app.state.estado.contas)
    app.state.bully = ServicoBully(app, id_agencia, config.AGENCIAS)
    app.state.eventos_nuvem = EventosNuvem(id_agencia, app.state.relogio, app.state.registro)
    app.state.participante = Participante(id_agencia, app.state.estado, app.state.relogio, app.state.registro)
    app.state.coordenador = Coordenador(
        id_agencia, app.state.estado, app.state.relogio, app.state.registro, app.state.eventos_nuvem
    )

    # Sprint 4, Parte C - recuperacao ANTES de aceitar qualquer requisicao:
    # decide o destino (aborto presumido) das transacoes que esta agencia
    # coordenava e que ficaram "PREPARANDO" quando ela caiu.
    app.state.coordenador.recuperar()

    # Estado em memoria introduzido no Sprint 2:
    # - lock: protege contas/relogio contra a corrida entre as requisicoes
    #   HTTP (rodando em threads do threadpool do uvicorn) e as threads dos
    #   consumidores de mensageria, que tambem mutam conta.
    # - notificacoes: alertas de saldo baixo ja consumidos, por conta
    #   (funcionalidade adicional).
    # - transferencias/creditos_aplicados: nao recebem mais nada em uso
    #   normal desde o Sprint 4 (a travessia entre agencias agora e feita
    #   pelo 2PC, nao mais pela fila de credito/confirmacao) - mantidos so
    #   para o endpoint de DLQ (`services/handlers.aplicar_credito`, usado
    #   por `/interno/dlq/reprocessar`) nao quebrar com um AttributeError.
    app.state.lock = threading.RLock()
    app.state.notificacoes = {}
    app.state.transferencias = {}
    app.state.creditos_aplicados = set()

    app.include_router(auth_controller.router)
    app.include_router(contas_controller.router)
    app.include_router(transferencias_controller.router)
    app.include_router(interno_controller.router)
    app.include_router(bully_controller.router)
    app.include_router(protocolo_controller.router)

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException):
        return JSONResponse(status_code=exc.status_code, content={"erro": exc.detail})

    return app


app = criar_app()


if __name__ == "__main__":
    agencia_cfg = next(a for a in config.AGENCIAS if a["id"] == app.state.id_agencia)
    porta = urlparse(agencia_cfg["url"]).port
    print(f"[Agência {app.state.id_agencia}] ouvindo na porta {porta}")
    uvicorn.run(app, host="0.0.0.0", port=porta)
