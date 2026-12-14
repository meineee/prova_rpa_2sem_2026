from __future__ import annotations

import logging
from decimal import Decimal
from typing import Callable

from config import Config
from modules import catalogo, desktop, email_resumo, erp_api, faturas, lote, portal
from modules.cotacao import obter_cotacoes
from modules.estado import Estado
from modules.fornecedores import carregar_fornecedores

log = logging.getLogger("robo.etapas")

def cmd_config(cfg: Config) -> bool:
    print(f"\n{'VARIAVEL':<20} {'TIPO':<7} VALOR")
    print("-" * 72)
    for nome, valor, tipo in cfg.como_linhas():
        print(f"{nome:<20} {tipo:<7} {valor}")
    return True

def cmd_lote(cfg: Config) -> bool:
    contagem = lote.executar(cfg.DADOS_DIR, cfg.SAIDA_DIR, cfg.LIMITE_ALCADA, cfg.LIMITE_MARKETING)
    return bool(contagem)

def cmd_desktop(cfg: Config) -> bool:
    try:
        desktop.executar(cfg.SAIDA_DIR / "lote_resultado.csv", cfg.ERP_JANELA_TITULO, cfg.PYAUTOGUI_PAUSA,
                         cfg.SAIDA_DIR / "evidencias", Estado(cfg.ESTADO_DIR))
    except desktop.JanelaNaoEncontrada as exc:
        log.error("%s. Abra o ERP (python sistema/erp_desktop.py) e rode de novo. Não foi digitado nenhuma informação.", exc)
        return False
    return True

def cmd_catalogo(cfg: Config) -> bool:
    return catalogo.executar(cfg.BASE_URL, cfg.user_agent, cfg.TIMEOUT_SEGUNDOS, cfg.SAIDA_DIR) > 0

def cmd_faturas(cfg: Config) -> bool:
    cadastro = carregar_fornecedores(cfg.DADOS_DIR / "fornecedores.xlsx")
    moedas = [f["moeda"] for f in cadastro.values()]
    cotacoes = obter_cotacoes(cfg.BASE_URL, moedas, cfg.TIMEOUT_SEGUNDOS, cfg.user_agent)
    res = faturas.processar_pasta(cfg.DADOS_DIR / "faturas", cadastro, cotacoes, cfg.LIMITE_ALCADA)
    faturas.salvar_excel(res, cfg.SAIDA_DIR / "relatorio_faturas.xlsx")
    log.info("faturas: %d lidas, %d pendencias, %d anomalias", len(res.faturas), len(res.pendencias), len(res.anomalias))
    return True

def cmd_erp(cfg: Config) -> bool:
    cfg.exigir("ERP_TOKEN")
    relatorio = cfg.SAIDA_DIR / "relatorio_faturas.xlsx"
    if not relatorio.exists():
        log.error("%s não existe, rode o comando faturas antes", relatorio.name)
        return False
    linhas = faturas.ler_aba_faturas(relatorio)
    params = erp_api.ParametrosErp(url=f"{cfg.BASE_URL}/api/erp/lancamentos", token=cfg.ERP_TOKEN,
                                   timeout=cfg.TIMEOUT_SEGUNDOS, max_tentativas=cfg.MAX_RETRIES)
    contagem = erp_api.executar(linhas, Estado(cfg.ESTADO_DIR), params, cfg.WORKERS_ERP, cfg.SAIDA_DIR)
    return contagem.get(erp_api.FALHA, 0) == 0

def cmd_portal(cfg: Config) -> bool:
    cfg.exigir("PORTAL_USUARIO", "PORTAL_SENHA", "RA")
    params = portal.ParametrosPortal(
        base_url=cfg.BASE_URL, usuario=cfg.PORTAL_USUARIO, senha=cfg.PORTAL_SENHA, ra=cfg.RA,
        limite_alcada=Decimal(str(cfg.LIMITE_ALCADA)), centros=cfg.CENTROS_CUSTO, timeout=cfg.TIMEOUT_SEGUNDOS,
        navegador=cfg.NAVEGADOR)
    contagem = portal.executar(params, Estado(cfg.ESTADO_DIR), cfg.SAIDA_DIR)
    return contagem.get("FALHA", 0) == 0

def cmd_email(cfg: Config) -> bool:
    corpo = email_resumo.montar_corpo(cfg.SAIDA_DIR, cfg.BOT_NAME)
    msg = email_resumo.montar_mensagem(cfg.EMAIL_REMETENTE, cfg.EMAIL_DESTINATARIO, corpo,
                                       cfg.SAIDA_DIR / "relatorio_faturas.xlsx")
    email_resumo.enviar(msg, cfg.SMTP_HOST, cfg.SMTP_PORTA, cfg.SMTP_TLS, cfg.SMTP_USUARIO, cfg.SMTP_SENHA,
                        cfg.TIMEOUT_SEGUNDOS)
    return True

COMANDOS: dict[str, tuple[str, Callable[[Config], bool]]] = {
    "config": ("Mostrar configuração", cmd_config),
    "lote": ("Processar lotes de pagamento", cmd_lote),
    "desktop": ("Lançar aprovados no ERP desktop", cmd_desktop),
    "catalogo": ("Raspar catálogo de preços", cmd_catalogo),
    "faturas": ("Ler PDFs e gerar relatório em Excel", cmd_faturas),
    "erp": ("Lançar faturas na API do ERP", cmd_erp),
    "portal": ("Extrair e aprovar faturas no portal", cmd_portal),
    "email": ("Enviar resumo por e-mail", cmd_email),
}
SEQUENCIA_TUDO = ["lote", "catalogo", "faturas", "erp", "portal", "email"]



