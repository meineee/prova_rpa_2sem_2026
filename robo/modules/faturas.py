from __future__ import annotations

import logging
import re
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

import pandas as pd
import pdfplumber

from modules.fornecedores import Fornecedor
from modules.logger import mascarar_email
from modules.normalizacao import (
    CENTAVOS,
    formatar_cnpj,
    normalizar_data,
    numero_flexivel,
    parse_data,
    somente_digitos,
)

log = logging.getLogger("robo.faturas")

COLS_FATURAS = ["arquivo", "numero", "documento", "razao_social", "categoria", "emissao", "vencimento",
                "moeda", "valor_original", "cotacao", "valor_brl", "email_contato"]
COLS_PENDENCIAS = ["arquivo", "motivo"]
COLS_RESUMO = ["razao_social", "qtd_faturas", "total_brl"]
COLS_ANOMALIAS = ["arquivo", "tipo", "detalhe"]
CAMPOS_OBRIGATORIOS = ("numero", "documento", "emissao", "vencimento", "valor_original", "email_contato")

# configuração do regex
DATA = r"(\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2})"
RE_NUMERO = re.compile(r"\bNF-\d{4}-\d{4}\b")
RE_CNPJ_MASCARA = re.compile(r"(?<!\d)\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}(?!\d)")
RE_CNPJ_DIGITOS = re.compile(r"(?<![\d-])\d{14}(?!\d)")
RE_NIF_ROTULO = re.compile(r"(?:Tax\s*ID|NIF|VAT(?:\s*(?:No\.?|number))?|Supplier\s*ID)\s*[:#]?\s*(?:[A-Z]{2})?(\d{9})(?!\d)", re.I)
RE_NIF_SOLTO = re.compile(r"(?<![\d./-])\d{9}(?![\d./-])")
RE_EMISSAO = re.compile(r"(?:Emiss[aã]o|Data\s+de\s+emiss[aã]o|Issue\s*date|Invoice\s*date|(?<!due )\bDate)\s*:?\s*" + DATA, re.I)
RE_VENCIMENTO = re.compile(r"(?:Vencimento|Venc\.|Due\s*date|Due|Payment\s*due)\s*:?\s*" + DATA, re.I)
RE_DATA = re.compile(r"(?<![\d/-])" + DATA + r"(?![\d/-])")
RE_VALOR = re.compile(r"(?:VALOR\s+TOTAL|Total(?:\s+(?:a\s+pagar|due|amount))?)\s*:?\s*(?:R\$|US\$|USD|EUR|€|BRL)?\s*(\d[\d.,]*\d|\d)", re.I)
RE_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")

@dataclass
class ResultadoFaturas:
    faturas: list[dict[str, Any]] = field(default_factory=list)
    pendencias: list[dict[str, str]] = field(default_factory=list)
    anomalias: list[dict[str, str]] = field(default_factory=list)
    resumo: list[dict[str, Any]] = field(default_factory=list)

class ArquivoIlegivel(Exception):
    pass

def ler_texto_pdf(caminho: Path) -> str:
    try:
        with pdfplumber.open(caminho) as pdf:
            return "\n".join(pg.extract_text() or "" for pg in pdf.pages)
    except Exception as exc:
        raise ArquivoIlegivel(str(exc) or type(exc).__name__) from exc

def extrair_campos(texto: str) -> dict[str, Any]:
    campos: dict[str, Any] = {k: None for k in CAMPOS_OBRIGATORIOS}

    m = RE_NUMERO.search(texto)
    campos["numero"] = m.group(0) if m else None

    if m := RE_CNPJ_MASCARA.search(texto):
        campos["documento"] = formatar_cnpj(m.group(0))
    elif m := RE_CNPJ_DIGITOS.search(texto):
        campos["documento"] = formatar_cnpj(m.group(0))
    elif m := RE_NIF_ROTULO.search(texto):
        campos["documento"] = m.group(1)
    elif m := RE_NIF_SOLTO.search(texto):
        campos["documento"] = m.group(0)

    emissao = RE_EMISSAO.search(texto)
    venc = RE_VENCIMENTO.search(texto)
    soltas = [d for d in RE_DATA.findall(texto)]
    campos["emissao"] = normalizar_data(emissao.group(1)) if emissao else None
    campos["vencimento"] = normalizar_data(venc.group(1)) if venc else None

    if campos["emissao"] is None and campos["vencimento"] is None and len(soltas) >= 2:
        campos["emissao"], campos["vencimento"] = normalizar_data(soltas[0]), normalizar_data(soltas[1])

    if m := RE_VALOR.search(texto):
        valor = numero_flexivel(m.group(1))
        campos["valor_original"] = valor if valor is not None and valor > 0 else None

    m = RE_EMAIL.search(texto)
    campos["email_contato"] = m.group(0).lower() if m else None
    return campos

def processar_pdf(caminho: Path, cadastro: dict[str, Fornecedor],
                  cotacoes: dict[str, Decimal]) -> tuple[dict[str, Any] | None, str | None]:
    try:
        texto = ler_texto_pdf(caminho)
    except ArquivoIlegivel as exc:
        log.error("%s: PDF ilegível (%s)", caminho.name, exc)
        return None, "ARQUIVO_ILEGIVEL"

    campos = extrair_campos(texto)
    for nome in CAMPOS_OBRIGATORIOS:
        if campos[nome] is None:
            log.warning("%s: Campo ausente %s", caminho.name, nome)
            return None, f"CAMPO_AUSENTE:{nome}"

    fornecedor = cadastro.get(somente_digitos(campos["documento"]))
    if fornecedor is None:
        log.warning("%s: Documento %s não está cadastrado", caminho.name, campos["documento"])
        return None, "FORNECEDOR_NAO_CADASTRADO"

    moeda = fornecedor["moeda"]
    cotacao = cotacoes.get(moeda)
    if cotacao is None:
        log.error("%s: Sem cotação disponível para %s", caminho.name, moeda)
        return None, f"COTACAO_INDISPONIVEL:{moeda}"

    valor_brl = (campos["valor_original"] * cotacao).quantize(CENTAVOS, rounding=ROUND_HALF_UP)
    fatura = {
        "arquivo": caminho.name,
        "numero": campos["numero"],
        "documento": campos["documento"],
        "razao_social": fornecedor["razao_social"],
        "categoria": fornecedor["categoria"],
        "emissao": campos["emissao"],
        "vencimento": campos["vencimento"],
        "moeda": moeda,
        "valor_original": campos["valor_original"],
        "cotacao": cotacao,
        "valor_brl": valor_brl,
        "email_contato": campos["email_contato"],
    }
    log.info("%s: %s lido (%s %s -> R$ %s, contato %s)", caminho.name, fatura["numero"], moeda,
             fatura["valor_original"], valor_brl, mascarar_email(fatura["email_contato"]))
    return fatura, None

def detectar_anomalias(faturas: list[dict[str, Any]], limite_alcada: Decimal) -> list[dict[str, str]]:
    anomalias: list[dict[str, str]] = []
    por_numero: dict[str, list[str]] = defaultdict(list)
    for f in faturas:
        por_numero[f["numero"]].append(f["arquivo"])
    for f in faturas:
        outros = [a for a in por_numero[f["numero"]] if a != f["arquivo"]]
        if outros:
            anomalias.append({"arquivo": f["arquivo"], "tipo": "NUMERO_DUPLICADO",
                              "detalhe": f"{f['numero']} também aparece em: {', '.join(sorted(outros))}"})
        emi, ven = parse_data(f["emissao"]), parse_data(f["vencimento"])
        if emi and ven and ven < emi:
            anomalias.append({"arquivo": f["arquivo"], "tipo": "VENCIMENTO_ANTES_EMISSAO",
                              "detalhe": f"Vencimento {f['vencimento']} anterior a emissão: {f['emissao']}"})
        if f["valor_brl"] > limite_alcada:
            anomalias.append({"arquivo": f["arquivo"], "tipo": "VALOR_ACIMA_ALCADA",
                              "detalhe": f"valor_brl {f['valor_brl']} acima do limite de alçada {limite_alcada:.2f}"})
    return sorted(anomalias, key=lambda a: (a["arquivo"], a["tipo"]))

def resumir_por_fornecedor(faturas: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grupos: dict[str, list[Decimal]] = defaultdict(list)
    for f in faturas:
        grupos[f["razao_social"]].append(f["valor_brl"])
    resumo = [{"razao_social": r, "qtd_faturas": len(v), "total_brl": sum(v, Decimal("0"))} for r, v in grupos.items()]
    return sorted(resumo, key=lambda x: (-x["total_brl"], x["razao_social"]))

def processar_pasta(pasta: Path, cadastro: dict[str, Fornecedor], cotacoes: dict[str, Decimal],
                    limite_alcada: float) -> ResultadoFaturas:
    res = ResultadoFaturas()
    arquivos = sorted(p for p in pasta.iterdir() if p.is_file() and p.suffix.lower() == ".pdf") if pasta.exists() else []
    if not arquivos:
        log.error("Nenhum PDF foi encontrado em: %s", pasta)
    for pdf in arquivos:
        try:
            fatura, motivo = processar_pdf(pdf, cadastro, cotacoes)
        except Exception as exc:
            log.exception("%s: Um erro inesperado ocorreu", pdf.name)
            fatura, motivo = None, f"ERRO_INESPERADO:{type(exc).__name__}"
        if fatura:
            res.faturas.append(fatura)
        else:
            res.pendencias.append({"arquivo": pdf.name, "motivo": motivo or ""})
    res.faturas.sort(key=lambda f: (f["numero"], f["arquivo"]))
    res.pendencias.sort(key=lambda p: p["arquivo"])
    res.anomalias = detectar_anomalias(res.faturas, Decimal(str(limite_alcada)))
    res.resumo = resumir_por_fornecedor(res.faturas)
    return res

# Configuração do Excel
def _df(linhas: list[dict[str, Any]], colunas: list[str]) -> pd.DataFrame:
    df = pd.DataFrame(linhas, columns=colunas)
    for c in ("valor_original", "valor_brl", "total_brl", "cotacao"):
        if c in df.columns:
            df[c] = df[c].astype(float)
    return df

def salvar_excel(res: ResultadoFaturas, caminho: Path) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(caminho, engine="openpyxl") as xw:
        _df(res.faturas, COLS_FATURAS).to_excel(xw, sheet_name="faturas", index=False)
        _df(res.pendencias, COLS_PENDENCIAS).to_excel(xw, sheet_name="pendencias", index=False)
        _df(res.resumo, COLS_RESUMO).to_excel(xw, sheet_name="resumo_fornecedor", index=False)
        _df(res.anomalias, COLS_ANOMALIAS).to_excel(xw, sheet_name="anomalias", index=False)
        formatos = {"valor_original": "0.00", "valor_brl": "0.00", "total_brl": "0.00", "cotacao": "0.0000"}
        for aba in xw.book.worksheets:
            for coluna in aba.iter_cols():
                nome = coluna[0].value
                largura = max(len(str(c.value or "")) for c in coluna)
                aba.column_dimensions[coluna[0].column_letter].width = min(largura + 2, 45)
                if nome in formatos:
                    for cel in coluna[1:]:
                        cel.number_format = formatos[nome]
    log.info("Relatório gravado com sucesso: %s", caminho.name)

def ler_aba_faturas(caminho: Path) -> list[dict[str, Any]]:
    df = pd.read_excel(caminho, sheet_name="faturas", dtype={"documento": str, "numero": str, "vencimento": str})
    return df.fillna("").to_dict("records")




