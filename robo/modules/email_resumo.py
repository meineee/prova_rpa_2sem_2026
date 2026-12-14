from __future__ import annotations

import logging
import smtplib
from collections import Counter
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path

import pandas as pd

from modules.arquivos import ler_csv
from modules.logger import mascarar_email

log = logging.getLogger("robo.email")

ASSUNTO = "[RPA ContaFacil] Resumo de execução do robo"
XLSX_MIME = ("application", "vnd.openxmlformats-officedocument.spreadsheetml.sheet")

def _abas(relatorio: Path) -> dict[str, pd.DataFrame]:
    if not relatorio.exists():
        return {}
    try:
        return pd.read_excel(relatorio, sheet_name=None, dtype=str)
    except (OSError, ValueError) as exc:
        log.error("Não foi possível ler %s: %s", relatorio.name, exc)
        return {}

def montar_corpo(saida: Path, bot: str) -> str:
    lote = Counter(l["status"] for l in ler_csv(saida / "lote_resultado.csv"))
    erp = Counter(l["status"] for l in ler_csv(saida / "lancamentos_erp.csv"))
    portal = Counter(l["status"] for l in ler_csv(saida / "portal_aprovacoes.csv"))
    produtos = len(ler_csv(saida / "catalogo.csv"))
    abas = _abas(saida / "relatorio_faturas.xlsx")
    lidas = len(abas.get("faturas", []))
    pendentes = len(abas.get("pendencias", []))
    anom = abas.get("anomalias")
    qtd_anom = 0 if anom is None else anom["arquivo"].nunique()
    ocorrencias = 0 if anom is None else len(anom)

    def bloco(contagem: Counter) -> str:
        return "\n".join(f"  - {k}: {v}" for k, v in sorted(contagem.items())) or "  - (Etapa não executada)"

    return f"""Olá,

Segue o resumo da execução do robo {bot} em {datetime.now():%d/%m/%Y %H:%M}.

PAGAMENTOS (lotes) - Total {sum(lote.values())}
{bloco(lote)}

FATURAS (PDF)
  - Lidas: {lidas}
  - Lançadas no ERP: {erp.get('LANCADO', 0) + erp.get('JA_LANCADO', 0)} (novas: {erp.get('LANCADO', 0)}, já existentes: {erp.get('JA_LANCADO', 0)})
  - Falhas no lançamento: {erp.get('FALHA', 0)}
  - Pendentes (Não lidas): {pendentes}
  - Com anomalidades: {qtd_anom} ({ocorrencias} ocorrências)

PORTAL DE FORNECEDORES
{bloco(portal)}

CATÁLOGO DE PRECOS
  - Produtos: {produtos}

O relatório de faturas segue em anexo.

--
Mensagem automática, não responda."""

def montar_mensagem(remetente: str, destinatario: str, corpo: str, anexo: Path) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = remetente
    msg["To"] = destinatario
    msg["Subject"] = f"{ASSUNTO} - {datetime.now():%d/%m/%Y %H:%M}"
    msg.set_content(corpo)
    if anexo.exists():
        msg.add_attachment(anexo.read_bytes(), maintype=XLSX_MIME[0], subtype=XLSX_MIME[1], filename=anexo.name)
    else:
        log.warning("Anexo %s não encontrado; E-mail sem anexo", anexo.name)
    return msg

def enviar(msg: EmailMessage, host: str, porta: int, usar_tls: bool, usuario: str, senha: str, timeout: float) -> None:
    with smtplib.SMTP(host, porta, timeout=timeout) as smtp:
        smtp.ehlo()
        if usar_tls:
            smtp.starttls()
            smtp.ehlo()
        if usuario:
            smtp.login(usuario, senha)
        smtp.send_message(msg)
    log.info("E-mail enviado para %s via %s:%d", mascarar_email(msg["To"]), host, porta)