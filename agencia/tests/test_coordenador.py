import unittest
from unittest.mock import MagicMock, patch

from app.services.coordenador import Coordenador
from app.services.relogio_vetorial import RelogioVetorial


class EstadoFalso:
    def __init__(self):
        self.contas = {}
        self.coordenacoes = {}
        self.participacoes = {}

    def salvar(self):
        pass


class RegistroFalso:
    def __init__(self):
        self.eventos = []

    def registrar(self, tipo, vetor, detalhes):
        self.eventos.append({"tipo": tipo, "detalhes": detalhes})

    def tipos(self):
        return [e["tipo"] for e in self.eventos]


def resposta(corpo):
    r = MagicMock()
    r.json.return_value = corpo
    return r


class TestCoordenador(unittest.TestCase):
    def setUp(self):
        self.estado = EstadoFalso()
        self.relogio = RelogioVetorial(id_agencia=2, numero_agencias=3)
        self.registro = RegistroFalso()
        self.coordenador = Coordenador(2, self.estado, self.relogio, self.registro)

    def test_commit_quando_todos_votam_sim(self):
        respostas_preparar = [
            resposta({"voto": "SIM", "motivo": None, "vetor_envio": [1, 0, 0]}),
            resposta({"voto": "SIM", "motivo": None, "vetor_envio": [0, 1, 0]}),
        ]
        respostas_decidir = [resposta({"ok": True, "vetor_envio": [2, 0, 0]}), resposta({"ok": True, "vetor_envio": [0, 2, 0]})]

        with patch("app.services.coordenador.cliente_interno.post", side_effect=respostas_preparar + respostas_decidir):
            resultado = self.coordenador.coordenar(id_origem=0, id_destino=1, valor=100)

        self.assertEqual(resultado["resultado"], "COMMIT")
        self.assertIn("2PC_DECISAO_COMMIT", self.registro.tipos())
        self.assertIn("2PC_CONCLUIDA", self.registro.tipos())

    def test_abort_quando_um_participante_vota_nao(self):
        respostas_preparar = [
            resposta({"voto": "NAO", "motivo": "Saldo insuficiente.", "vetor_envio": [1, 0, 0]}),
            resposta({"voto": "SIM", "motivo": None, "vetor_envio": [0, 1, 0]}),
        ]
        respostas_decidir = [resposta({"ok": True, "vetor_envio": [2, 0, 0]}), resposta({"ok": True, "vetor_envio": [0, 2, 0]})]

        with patch("app.services.coordenador.cliente_interno.post", side_effect=respostas_preparar + respostas_decidir):
            resultado = self.coordenador.coordenar(id_origem=0, id_destino=1, valor=100)

        self.assertEqual(resultado["resultado"], "ABORT")
        self.assertEqual(resultado["motivos"], ["Saldo insuficiente."])

    def test_timeout_de_um_participante_conta_como_voto_nao(self):
        respostas_decidir = [resposta({"ok": True, "vetor_envio": [2, 0, 0]}), resposta({"ok": True, "vetor_envio": [0, 2, 0]})]

        def lado_a_lado(*args, **kwargs):
            # Primeira chamada (preparar na agencia 0) simula timeout; a
            # segunda (agencia 1) responde normalmente.
            if "/2pc/preparar" in args[1] and lado_a_lado.chamadas == 0:
                lado_a_lado.chamadas += 1
                raise TimeoutError("sem resposta")
            if "/2pc/preparar" in args[1]:
                return resposta({"voto": "SIM", "motivo": None, "vetor_envio": [0, 1, 0]})
            return respostas_decidir.pop(0)

        lado_a_lado.chamadas = 0
        with patch("app.services.coordenador.cliente_interno.post", side_effect=lado_a_lado):
            resultado = self.coordenador.coordenar(id_origem=0, id_destino=1, valor=100)

        self.assertEqual(resultado["resultado"], "ABORT")
        self.assertIn("2PC_VOTO_TIMEOUT", self.registro.tipos())

    def test_recuperar_presume_abort_para_transacoes_que_ficaram_preparando(self):
        self.estado.coordenacoes["tx-presa"] = {
            "txId": "tx-presa",
            "estado": "PREPARANDO",
            "decisao": None,
            "participantes": [],
        }

        self.coordenador.recuperar()

        self.assertEqual(self.estado.coordenacoes["tx-presa"]["estado"], "DECIDIDA")
        self.assertEqual(self.estado.coordenacoes["tx-presa"]["decisao"], "ABORT")
        self.assertIn("2PC_ABORTO_PRESUMIDO", self.registro.tipos())

    def test_recuperar_nao_toca_em_transacoes_ja_decididas(self):
        self.estado.coordenacoes["tx-ok"] = {
            "txId": "tx-ok",
            "estado": "CONCLUIDA",
            "decisao": "COMMIT",
            "participantes": [],
        }

        self.coordenador.recuperar()

        self.assertEqual(self.estado.coordenacoes["tx-ok"]["estado"], "CONCLUIDA")
        self.assertNotIn("2PC_ABORTO_PRESUMIDO", self.registro.tipos())

    def test_status_de_transacao_desconhecida_e_aborto_presumido(self):
        resultado = self.coordenador.status_de("tx-nunca-existiu")
        self.assertEqual(resultado["decisao"], "ABORT")

    def test_status_de_transacao_decidida(self):
        self.estado.coordenacoes["tx-1"] = {"txId": "tx-1", "estado": "DECIDIDA", "decisao": "COMMIT", "participantes": []}
        resultado = self.coordenador.status_de("tx-1")
        self.assertEqual(resultado["decisao"], "COMMIT")


if __name__ == "__main__":
    unittest.main()
