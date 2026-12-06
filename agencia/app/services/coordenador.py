"""Sprint 4, Parte C - papel de COORDENADOR no Two-Phase Commit.

Quem conduz a transacao e decide. No ICEIBank, e sempre a agencia eleita
lider pelo Bully (ver app/controllers/transferencias_controller.py). Pontos
criticos:

  - a decisao so vale depois de gravada em disco - esse e o "ponto sem
    volta": se o coordenador cai logo depois de gravar, ele sabe, ao voltar,
    qual foi a decisao;
  - COMMIT so se TODOS os participantes votaram SIM; timeout conta como NAO;
  - a decisao precisa ser entregue a todos - se algum participante estiver
    fora do ar, o coordenador insiste periodicamente (reentrega);
  - aborto presumido: se o coordenador cai ANTES de decidir e volta, ele nao
    tem registro de decisao - decide ABORT (seguro, pois nenhum participante
    pode ter recebido COMMIT: a decisao nunca foi tomada).
"""

from __future__ import annotations

import threading
import uuid
from typing import Any

from app import config
from app.services import cliente_interno
from app.services.falhas import falhar


class Coordenador:
    def __init__(self, id_agencia: int, estado, relogio, registro, eventos_nuvem=None):
        self.id_agencia = id_agencia
        self._estado = estado
        self._relogio = relogio
        self._registro = registro
        self._eventos_nuvem = eventos_nuvem
        self._lock = threading.Lock()
        self._reentregando = False
        self._parar = threading.Event()
        self._thread: threading.Thread | None = None

    def _url_de(self, id_ag: int) -> str:
        return next(a for a in config.AGENCIAS if a["id"] == id_ag)["url"]

    def _pedir_voto(self, tx_id: str, participante: dict) -> None:
        try:
            vetor_envio = self._relogio.ao_enviar()
            self._registro.registrar(
                "2PC_PREPARAR_ENVIADO",
                vetor_envio,
                {"txId": tx_id, "para": participante["agencia"], "operacao": participante["operacao"]},
            )
            resposta = cliente_interno.post(
                self._url_de(participante["agencia"]),
                "/2pc/preparar",
                {
                    "tx_id": tx_id,
                    "operacao": participante["operacao"],
                    "coordenador": self.id_agencia,
                    "vetor_envio": vetor_envio,
                },
            )
            dados = resposta.json()
            self._relogio.ao_receber(dados["vetor_envio"])
            participante["voto"] = dados["voto"]
            participante["motivo"] = dados.get("motivo")
        except Exception:
            # sem resposta dentro do prazo conta como voto NAO
            participante["voto"] = "NAO"
            participante["motivo"] = "Agência não respondeu a tempo."
            vetor = self._relogio.evento_local()
            self._registro.registrar("2PC_VOTO_TIMEOUT", vetor, {"txId": tx_id, "agencia": participante["agencia"]})

    def _entregar_decisao(self, tx_id: str, coord: dict, participante: dict) -> None:
        if participante["confirmou"]:
            return
        try:
            vetor_envio = self._relogio.ao_enviar()
            self._registro.registrar(
                "2PC_DECISAO_ENVIADA",
                vetor_envio,
                {"txId": tx_id, "para": participante["agencia"], "decisao": coord["decisao"]},
            )
            resposta = cliente_interno.post(
                self._url_de(participante["agencia"]),
                "/2pc/decidir",
                {"tx_id": tx_id, "decisao": coord["decisao"], "vetor_envio": vetor_envio},
            )
            dados = resposta.json()
            if dados.get("vetor_envio"):
                self._relogio.ao_receber(dados["vetor_envio"])
            participante["confirmou"] = True
        except Exception:
            pass  # participante fora do ar - a reentrega periodica tenta de novo

    def _concluir_se_tudo_confirmado(self, coord: dict) -> None:
        if coord["estado"] == "DECIDIDA" and all(p["confirmou"] for p in coord["participantes"]):
            coord["estado"] = "CONCLUIDA"
            self._estado.salvar()
            vetor = self._relogio.evento_local()
            self._registro.registrar("2PC_CONCLUIDA", vetor, {"txId": coord["txId"], "decisao": coord["decisao"]})

    def _resumo(self, coord: dict) -> dict:
        return {
            "tx_id": coord["txId"],
            "resultado": coord["decisao"],
            "motivos": [p["motivo"] for p in coord["participantes"] if p["voto"] != "SIM" and p["motivo"]],
            "pendentes_de_confirmacao": [p["agencia"] for p in coord["participantes"] if not p["confirmou"]],
        }

    def coordenar(self, id_origem: int, id_destino: int, valor: float) -> dict:
        tx_id = str(uuid.uuid4())
        coord = {
            "txId": tx_id,
            "estado": "PREPARANDO",
            "decisao": None,
            "participantes": [
                {
                    "agencia": config.agencia_responsavel(id_origem),
                    "operacao": {"tipo": "DEBITO", "id_conta": id_origem, "valor": valor},
                    "voto": None,
                    "motivo": None,
                    "confirmou": False,
                },
                {
                    "agencia": config.agencia_responsavel(id_destino),
                    "operacao": {"tipo": "CREDITO", "id_conta": id_destino, "valor": valor},
                    "voto": None,
                    "motivo": None,
                    "confirmou": False,
                },
            ],
        }
        with self._lock:
            self._estado.coordenacoes[tx_id] = coord
            self._estado.salvar()
        vetor = self._relogio.evento_local()
        self._registro.registrar(
            "2PC_INICIO", vetor, {"txId": tx_id, "id_origem": id_origem, "id_destino": id_destino, "valor": valor}
        )

        # FASE 1: pergunta a todos os participantes se podem se comprometer.
        # Sequencial e suficiente aqui (sao so 2 participantes; o roteiro em
        # Node faz em paralelo - a correcao do protocolo nao depende disso).
        for participante in coord["participantes"]:
            self._pedir_voto(tx_id, participante)
        falhar("coordenador-antes-de-decidir")

        with self._lock:
            # DECISAO: commit so se TODOS votaram SIM. Gravar em disco e o
            # ponto sem volta da transacao.
            coord["decisao"] = "COMMIT" if all(p["voto"] == "SIM" for p in coord["participantes"]) else "ABORT"
            coord["estado"] = "DECIDIDA"
            self._estado.salvar()
        vetor = self._relogio.evento_local()
        self._registro.registrar(f"2PC_DECISAO_{coord['decisao']}", vetor, {"txId": tx_id})
        falhar("coordenador-apos-decidir")
        if self._eventos_nuvem is not None:
            # Fora do caminho critico de verdade: numa thread propria, para
            # que a latencia (ou timeout) de conectar na nuvem nunca atrase a
            # resposta ao cliente (ver RESPOSTAS.md, Parte F, Pergunta 3).
            threading.Thread(
                target=self._eventos_nuvem.publicar_decisao,
                args=(coord, id_origem, id_destino, valor),
                daemon=True,
            ).start()

        # FASE 2: comunica a decisao a todos.
        for participante in coord["participantes"]:
            self._entregar_decisao(tx_id, coord, participante)
        with self._lock:
            self._concluir_se_tudo_confirmado(coord)
        return self._resumo(coord)

    def reentregar_pendentes(self) -> None:
        if self._reentregando:
            return
        self._reentregando = True
        try:
            with self._lock:
                decididas = [c for c in self._estado.coordenacoes.values() if c["estado"] == "DECIDIDA"]
            for coord in decididas:
                for participante in coord["participantes"]:
                    if not participante["confirmou"]:
                        self._entregar_decisao(coord["txId"], coord, participante)
                with self._lock:
                    self._concluir_se_tudo_confirmado(coord)
        finally:
            self._reentregando = False

    def recuperar(self) -> None:
        """Chamado UMA vez, ao subir, ANTES de aceitar requisicoes. Transacoes
        que estavam na fase 1 (PREPARANDO) quando a agencia caiu nunca
        chegaram a uma decisao: por seguranca, sao abortadas (aborto
        presumido)."""
        mudou = False
        for coord in self._estado.coordenacoes.values():
            if coord["estado"] == "PREPARANDO":
                coord["decisao"] = "ABORT"
                coord["estado"] = "DECIDIDA"
                mudou = True
                vetor = self._relogio.evento_local()
                self._registro.registrar("2PC_ABORTO_PRESUMIDO", vetor, {"txId": coord["txId"]})
        if mudou:
            self._estado.salvar()

    def status_de(self, tx_id: str) -> dict:
        """Resposta a pergunta de um participante em duvida: qual foi a
        decisao desta transacao? Transacao desconhecida => aborto presumido
        (a mesma logica de recuperar(): se o coordenador nao a conhece, ela
        nunca pode ter sido commitada)."""
        coord = self._estado.coordenacoes.get(tx_id)
        if coord is None:
            return {"decisao": "ABORT", "observacao": "transação desconhecida (aborto presumido)"}
        if coord["decisao"]:
            return {"decisao": coord["decisao"]}
        return {"decisao": "EM_ANDAMENTO"}

    def iniciar_reentrega(self) -> None:
        def _loop() -> None:
            while not self._parar.wait(config.TWO_PC_INTERVALO_REENTREGA):
                try:
                    self.reentregar_pendentes()
                except Exception as erro:  # nunca deixa o loop morrer por um erro inesperado
                    print(f"[2pc-coordenador] erro na reentrega: {erro}")

        self._thread = threading.Thread(target=_loop, name=f"2pc-reentrega-{self.id_agencia}", daemon=True)
        self._thread.start()

    def parar(self) -> None:
        self._parar.set()
