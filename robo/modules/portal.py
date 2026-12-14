from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

from modules.arquivos import escrever_csv, ler_csv
from modules.estado import Estado
from modules.normalizacao import fmt_decimal, numero_flexivel

log = logging.getLogger("robo.portal")

COLS_PENDENCIAS = ["numero", "fornecedor", "cnpj", "categoria", "valor", "vencimento"]
COLS_APROVACOES = ["numero", "centro_custo", "status", "protocolo"]
APROVADA, AGUARDANDO = "APROVADA", "AGUARDANDO_HUMANO"

class ErroPortal(RuntimeError):
    pass

@dataclass(frozen=True)
class ParametrosPortal:
    base_url: str
    usuario: str
    senha: str
    ra: str
    limite_alcada: Decimal
    centros: dict[str, str]
    timeout: float
    navegador: str = "chrome"

# driver, configurado para que funcione com outros navegadores (.env)
def criar_driver(navegador: str) -> WebDriver:
    if navegador == "firefox":
        return webdriver.Firefox()
    if navegador == "edge":
        return webdriver.Edge()
    opts = webdriver.ChromeOptions()
    opts.add_argument("--window-size=1280,900")
    return webdriver.Chrome(options=opts)


# login
def login(driver: WebDriver, p: ParametrosPortal, espera: WebDriverWait) -> None:
    driver.get(f"{p.base_url}/portal/login.html")
    campo_usuario = espera.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "#usuario")))
    campo_usuario.clear()
    campo_usuario.send_keys(p.usuario)
    driver.find_element(By.CSS_SELECTOR, "input#senha[type='password']").send_keys(p.senha)
    driver.find_element(By.XPATH, "//form[@id='form-login']//button[@type='submit']").click()
    try:
        espera.until(EC.any_of(
            EC.url_contains("faturas.html"),
            EC.text_to_be_present_in_element((By.ID, "mensagem"), "invalidos"),
        ))
    except TimeoutException as exc:
        raise ErroPortal("Login sem resposta do portal") from exc
    if "faturas.html" not in driver.current_url:
        raise ErroPortal("O login falhou, verifique usuário ou senha inválidos")
    log.info("Login realizado no portal com sucesso!")

# Extração das pendências
def _ler_linhas(driver: WebDriver) -> list[dict[str, str]]:
    itens = []
    for tr in driver.find_elements(By.CSS_SELECTOR, "#tabela-faturas tbody tr"):
        celula = lambda classe: tr.find_element(By.CSS_SELECTOR, f"td.{classe}").text.strip()  # noqa: E731
        valor = numero_flexivel(celula("valor"))
        itens.append({
            "numero": celula("numero"),
            "fornecedor": celula("fornecedor"),
            "cnpj": celula("cnpj"),
            "categoria": celula("categoria"),
            "valor": fmt_decimal(valor) if valor is not None else "",
            "vencimento": celula("vencimento"),
        })
    return itens

# Problema do <tbody> resolvido 
def extrair_pendencias(driver: WebDriver, espera: WebDriverWait) -> list[dict[str, str]]:
    pendencias: list[dict[str, str]] = []
    while True:
        espera.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "#conteudo #tabela-faturas")))
        info = driver.find_element(By.ID, "info-pagina").text
        da_pagina = _ler_linhas(driver)
        log.info("portal %s: %d faturas", info, len(da_pagina))
        pendencias.extend(da_pagina)
        proxima = driver.find_element(By.XPATH, "//button[@id='proxima']")
        if not proxima.is_enabled():
            break
        tbody_antigo = driver.find_element(By.CSS_SELECTOR, "#tabela-faturas tbody")
        proxima.click()
        espera.until(EC.staleness_of(tbody_antigo))
    return pendencias

# aprovação das faturas
def centro_de_custo(categoria: str, centros: dict[str, str]) -> str | None:
    return centros.get(categoria) or next((cc for cat, cc in centros.items() if cat.lower() == categoria.lower()), None)

def _ler_protocolo_nova_aba(driver: WebDriver, espera: WebDriverWait, abrir) -> str:
    original = driver.current_window_handle
    abas_antes = set(driver.window_handles)
    abrir()
    espera.until(EC.number_of_windows_to_be(len(abas_antes) + 1))
    nova = next(h for h in driver.window_handles if h not in abas_antes)
    try:
        driver.switch_to.window(nova)
        protocolo = espera.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "#comprovante strong#protocolo"))).text.strip()
    finally:
        driver.close()
        driver.switch_to.window(original)
    return protocolo

def aprovar_fatura(driver: WebDriver, espera: WebDriverWait, fatura: dict[str, str], cc: str,
                   p: ParametrosPortal, estado: Estado) -> dict[str, str]:
    numero = fatura["numero"]
    driver.get(f"{p.base_url}/portal/aprovar.html?numero={numero}")

    espera.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "select#centro-custo")))
    espera.until(EC.presence_of_element_located((By.XPATH, f"//select[@id='centro-custo']/option[@value='{cc}']")))
    Select(driver.find_element(By.ID, "centro-custo")).select_by_value(cc)

    espera.until(EC.frame_to_be_available_and_switch_to_it((By.CSS_SELECTOR, "iframe#frame-observacao")))
    try:
        obs = espera.until(EC.visibility_of_element_located((By.XPATH, "//textarea[@id='observacao']")))
        obs.clear()
        obs.send_keys(f"Aprovado pelo robô - RA {p.ra}")
    finally:
        driver.switch_to.default_content()

    driver.find_element(By.XPATH, "//button[normalize-space()='Aprovar fatura']").click()
    alerta = espera.until(EC.alert_is_present())
    log.info("%s: Confirmação do navegador, %s", numero, alerta.text)
    alerta.accept()

    espera.until(EC.any_of(
        EC.visibility_of_element_located((By.CSS_SELECTOR, "#resultado a#link-comprovante")),
        EC.visibility_of_element_located((By.CSS_SELECTOR, "#resultado #erro-aprovacao")),
    ))
    erros = driver.find_elements(By.CSS_SELECTOR, "#erro-aprovacao")
    if erros:
        msg = erros[0].text
        if "limite" in msg.lower():
            log.warning("%s: Portal recusou por conta do limite de alçada > %s", numero, AGUARDANDO)
            return {"numero": numero, "centro_custo": "", "status": AGUARDANDO, "protocolo": ""}
        raise ErroPortal(f"Portal recusou a aprovação feita, {msg}")

    link = driver.find_element(By.CSS_SELECTOR, "a#link-comprovante")
    href = link.get_attribute("href")
    estado.marcar("portal", numero, {"centro_custo": cc, "protocolo": "", "comprovante": href})

    protocolo = _ler_protocolo_nova_aba(driver, espera, link.click)
    estado.marcar("portal", numero, {"centro_custo": cc, "protocolo": protocolo, "comprovante": href})
    log.info("%s: APROVADA no %s, protocolo %s", numero, cc, protocolo)
    return {"numero": numero, "centro_custo": cc, "status": APROVADA, "protocolo": protocolo}

def _retomar_protocolo(driver: WebDriver, espera: WebDriverWait, numero: str, info: dict[str, Any],
                       estado: Estado) -> str:
    href = info.get("comprovante", "")
    protocolo = _ler_protocolo_nova_aba(driver, espera, lambda: driver.execute_script("window.open(arguments[0], '_blank');", href))
    if not protocolo:
        protocolo = parse_qs(urlparse(href).query).get("protocolo", [""])[0]
    estado.marcar("portal", numero, {**info, "protocolo": protocolo})
    log.info("%s: Foi retomado - Protocolo %s recuperado do comprovante", numero, protocolo)
    return protocolo

def _protocolos_anteriores(saida_dir: Path) -> dict[str, dict[str, str]]:
    return {l["numero"]: l for l in ler_csv(saida_dir / "portal_aprovacoes.csv") if l.get("status") == APROVADA}

def executar(p: ParametrosPortal, estado: Estado, saida_dir: Path) -> dict[str, int]:
    if not p.ra:
        raise ErroPortal("RA não foi configurado > (variável RA no .env)")
    anteriores = _protocolos_anteriores(saida_dir)
    driver = criar_driver(p.navegador)
    aprovacoes: list[dict[str, str]] = []
    try:
        espera = WebDriverWait(driver, p.timeout)
        login(driver, p, espera)
        pendencias = extrair_pendencias(driver, espera)
        escrever_csv(saida_dir / "portal_pendencias.csv", COLS_PENDENCIAS, pendencias)
        log.info("portal_pendencias.csv criado: %d faturas", len(pendencias))

        for fatura in pendencias:
            numero = fatura["numero"]
            try:
                valor = Decimal(fatura["valor"] or "0")
                if valor > p.limite_alcada:
                    log.warning("%s: Valor %s acima da alçada %s -> %s", numero, valor, p.limite_alcada, AGUARDANDO)
                    aprovacoes.append({"numero": numero, "centro_custo": "", "status": AGUARDANDO, "protocolo": ""})
                    continue
                info = estado.obter("portal", numero)
                if info:
                    protocolo = info.get("protocolo") or anteriores.get(numero, {}).get("protocolo", "")
                    if not protocolo:
                        protocolo = _retomar_protocolo(driver, espera, numero, info, estado)
                    log.info("%s: Já foi aprovado anteriormente (estado.json)", numero)
                    aprovacoes.append({"numero": numero, "centro_custo": info.get("centro_custo", ""),
                                       "status": APROVADA, "protocolo": protocolo})
                    continue
                cc = centro_de_custo(fatura["categoria"], p.centros)
                if cc is None:
                    raise ErroPortal(f"Categoria sem centro de custo configurado, {fatura['categoria']!r}")
                aprovacoes.append(aprovar_fatura(driver, espera, fatura, cc, p, estado))
            except (WebDriverException, ErroPortal, ArithmeticError) as exc:
                msg = re.sub(r"\s+", " ", str(exc)).strip()[:200]
                log.error("%s: Falha na aprovação (%s): %s", numero, type(exc).__name__, msg)
                aprovacoes.append({"numero": numero, "centro_custo": "", "status": "FALHA", "protocolo": ""})
                try:
                    driver.switch_to.alert.dismiss()
                except WebDriverException:
                    pass
    finally:
        if aprovacoes:
            escrever_csv(saida_dir / "portal_aprovacoes.csv", COLS_APROVACOES, aprovacoes)
        driver.quit()

    contagem: dict[str, int] = {}
    for a in aprovacoes:
        contagem[a["status"]] = contagem.get(a["status"], 0) + 1
    log.info("portal_aprovacoes.csv criado %s", contagem)
    return contagem



















