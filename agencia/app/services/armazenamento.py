"""Sprint 4 - estado duravel de uma agencia.

Tudo que precisa sobreviver a uma queda (contas, reservas e o estado das
transacoes distribuidas) vive em UM unico arquivo por agencia, gravado de
forma atomica: escreve num arquivo temporario, forca a gravacao em disco
(fsync) e so entao troca o nome para o arquivo definitivo (os.replace e
atomico no mesmo sistema de arquivos). Assim, uma mudanca de saldo e a
mudanca do estado de uma transacao 2PC sao gravadas juntas, ou nenhuma das
duas e - nunca um arquivo pela metade.

Por que um participante de 2PC precisa disto: ao votar SIM, ele promete
"eu garanto que consigo aplicar essa operacao quando voce mandar". Se a
agencia cai e esquece a promessa, o protocolo quebra (ver services/
participante.py). A mesma logica vale para o coordenador e a decisao final
(ver services/coordenador.py).
"""

from __future__ import annotations

import dataclasses
import json
import os
from datetime import date
from pathlib import Path
from typing import Any

from app import config
from app.models.conta import Conta


def _serializar_conta(conta: Conta) -> dict:
    dados = dataclasses.asdict(conta)
    dados["data_uso_diario"] = conta.data_uso_diario.isoformat()
    return dados


def _desserializar_conta(dados: dict) -> Conta:
    dados = dict(dados)
    dados["data_uso_diario"] = date.fromisoformat(dados["data_uso_diario"])
    return Conta(**dados)


class EstadoDuravel:
    """Estado persistido de UMA agencia: suas contas e as transacoes 2PC em
    que ela participa (como coordenadora e/ou como participante)."""

    def __init__(self, id_agencia: int, pasta_dados: Path | None = None):
        self.id_agencia = id_agencia
        self._pasta = pasta_dados if pasta_dados is not None else config.DATA_DIR
        self._pasta.mkdir(parents=True, exist_ok=True)
        self.caminho = self._pasta / f"estado-agencia-{id_agencia}.json"

        self.contas: dict[int, Conta] = {}
        # coordenacoes: txId -> dict com {estado, decisao, participantes: [...]}
        # (quando ESTA agencia e a coordenadora da transacao - ver coordenador.py)
        self.coordenacoes: dict[str, dict[str, Any]] = {}
        # participacoes: "txId:tipo" -> dict com {txId, coordenador, operacao, estado, motivo}
        # (quando ESTA agencia participa - como origem ou destino - ver participante.py)
        self.participacoes: dict[str, dict[str, Any]] = {}

        self.carregar()

    def carregar(self) -> None:
        if not self.caminho.exists():
            return
        dados = json.loads(self.caminho.read_text(encoding="utf-8"))
        self.contas = {int(k): _desserializar_conta(v) for k, v in dados.get("contas", {}).items()}
        self.coordenacoes = dict(dados.get("coordenacoes", {}))
        self.participacoes = dict(dados.get("participacoes", {}))

    def salvar(self) -> None:
        dados = {
            "contas": {str(k): _serializar_conta(v) for k, v in self.contas.items()},
            "coordenacoes": self.coordenacoes,
            "participacoes": self.participacoes,
        }
        corpo = json.dumps(dados, ensure_ascii=False)
        temporario = self.caminho.with_suffix(self.caminho.suffix + ".tmp")
        fd = os.open(temporario, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
        try:
            os.write(fd, corpo.encode("utf-8"))
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(temporario, self.caminho)  # atomico no mesmo filesystem
