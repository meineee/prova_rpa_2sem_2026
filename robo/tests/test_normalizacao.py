from decimal import Decimal

import pytest

from modules.normalizacao import (
    fmt_decimal,
    fmt_valor_erp_desktop,
    formatar_cnpj,
    normalizar_data,
    normalizar_valor,
    numero_flexivel,
    validar_cnpj,
)

# cnpj
@pytest.mark.parametrize("cnpj", [
    "11.222.333/0001-81",
    "11222333000181",
    "88.999.000/0001-98",
    " 44.555.666/0001-81 ".strip(),
])
def test_cnpj_valido(cnpj):
    assert validar_cnpj(cnpj)


@pytest.mark.parametrize("cnpj", [
    "11.222.333/0001-00",
    "11.222.333/0001-82",
    "12.345.678/0001",
    "112223330001811",
    "00000000000000",
    "11.222.333/0001-8A",
    "",
])
def test_cnpj_invalido(cnpj):
    assert not validar_cnpj(cnpj)

def test_formatar_cnpj():
    assert formatar_cnpj("22333444000181") == "22.333.444/0001-81"

# valor
@pytest.mark.parametrize("bruto, esperado", [
    ("1.250,00", Decimal("1250.00")),
    ("R$ 12.500,00", Decimal("12500.00")),
    ("  830.40 ", Decimal("830.40")),
    ("450,9", Decimal("450.90")),
    ("10000.00", Decimal("10000.00")),
    ("-50,00", Decimal("-50.00")),
    ("0,00", Decimal("0.00")),
])
def test_normalizar_valor_validos(bruto, esperado):
    assert normalizar_valor(bruto) == esperado

@pytest.mark.parametrize("bruto", ["", "   ", None, "abc", "R$", "12,34,56", "1.2.3"])
def test_normalizar_valor_invalidos(bruto):
    assert normalizar_valor(bruto) is None

@pytest.mark.parametrize("bruto, esperado", [
    ("R$ 1.500,00", Decimal("1500.00")),
    ("1500.00", Decimal("1500.00")),
    ("1,200.00", Decimal("1200.00")),
    ("R$ 999,90", Decimal("999.90")),
])
def test_numero_flexivel(bruto, esperado):
    assert numero_flexivel(bruto) == esperado

def test_formatos_de_saida():
    assert fmt_decimal(Decimal("450.9")) == "450.90"
    assert fmt_valor_erp_desktop(Decimal("1250")) == "1250,00"

# data
@pytest.mark.parametrize("bruto, esperado", [
    ("2026-12-06", "06/12/2026"),
    ("05/12/2026", "05/12/2026"),
    (" 2026-12-11 ", "11/12/2026"),
])
def test_normalizar_data_valida(bruto, esperado):
    assert normalizar_data(bruto) == esperado

@pytest.mark.parametrize("bruto", ["31/02/2026", "2026/12/06", "12-06-2026", "", None, "amanha"])
def test_normalizar_data_invalida(bruto):
    assert normalizar_data(bruto) is None



