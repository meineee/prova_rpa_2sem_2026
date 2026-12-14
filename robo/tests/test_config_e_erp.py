from decimal import Decimal

import pytest

from config.settings import ErroConfiguracao, carregar_config, para_bool
from modules import erp_api
from modules.logger import mascarar_email

@pytest.mark.parametrize("texto, esperado", [("false", False), ("False", False), ("0", False), ("nao", False),
                                             ("true", True), ("1", True), ("sim", True)])
def test_para_bool(texto, esperado):
    assert para_bool(texto) is esperado

def test_para_bool_invalido():
    with pytest.raises(ErroConfiguracao):
        para_bool("talvez")

def test_config_tipada_e_segredos_mascarados(monkeypatch, tmp_path):
    monkeypatch.setenv("LIMITE_ALCADA", "5000.50")
    monkeypatch.setenv("MAX_RETRIES", "7")
    monkeypatch.setenv("MODO_PRODUCAO", "false")
    monkeypatch.setenv("ERP_TOKEN", "segredo-123")
    cfg = carregar_config(tmp_path / ".env-inexistente")
    assert cfg.LIMITE_ALCADA == 5000.50 and isinstance(cfg.LIMITE_ALCADA, float)
    assert cfg.MAX_RETRIES == 7 and cfg.MODO_PRODUCAO is False
    exibicao = dict((n, v) for n, v, _ in cfg.como_linhas())
    assert exibicao["ERP_TOKEN"] == "****"

def test_mascarar_email():
    assert mascarar_email("faturamento@alfatec.com.br") == "f***@alfatec.com.br"

# ERP, sessão falsa para teste
class Resp:
    def __init__(self, status, corpo=None):
        self.status_code, self._corpo = status, corpo or {}

    def json(self):
        return self._corpo

class SessaoFalsa:
    def __init__(self, respostas):
        self.respostas, self.chamadas = list(respostas), 0

    def post(self, *a, **k):
        self.chamadas += 1
        return self.respostas.pop(0)

FATURA = {"numero": "NF-2026-0003", "documento": "11.222.333/0001-81", "vencimento": "01/12/2026", "valor_brl": Decimal("10")}
P = erp_api.ParametrosErp(url="http://x", token="t", timeout=1, max_tentativas=4, espera_base=0, espera_max=0)

def test_503_e_repetido_ate_201():
    s = SessaoFalsa([Resp(503), Resp(503), Resp(201, {"id_erp": "ERP-1"})])
    assert erp_api.enviar_fatura(s, FATURA, P) == {"numero": "NF-2026-0003", "status": "LANCADO", "id_erp": "ERP-1", "tentativas": 3}

def test_409_conta_como_ja_lancado():
    assert erp_api.enviar_fatura(SessaoFalsa([Resp(409)]), FATURA, P)["status"] == "JA_LANCADO"

@pytest.mark.parametrize("codigo", [400, 401])
def test_erros_definitivos_nao_repetem(codigo):
    s = SessaoFalsa([Resp(codigo), Resp(201)])
    r = erp_api.enviar_fatura(s, FATURA, P)
    assert r["status"] == "FALHA" and s.chamadas == 1

def test_desiste_apos_max_retries():
    s = SessaoFalsa([Resp(503)] * 10)
    r = erp_api.enviar_fatura(s, FATURA, P)
    assert r["status"] == "FALHA" and r["tentativas"] == 4 == s.chamadas

