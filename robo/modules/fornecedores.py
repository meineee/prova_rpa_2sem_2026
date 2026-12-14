from __future__ import annotations

import logging
from pathlib import Path
from typing import TypedDict

import pandas as pd

from modules.normalizacao import somente_digitos

log = logging.getLogger("robo.fornecedores")

class Fornecedor(TypedDict):
    documento: str
    razao_social: str
    categoria: str
    email: str
    moeda: str

def carregar_fornecedores(caminho: Path) -> dict[str, Fornecedor]:
    try:
        df = pd.read_excel(caminho, dtype=str).fillna("")
    except (OSError, ValueError) as exc:
        log.error("Não foi possível ler o cadastro %s: %s", caminho.name, exc)
        return {}
    cadastro: dict[str, Fornecedor] = {}
    for linha in df.to_dict("records"):
        chave = somente_digitos(linha.get("documento", ""))
        if not chave:
            continue
        cadastro[chave] = Fornecedor(
            documento=str(linha.get("documento", "")).strip(),
            razao_social=str(linha.get("razao_social", "")).strip(),
            categoria=str(linha.get("categoria", "")).strip(),
            email=str(linha.get("email", "")).strip(),
            moeda=(str(linha.get("moeda", "")).strip().upper() or "BRL"),
        )
    log.info("Cadastro de fornecedores carregado: %d registros", len(cadastro))
    return cadastro


