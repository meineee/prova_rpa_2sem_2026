from __future__ import annotations

import csv
import logging
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from modules.arquivos import escrever_csv
from modules.fornecedores import Fornecedor, carregar_fornecedores
from modules.normalizacao import (
    fmt_decimal,
    formatar_cnpj,
    normalizar_data,
    normalizar_valor,
    somente_digitos,
    validar_cnpj,
)

log = logging.getLogger("robo.lote")

COLUNAS = ["lote", "id_pagamento", "cnpj", "valor", "vencimento", "status"]

APROVADO = "APROVADO"
AUDITORIA = "AUDITORIA"
REJEITADO = "REJEITADO_CADASTRO"
ERRO_CRITICO = "ERRO_CRITICO"
NAO_PROCESSADO = "NAO_PROCESSADO"

@dataclass(frozen=True)
class Limites:
    alcada: Decimal
    marketing: Decimal

def _limpar(linha: dict[str | None, Any]) -> dict[str, str]:
    return {str(k).strip(): (v or "").strip() if isinstance(v, str) else "" for k, v in linha.items() if k}

def ler_lote(caminho: Path) -> list[dict[str, str]] | None:
    log.info("lendo %s", caminho.name)
    try:
        with open(caminho, encoding="utf-8-sig", newline="") as fh:
            return [_limpar(l) for l in csv.DictReader(fh, delimiter=";") if any((v or "").strip() for v in l.values() if isinstance(v, str))]
    except FileNotFoundError:
        log.error("Arquivo de lote não encontrado: %s", caminho.name)
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        log.error("Arquivo de lote ilegível %s: %s", caminho.name, exc)
    finally:
        log.info("Fim da tentativa de leitura de %s", caminho.name)
    return None

def processar_lote(nome: str, linhas: list[dict[str, str]],
                   cadastro: dict[str, Fornecedor], limites: Limites) -> list[dict[str, str]]:
    resultado: list[dict[str, str]] = []
    interrompido = False
    for linha in linhas:
        id_pag = linha.get("id_pagamento", "")
        valor = normalizar_valor(linha.get("valor"))
        cnpj_bruto = linha.get("cnpj_fornecedor", "")
        venc = normalizar_data(linha.get("vencimento")) or linha.get("vencimento", "")

        if valor is None or valor <= 0:
            log.error("%s %s: Valor inválido (%r) -> ERRO_CRITICO; Lote interrompido", nome, id_pag, linha.get("valor"))
            resultado.append({"lote": nome, "id_pagamento": id_pag, "status": ERRO_CRITICO})
            interrompido = True
            break

        registro = {"lote": nome, "id_pagamento": id_pag, "valor": fmt_decimal(valor), "vencimento": venc}

        if not validar_cnpj(cnpj_bruto):
            registro.update(cnpj=cnpj_bruto, status=REJEITADO)
            log.warning("%s %s: CNPJ inválido -> %s", nome, id_pag, REJEITADO)
            resultado.append(registro)
            continue

        registro["cnpj"] = formatar_cnpj(cnpj_bruto)
        fornecedor = cadastro.get(somente_digitos(cnpj_bruto))

        if valor > limites.alcada:
            registro["status"] = AUDITORIA
            log.warning("%s %s: Valor %s acima da alçada %s -> AUDITORIA", nome, id_pag, valor, limites.alcada)
            resultado.append(registro)
            continue

        if fornecedor and fornecedor["categoria"] == "Marketing" and valor > limites.marketing:
            registro["status"] = AUDITORIA
            log.warning("%s %s: Marketing com valor %s > %s -> AUDITORIA", nome, id_pag, valor, limites.marketing)
            resultado.append(registro)
            continue

        registro["status"] = APROVADO
        log.info("%s %s: APROVADO (valor %s)", nome, id_pag, valor)
        resultado.append(registro)

    if interrompido:
        for linha in linhas[len(resultado):]:
            log.info("%s %s: NAO_PROCESSADO (Lote interrompido)", nome, linha.get("id_pagamento", ""))
            resultado.append({"lote": nome, "id_pagamento": linha.get("id_pagamento", ""), "status": NAO_PROCESSADO})
    return resultado

def listar_lotes(pasta: Path) -> list[Path]:
    return sorted(pasta.glob("lote_*.csv"))

def executar(dados_dir: Path, saida_dir: Path, limite_alcada: float, limite_marketing: float) -> dict[str, int]:
    cadastro = carregar_fornecedores(dados_dir / "fornecedores.xlsx")
    limites = Limites(Decimal(str(limite_alcada)), Decimal(str(limite_marketing)))
    arquivos = listar_lotes(dados_dir / "lotes")
    if not arquivos:
        log.error("Nenhum lote encontrado em %s", dados_dir / "lotes")
    todas: list[dict[str, str]] = []
    for arq in arquivos:
        linhas = ler_lote(arq)
        if linhas is None:
            continue
        todas.extend(processar_lote(arq.stem, linhas, cadastro, limites))
    escrever_csv(saida_dir / "lote_resultado.csv", COLUNAS, todas)
    contagem: dict[str, int] = {}
    for r in todas:
        contagem[r["status"]] = contagem.get(r["status"], 0) + 1
    log.info("lote_resultado.csv gravado: %d linhas %s", len(todas), contagem)
    return contagem











