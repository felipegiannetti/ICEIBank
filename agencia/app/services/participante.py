"""Sprint 4, Parte B - papel de PARTICIPANTE no Two-Phase Commit.

Cada agencia envolvida numa transferencia (a do debito e a do credito) e um
participante. Regras:

  - ao votar SIM num debito, reserva o valor e grava em disco ANTES de
    responder (a reserva e a promessa: "eu garanto que consigo aplicar isso
    quando voce mandar");
  - ao votar NAO, registra o aborto e nao reserva nada;
  - ao receber a decisao, aplica (COMMIT) ou descarta (ABORT) a operacao
    preparada - tudo idempotente, pois a rede pode repetir mensagens;
  - se votou SIM e a decisao nunca chega, fica em DUVIDA: nao decide
    sozinho, pergunta ao coordenador repetidamente at receber resposta.
"""

from __future__ import annotations

import threading
from typing import Any

from app import config
from app.services import cliente_interno
from app.services.falhas import falhar


def _chave(tx_id: str, tipo_operacao: str) -> str:
    # O tipo entra na chave porque, numa transferencia entre contas da MESMA
    # agencia, ela participa duas vezes da mesma transacao (debito e credito).
    return f"{tx_id}:{tipo_operacao}"


class Participante:
    def __init__(self, id_agencia: int, estado, relogio, registro):
        self.id_agencia = id_agencia
        self._estado = estado
        self._relogio = relogio
        self._registro = registro
        self._lock = threading.Lock()
        self._avisou_bloqueio: set[str] = set()
        self._resolvendo = False
        self._parar = threading.Event()
        self._thread: threading.Thread | None = None

    # --- FASE 1: votacao -------------------------------------------------

    def preparar(self, tx_id: str, operacao: dict, coordenador: int, vetor_envio: list[int] | None) -> dict:
        with self._lock:
            if vetor_envio:
                self._relogio.ao_receber(vetor_envio)

            chave = _chave(tx_id, operacao["tipo"])
            existente = self._estado.participacoes.get(chave)
            if existente is not None:
                # Idempotencia: o coordenador pode repetir a pergunta.
                voto = "NAO" if existente["estado"] == "ABORTADO" else "SIM"
                return {"voto": voto, "motivo": existente.get("motivo"), "vetor_envio": self._relogio.ao_enviar()}

            conta = self._estado.contas.get(operacao["id_conta"])
            motivo = None
            if conta is None:
                motivo = "Conta não encontrada nesta agência."
            elif operacao["tipo"] == "DEBITO" and conta.saldo_disponivel() < operacao["valor"]:
                motivo = "Saldo insuficiente."

            if motivo is not None:
                self._estado.participacoes[chave] = {
                    "txId": tx_id,
                    "coordenador": coordenador,
                    "operacao": operacao,
                    "estado": "ABORTADO",
                    "motivo": motivo,
                }
                self._estado.salvar()
                vetor = self._relogio.evento_local()
                self._registro.registrar("2PC_VOTO_NAO", vetor, {"txId": tx_id, "motivo": motivo})
                return {"voto": "NAO", "motivo": motivo, "vetor_envio": self._relogio.ao_enviar()}

            if operacao["tipo"] == "DEBITO":
                conta.reservado += operacao["valor"]  # dinheiro "travado" - nao pode ser gasto por outra operacao
            self._estado.participacoes[chave] = {
                "txId": tx_id,
                "coordenador": coordenador,
                "operacao": operacao,
                "estado": "PREPARADO",
                "motivo": None,
            }
            self._estado.salvar()  # promessa durável ANTES de responder SIM
            vetor = self._relogio.evento_local()
            self._registro.registrar("2PC_VOTO_SIM", vetor, {"txId": tx_id, "operacao": operacao})
            falhar("participante-apos-votar")  # caiu depois de se comprometer, antes de responder
            return {"voto": "SIM", "motivo": None, "vetor_envio": self._relogio.ao_enviar()}

    # --- FASE 2: decisao ---------------------------------------------------

    def decidir(self, tx_id: str, decisao: str, vetor_envio: list[int] | None) -> dict:
        with self._lock:
            if vetor_envio:
                self._relogio.ao_receber(vetor_envio)

            minhas = [p for p in self._estado.participacoes.values() if p["txId"] == tx_id]
            if not minhas:
                if decisao == "ABORT":
                    return {"ok": True, "vetor_envio": self._relogio.ao_enviar()}
                return {"erro": "Transação desconhecida por este participante."}

            falhar("participante-antes-de-aplicar")  # caiu com a decisao em maos, sem aplica-la
            for participacao in minhas:
                if participacao["estado"] != "PREPARADO":
                    continue  # idempotencia: decisao ja aplicada (ou nunca votou SIM)
                operacao = participacao["operacao"]
                conta = self._estado.contas.get(operacao["id_conta"])
                if decisao == "COMMIT":
                    if operacao["tipo"] == "DEBITO":
                        conta.saldo -= operacao["valor"]
                        conta.reservado -= operacao["valor"]
                    else:
                        conta.saldo += operacao["valor"]
                    participacao["estado"] = "COMMITADO"
                else:
                    if operacao["tipo"] == "DEBITO":
                        conta.reservado -= operacao["valor"]
                    participacao["estado"] = "ABORTADO"
                vetor = self._relogio.evento_local()
                self._registro.registrar(
                    f"2PC_{decisao}_APLICADO", vetor, {"txId": tx_id, "tipo": operacao["tipo"], "valor": operacao["valor"]}
                )
            self._estado.salvar()  # saldo, reserva e estado da transacao mudam juntos, de forma atomica
            return {"ok": True, "vetor_envio": self._relogio.ao_enviar()}

    # --- resolucao de duvida ----------------------------------------------

    def resolver_em_duvida(self) -> None:
        if self._resolvendo:
            return
        self._resolvendo = True
        try:
            with self._lock:
                pendentes = [p for p in self._estado.participacoes.values() if p["estado"] == "PREPARADO"]
            for participacao in pendentes:
                tx_id = participacao["txId"]
                agencia_coord = next(a for a in config.AGENCIAS if a["id"] == participacao["coordenador"])
                try:
                    resposta = cliente_interno.get(agencia_coord["url"], f"/2pc/status/{tx_id}")
                    dados = resposta.json()
                    decisao = dados.get("decisao")
                    if decisao in ("COMMIT", "ABORT"):
                        vetor = self._relogio.evento_local()
                        self._registro.registrar(
                            "2PC_RESOLVIDA_POR_CONSULTA", vetor, {"txId": tx_id, "decisao": decisao}
                        )
                        self.decidir(tx_id, decisao, None)
                        self._avisou_bloqueio.discard(tx_id)
                except Exception:
                    if tx_id not in self._avisou_bloqueio:
                        self._avisou_bloqueio.add(tx_id)
                        vetor = self._relogio.evento_local()
                        self._registro.registrar(
                            "2PC_BLOQUEADA_AGUARDANDO_COORDENADOR",
                            vetor,
                            {"txId": tx_id, "coordenador": participacao["coordenador"]},
                        )
        finally:
            self._resolvendo = False

    def iniciar_resolucao(self) -> None:
        self.resolver_em_duvida()

        def _loop() -> None:
            while not self._parar.wait(config.TWO_PC_INTERVALO_RESOLUCAO):
                try:
                    self.resolver_em_duvida()
                except Exception as erro:  # nunca deixa o loop morrer por um erro inesperado
                    print(f"[2pc-participante] erro na resolucao de duvida: {erro}")

        self._thread = threading.Thread(target=_loop, name=f"2pc-resolucao-{self.id_agencia}", daemon=True)
        self._thread.start()

    def parar(self) -> None:
        self._parar.set()
