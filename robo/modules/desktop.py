from __future__ import annotations

import logging
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from modules.arquivos import ler_csv
from modules.estado import Estado
from modules.normalizacao import fmt_valor_erp_desktop, formatar_cnpj, normalizar_data

log = logging.getLogger("robo.desktop")

class JanelaNaoEncontrada(RuntimeError):
    pass

# aprovados
def pagamentos_aprovados(lote_resultado: Path) -> list[dict[str, str]]:
    registros = []
    for l in ler_csv(lote_resultado):
        if l.get("status") != "APROVADO":
            continue
        registros.append({
            "id_pagamento": l["id_pagamento"].strip(),
            "cnpj": formatar_cnpj(l["cnpj"]),
            "valor": fmt_valor_erp_desktop(Decimal(l["valor"])),
            "vencimento": normalizar_data(l["vencimento"]) or l["vencimento"],
        })
    return registros

# janela do sistema
def ativar_janela(titulo: str) -> None:
    import pygetwindow as gw

    janelas = [j for j in gw.getWindowsWithTitle(titulo) if j.title.strip() == titulo] or gw.getWindowsWithTitle(titulo)
    if not janelas:
        raise JanelaNaoEncontrada(f"Janela do sistema '{titulo}' não está aberta")
    janela = janelas[0]
    if janela.isMinimized:
        janela.restore()
    try:
        janela.activate()
    except Exception:
        janela.minimize()
        janela.restore()
    log.info("Janela do sistema '%s' localizada e selecionada", titulo)

# digitacao
def _digitar_texto(pyautogui: Any, texto: str) -> None:
    for i, parte in enumerate(texto.split("/")):
        if i:
            pyautogui.press("divide")
        if parte:
            pyautogui.write(parte, interval=0.02)

def _digitar_campo(pyautogui: Any, texto: str) -> None:
    _digitar_texto(pyautogui, texto)
    pyautogui.sleep(0.1)

def lancar_registro(pyautogui: Any, reg: dict[str, str]) -> None:
    _digitar_campo(pyautogui, reg["id_pagamento"])
    pyautogui.press("tab")
    _digitar_campo(pyautogui, reg["cnpj"])
    pyautogui.press("tab")
    _digitar_campo(pyautogui, reg["valor"])
    pyautogui.press("tab")
    _digitar_campo(pyautogui, reg["vencimento"])
    pyautogui.press("enter")

# captura de tela
def _evidencia(pyautogui: Any, pasta: Path, nome: str) -> Path | None:
    pasta.mkdir(parents=True, exist_ok=True)
    arq = pasta / f"{datetime.now():%Y%m%d-%H%M%S}_{nome}.png"
    try:
        pyautogui.screenshot(str(arq))
    except Exception as exc:
        log.error("Não foi possível fazer a captura de tela '%s': %s", nome, exc)
        return None
    log.info("Captura de tela salva: %s", arq.name)
    return arq

def executar(lote_resultado: Path, titulo: str, pausa: float, evidencias: Path, estado: Estado) -> int:
    registros = pagamentos_aprovados(lote_resultado)
    if not registros:
        log.warning("Nenhum pagamento APROVADO em %s (Rode o comando 'lote')", lote_resultado.name)
        return 0
    pendentes = [r for r in registros if not estado.obter("desktop", r["id_pagamento"])]
    for r in registros:
        if r not in pendentes:
            log.info("%s: Já lançado no ERP desktop (estado.json) -> ignorado", r["id_pagamento"])
    if not pendentes:
        log.info("Todos os %d pagamentos aprovados já estavam lançados", len(registros))
        return 0

    try:
        import pyautogui
    except ImportError as exc:
        raise RuntimeError(f"PyAutoGUI não está instalado (pip install -r requirements.txt): {exc}") from exc

    pyautogui.FAILSAFE = True
    pyautogui.PAUSE = pausa

    ativar_janela(titulo)
    pyautogui.sleep(0.8)
    _evidencia(pyautogui, evidencias, "antes")

    lancados = 0
    for reg in pendentes:
        lancar_registro(pyautogui, reg)
        pyautogui.sleep(0.3)
        estado.marcar("desktop", reg["id_pagamento"], {"lancado_em": datetime.now().isoformat(timespec="seconds")})
        lancados += 1
        log.info("%s Lançado no ERP desktop (%d/%d)", reg["id_pagamento"], lancados, len(pendentes))

    _evidencia(pyautogui, evidencias, "depois")
    log.info("ERP desktop: %d Registros lançados", lancados)
    print(f"\n>>> {lancados} Registros lançados no ERP desktop.")
    return lancados


