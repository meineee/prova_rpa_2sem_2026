from __future__ import annotations

import re
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

_PESOS_DV1 = (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)
_PESOS_DV2 = (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)
CENTAVOS = Decimal("0.01")


# cnpj
def somente_digitos(texto: str) -> str:
    return re.sub(r"\D", "", texto or "")

def _dv_cnpj(base: str, pesos: tuple[int, ...]) -> int:
    resto = sum(int(d) * p for d, p in zip(base, pesos)) % 11
    return 0 if resto < 2 else 11 - resto

def validar_cnpj(cnpj: str) -> bool:
    texto = (cnpj or "").strip()
    if not re.fullmatch(r"[\d./-]+", texto):
        return False
    d = somente_digitos(texto)
    if len(d) != 14:
        return False
    if d == d[0] * 14:
        return False
    return _dv_cnpj(d[:12], _PESOS_DV1) == int(d[12]) and _dv_cnpj(d[:13], _PESOS_DV2) == int(d[13])

def formatar_cnpj(cnpj: str) -> str:
    d = somente_digitos(cnpj)
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"

# valor
def normalizar_valor(texto: str | None) -> Decimal | None:
    if texto is None:
        return None
    t = texto.replace("R$", "").replace(" ", "").replace(" ", "").strip()
    if not t:
        return None
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    if not re.fullmatch(r"[-+]?\d+(\.\d+)?", t):
        return None
    try:
        return Decimal(t).quantize(CENTAVOS, rounding=ROUND_HALF_UP)
    except InvalidOperation:
        return None

def numero_flexivel(texto: str) -> Decimal | None:
    t = re.sub(r"[^\d.,-]", "", texto or "")
    if not re.search(r"\d", t):
        return None
    ultimo = max(t.rfind(","), t.rfind("."))
    if ultimo >= 0 and 1 <= len(t) - ultimo - 1 <= 2:
        inteiro, dec = t[:ultimo], t[ultimo + 1:]
        t = re.sub(r"[.,]", "", inteiro) + "." + dec
    else:
        t = re.sub(r"[.,]", "", t)
    try:
        return Decimal(t).quantize(CENTAVOS, rounding=ROUND_HALF_UP)
    except InvalidOperation:
        return None

def fmt_decimal(valor: Decimal | float) -> str:
    return f"{Decimal(str(valor)).quantize(CENTAVOS, rounding=ROUND_HALF_UP)}"

def fmt_valor_erp_desktop(valor: Decimal | float) -> str:
    return fmt_decimal(valor).replace(".", ",")

# datas
_FORMATOS_DATA = ("%d/%m/%Y", "%Y-%m-%d")

def parse_data(texto: str | None) -> datetime | None:
    t = (texto or "").strip()
    for fmt in _FORMATOS_DATA:
        try:
            return datetime.strptime(t, fmt)
        except ValueError:
            continue
    return None

def normalizar_data(texto: str | None) -> str | None:
    d = parse_data(texto)
    return d.strftime("%d/%m/%Y") if d else None



