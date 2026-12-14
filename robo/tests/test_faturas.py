from decimal import Decimal

from modules.faturas import detectar_anomalias, extrair_campos, resumir_por_fornecedor

LEIAUTE_BR = """CONTAFACIL BPO - FATURA DE SERVICOS
Numero: NF-2026-0101
Emissao: 03/11/2026        Vencimento: 03/12/2026
Fornecedor: Alfa Tecnologia Ltda
CNPJ: 11.222.333/0001-81
Contato: faturamento@alfatec.com.br
VALOR TOTAL: R$ 1.500,00"""

LEIAUTE_BILINGUE = """FATURA / INVOICE
Doc No. NF-2026-0102
Supplier ID 22333444000181
Issue date 2026-11-04
Due 2026-12-04
E-mail para duvidas: contas@brilholimpeza.com.br
Total: 2380.75"""

LEIAUTE_ESTRANGEIRO = """INVOICE
Invoice number: NF-2026-0109
Tax ID: 512345678
Date: 2026-11-11 Due date: 2026-12-11
Billing contact: billing@cloudnorth.io
Total: USD 1,200.00"""

def test_leiaute_brasileiro():
    c = extrair_campos(LEIAUTE_BR)
    assert c == {"numero": "NF-2026-0101", "documento": "11.222.333/0001-81", "emissao": "03/11/2026",
                 "vencimento": "03/12/2026", "valor_original": Decimal("1500.00"),
                 "email_contato": "faturamento@alfatec.com.br"}

def test_leiaute_bilingue_cnpj_sem_mascara_e_data_iso():
    c = extrair_campos(LEIAUTE_BILINGUE)
    assert c["documento"] == "22.333.444/0001-81"
    assert (c["emissao"], c["vencimento"]) == ("04/11/2026", "04/12/2026")
    assert c["valor_original"] == Decimal("2380.75")

def test_leiaute_estrangeiro_nif_e_valor_em_dolar():
    c = extrair_campos(LEIAUTE_ESTRANGEIRO)
    assert c["documento"] == "512345678"
    assert (c["emissao"], c["vencimento"]) == ("11/11/2026", "11/12/2026")
    assert c["valor_original"] == Decimal("1200.00")

def test_campo_ausente_vira_none():
    sem_total = LEIAUTE_BILINGUE.replace("Total: 2380.75", "")
    assert extrair_campos(sem_total)["valor_original"] is None

def _fatura(arquivo, numero, emissao="01/11/2026", venc="01/12/2026", brl="100.00", razao="A"):
    return {"arquivo": arquivo, "numero": numero, "emissao": emissao, "vencimento": venc,
            "valor_brl": Decimal(brl), "razao_social": razao}

def test_anomalias():
    faturas = [
        _fatura("a.pdf", "NF-1", brl="10000.01"),
        _fatura("b.pdf", "NF-2", emissao="10/12/2026", venc="01/12/2026"),
        _fatura("c.pdf", "NF-2"),
        _fatura("d.pdf", "NF-3", brl="10000.00"),
    ]
    tipos = [(a["arquivo"], a["tipo"]) for a in detectar_anomalias(faturas, Decimal("10000"))]
    assert tipos == [("a.pdf", "VALOR_ACIMA_ALCADA"), ("b.pdf", "NUMERO_DUPLICADO"),
                     ("b.pdf", "VENCIMENTO_ANTES_EMISSAO"), ("c.pdf", "NUMERO_DUPLICADO")]

def test_resumo_ordenado_por_total_decrescente():
    resumo = resumir_por_fornecedor([_fatura("a", "1", brl="10", razao="X"), _fatura("b", "2", brl="50", razao="Y"),
                                     _fatura("c", "3", brl="45", razao="X")])
    assert [(r["razao_social"], r["qtd_faturas"], r["total_brl"]) for r in resumo] == [
        ("X", 2, Decimal("55.00")), ("Y", 1, Decimal("50.00"))]



