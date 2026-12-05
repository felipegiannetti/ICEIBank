import unittest
from unittest.mock import MagicMock, patch

from app.models.conta import Conta
from app.security import hash_senha
from app.services.participante import Participante
from app.services.relogio_vetorial import RelogioVetorial


class EstadoFalso:
    """Substitui EstadoDuravel nos testes - sem tocar o disco."""

    def __init__(self):
        self.contas = {}
        self.coordenacoes = {}
        self.participacoes = {}
        self.chamadas_salvar = 0

    def salvar(self):
        self.chamadas_salvar += 1


class RegistroFalso:
    def __init__(self):
        self.eventos = []

    def registrar(self, tipo, vetor, detalhes):
        self.eventos.append({"tipo": tipo, "vetor": vetor, "detalhes": detalhes})

    def tipos(self):
        return [e["tipo"] for e in self.eventos]


def criar_conta(id_, saldo):
    return Conta(id=id_, nome_aluno="Teste", senha_hash=hash_senha("1234"), saldo=saldo)


class TestParticipante(unittest.TestCase):
    def setUp(self):
        self.estado = EstadoFalso()
        self.relogio = RelogioVetorial(id_agencia=0, numero_agencias=3)
        self.registro = RegistroFalso()
        self.participante = Participante(0, self.estado, self.relogio, self.registro)

    def test_vota_sim_e_reserva_o_valor_quando_ha_saldo_disponivel(self):
        self.estado.contas[1] = criar_conta(1, 1000)
        resultado = self.participante.preparar("tx-1", {"tipo": "DEBITO", "id_conta": 1, "valor": 100}, 2, None)

        self.assertEqual(resultado["voto"], "SIM")
        self.assertEqual(self.estado.contas[1].reservado, 100)
        self.assertEqual(self.estado.contas[1].saldo, 1000)  # saldo so muda no COMMIT, nao na reserva
        self.assertGreaterEqual(self.estado.chamadas_salvar, 1)  # promessa gravada antes de responder
        self.assertIn("2PC_VOTO_SIM", self.registro.tipos())

    def test_vota_nao_quando_saldo_disponivel_insuficiente(self):
        self.estado.contas[1] = criar_conta(1, 50)
        resultado = self.participante.preparar("tx-1", {"tipo": "DEBITO", "id_conta": 1, "valor": 100}, 2, None)

        self.assertEqual(resultado["voto"], "NAO")
        self.assertEqual(self.estado.contas[1].reservado, 0)
        self.assertIn("2PC_VOTO_NAO", self.registro.tipos())

    def test_vota_nao_quando_conta_nao_existe(self):
        resultado = self.participante.preparar("tx-1", {"tipo": "DEBITO", "id_conta": 99, "valor": 100}, 2, None)
        self.assertEqual(resultado["voto"], "NAO")
        self.assertEqual(resultado["motivo"], "Conta não encontrada nesta agência.")

    def test_preparar_e_idempotente_na_segunda_chamada(self):
        self.estado.contas[1] = criar_conta(1, 1000)
        self.participante.preparar("tx-1", {"tipo": "DEBITO", "id_conta": 1, "valor": 100}, 2, None)
        resultado2 = self.participante.preparar("tx-1", {"tipo": "DEBITO", "id_conta": 1, "valor": 100}, 2, None)

        self.assertEqual(resultado2["voto"], "SIM")
        self.assertEqual(self.estado.contas[1].reservado, 100)  # nao reservou de novo

    def test_decidir_commit_aplica_debito_e_libera_reserva(self):
        self.estado.contas[1] = criar_conta(1, 1000)
        self.participante.preparar("tx-1", {"tipo": "DEBITO", "id_conta": 1, "valor": 100}, 2, None)

        self.participante.decidir("tx-1", "COMMIT", None)

        conta = self.estado.contas[1]
        self.assertEqual(conta.saldo, 900)
        self.assertEqual(conta.reservado, 0)
        self.assertEqual(self.estado.participacoes["tx-1:DEBITO"]["estado"], "COMMITADO")

    def test_decidir_abort_libera_reserva_sem_mudar_saldo(self):
        self.estado.contas[1] = criar_conta(1, 1000)
        self.participante.preparar("tx-1", {"tipo": "DEBITO", "id_conta": 1, "valor": 100}, 2, None)

        self.participante.decidir("tx-1", "ABORT", None)

        conta = self.estado.contas[1]
        self.assertEqual(conta.saldo, 1000)
        self.assertEqual(conta.reservado, 0)

    def test_decidir_e_idempotente_na_segunda_chamada(self):
        self.estado.contas[1] = criar_conta(1, 1000)
        self.participante.preparar("tx-1", {"tipo": "DEBITO", "id_conta": 1, "valor": 100}, 2, None)
        self.participante.decidir("tx-1", "COMMIT", None)
        self.participante.decidir("tx-1", "COMMIT", None)  # repetida - rede pode reentregar

        self.assertEqual(self.estado.contas[1].saldo, 900)  # nao debitou duas vezes

    def test_credito_e_sempre_votado_sim_mesmo_sem_a_conta_de_origem(self):
        self.estado.contas[2] = criar_conta(2, 0)
        resultado = self.participante.preparar("tx-1", {"tipo": "CREDITO", "id_conta": 2, "valor": 50}, 0, None)
        self.assertEqual(resultado["voto"], "SIM")

        self.participante.decidir("tx-1", "COMMIT", None)
        self.assertEqual(self.estado.contas[2].saldo, 50)

    def test_resolver_em_duvida_aplica_decisao_consultada_ao_coordenador(self):
        self.estado.contas[1] = criar_conta(1, 1000)
        self.participante.preparar("tx-1", {"tipo": "DEBITO", "id_conta": 1, "valor": 100}, 2, None)

        resposta_falsa = MagicMock()
        resposta_falsa.json.return_value = {"decisao": "ABORT"}
        with patch("app.services.participante.cliente_interno.get", return_value=resposta_falsa):
            self.participante.resolver_em_duvida()

        self.assertEqual(self.estado.contas[1].reservado, 0)
        self.assertIn("2PC_RESOLVIDA_POR_CONSULTA", self.registro.tipos())

    def test_resolver_em_duvida_avisa_bloqueio_quando_coordenador_nao_responde(self):
        self.estado.contas[1] = criar_conta(1, 1000)
        self.participante.preparar("tx-1", {"tipo": "DEBITO", "id_conta": 1, "valor": 100}, 2, None)

        with patch("app.services.participante.cliente_interno.get", side_effect=Exception("timeout")):
            self.participante.resolver_em_duvida()

        self.assertIn("2PC_BLOQUEADA_AGUARDANDO_COORDENADOR", self.registro.tipos())
        self.assertEqual(self.estado.contas[1].reservado, 100)  # continua presa - 2PC bloqueado


if __name__ == "__main__":
    unittest.main()
