from decimal import Decimal
from pathlib import Path

import pytest

from modules.lote import Limites, ler_lote, processar_lote

CADASTRO = {
    "11222333000181": {"documento": "11.222.333/0001-81", "razao_social": "Alfa", "categoria": "Tecnologia", "email": "", "moeda": "BRL"},
    "55666777000181": {"documento": "55.666.777/0001-81", "razao_social": "Eco", "categoria": "Marketing", "email": "", "moeda": "BRL"},
}
PADRAO = Limites(Decimal("10000.00"), Decimal("5000.00"))

def linha(id_, cnpj="11.222.333/0001-81", valor="100,00", venc="01/12/2026"):
    return {"id_pagamento": id_, "cnpj_fornecedor": cnpj, "valor": valor, "vencimento": venc}

def status(resultado):
    return [r["status"] for r in resultado]

def test_aprovado_com_normalizacao():
    r = processar_lote("lote_x", [linha("PG-1", cnpj="11222333000181", valor="1.250,00", venc="2026-12-06")], CADASTRO, PADRAO)
    assert r == [{"lote": "lote_x", "id_pagamento": "PG-1", "cnpj": "11.222.333/0001-81",
                  "valor": "1250.00", "vencimento": "06/12/2026", "status": "APROVADO"}]

def test_erro_critico_interrompe_o_lote_com_break():
    linhas = [linha("PG-1"), linha("PG-2", valor="-50,00"), linha("PG-3"), linha("PG-4")]
    r = processar_lote("l", linhas, CADASTRO, PADRAO)
    assert status(r) == ["APROVADO", "ERRO_CRITICO", "NAO_PROCESSADO", "NAO_PROCESSADO"]
    assert r[1].get("valor", "") == "" and r[2].get("cnpj", "") == ""

@pytest.mark.parametrize("valor", ["", "abc", "0,00", "-1"])
def test_valores_que_geram_erro_critico(valor):
    assert status(processar_lote("l", [linha("PG-1", valor=valor)], CADASTRO, PADRAO)) == ["ERRO_CRITICO"]

def test_valor_invalido_vem_antes_do_cnpj_invalido():
    r = processar_lote("l", [linha("PG-1", cnpj="123", valor="")], CADASTRO, PADRAO)
    assert status(r) == ["ERRO_CRITICO"]

def test_cnpj_invalido_continua_e_preserva_original():
    linhas = [linha("PG-1", cnpj="11.222.333/0001-00"), linha("PG-2")]
    r = processar_lote("l", linhas, CADASTRO, PADRAO)
    assert status(r) == ["REJEITADO_CADASTRO", "APROVADO"]
    assert r[0]["cnpj"] == "11.222.333/0001-00"

def test_limite_de_alcada_e_exclusivo():
    linhas = [linha("PG-1", valor="10.000,00"), linha("PG-2", valor="R$ 10.000,01")]
    assert status(processar_lote("l", linhas, CADASTRO, PADRAO)) == ["APROVADO", "AUDITORIA"]

def test_mudanca_de_limite_alcada():
    baixo = Limites(Decimal("500.00"), Decimal("5000.00"))
    linhas = [linha("PG-1", valor="499,99"), linha("PG-2", valor="500,01")]
    assert status(processar_lote("l", linhas, CADASTRO, baixo)) == ["APROVADO", "AUDITORIA"]

def test_regra_marketing():
    eco = "55.666.777/0001-81"
    linhas = [linha("PG-1", cnpj=eco, valor="5.000,00"), linha("PG-2", cnpj=eco, valor="5.000,01")]
    assert status(processar_lote("l", linhas, CADASTRO, PADRAO)) == ["APROVADO", "AUDITORIA"]

def test_mudanca_de_limite_marketing():
    eco = "55.666.777/0001-81"
    limites = Limites(Decimal("10000.00"), Decimal("1000.00"))
    assert status(processar_lote("l", [linha("PG-1", cnpj=eco, valor="1.500,00")], CADASTRO, limites)) == ["AUDITORIA"]

def test_marketing_ignora_outras_categorias_e_cnpj_fora_do_cadastro():
    fora = "33.444.555/0001-81"
    linhas = [linha("PG-1", valor="9.000,00"), linha("PG-2", cnpj=fora, valor="9.000,00")]
    assert status(processar_lote("l", linhas, CADASTRO, PADRAO)) == ["APROVADO", "APROVADO"]

def test_ler_lote_ausente_nao_derruba(tmp_path: Path, caplog):
    assert ler_lote(tmp_path / "nao_existe.csv") is None
    assert "Não encontrado" in caplog.text

def test_ler_lote_remove_espacos(tmp_path: Path):
    arq = tmp_path / "lote_99.csv"
    arq.write_text("id_pagamento;cnpj_fornecedor;valor;vencimento\nPG-1; 11.222.333/0001-81 ;  830.40 ;2026-12-06\n\n", encoding="utf-8")
    assert ler_lote(arq) == [{"id_pagamento": "PG-1", "cnpj_fornecedor": "11.222.333/0001-81",
                              "valor": "830.40", "vencimento": "2026-12-06"}]




