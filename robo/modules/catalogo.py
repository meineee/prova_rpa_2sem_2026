from __future__ import annotations

import logging
import time
from pathlib import Path
from urllib import robotparser
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup, Tag

from modules.arquivos import escrever_csv
from modules.normalizacao import fmt_decimal, numero_flexivel

log = logging.getLogger("robo.catalogo")

COLUNAS = ["sku", "nome", "fornecedor", "preco", "em_promocao"]

class ErroCatalogo(RuntimeError):
    pass

def carregar_robots(sessao: requests.Session, base_url: str, timeout: float) -> robotparser.RobotFileParser:
    url = urljoin(base_url + "/", "robots.txt")
    rp = robotparser.RobotFileParser(url)
    resp = sessao.get(url, timeout=timeout)
    if resp.status_code == 200:
        rp.parse(resp.text.splitlines())
    elif resp.status_code in (401, 403):
        rp.disallow_all = True
    else:
        rp.allow_all = True
    return rp

def _texto(no: Tag | None) -> str:
    return " ".join(no.get_text(" ").split()) if no else ""

def extrair_produtos(html: str) -> list[dict[str, str]]:
    sopa = BeautifulSoup(html, "html.parser")
    produtos = []
    for card in sopa.select("article.produto-card"):
        sku = _texto(card.select_one(".sku")) or card.get("data-sku", "")
        promo = card.select_one(".preco--promocional")
        regular = card.select_one(".preco--regular")
        preco = numero_flexivel(_texto(promo or regular))
        if not sku or preco is None:
            log.warning("card ignorado (sku=%r, preco=%r)", sku, preco)
            continue
        produtos.append({
            "sku": str(sku).strip(),
            "nome": _texto(card.select_one(".produto-nome")),
            "fornecedor": _texto(card.select_one(".fornecedor")),
            "preco": fmt_decimal(preco),
            "em_promocao": "sim" if promo else "nao",
        })
    return produtos

def proxima_pagina(html: str, url_atual: str) -> str | None:
    link = BeautifulSoup(html, "html.parser").select_one("a.proxima[href]")
    return urljoin(url_atual, link["href"]) if link else None

def raspar(base_url: str, user_agent: str, timeout: float, max_paginas: int = 100) -> list[dict[str, str]]:
    sessao = requests.Session()
    sessao.headers["User-Agent"] = user_agent
    rp = carregar_robots(sessao, base_url, timeout)
    atraso = float(rp.crawl_delay(user_agent) or 0)
    log.info("robots.txt lido; crawl-delay=%ss", atraso)

    url: str | None = urljoin(base_url + "/", "catalogo/")
    vistos: set[str] = set()
    produtos: list[dict[str, str]] = []
    while url and url not in vistos and len(vistos) < max_paginas:
        if not rp.can_fetch(user_agent, url):
            log.warning("robots.txt não permite acesso a %s; ignorado", url)
            break
        time.sleep(atraso)
        vistos.add(url)
        resp = sessao.get(url, timeout=timeout)
        if resp.status_code != 200:
            raise ErroCatalogo(f"status {resp.status_code} em {url}")
        resp.encoding = resp.encoding or "utf-8"
        da_pagina = extrair_produtos(resp.text)
        log.info("pagina %s: %d produtos", url.rsplit("/", 1)[-1] or "index", len(da_pagina))
        produtos.extend(da_pagina)
        url = proxima_pagina(resp.text, url)
    return produtos

def executar(base_url: str, user_agent: str, timeout: float, saida_dir: Path) -> int:
    produtos = raspar(base_url, user_agent, timeout)
    unicos = {p["sku"]: p for p in produtos}
    ordenados = sorted(unicos.values(), key=lambda p: p["sku"])
    n = escrever_csv(saida_dir / "catalogo.csv", COLUNAS, ordenados)
    log.info("catalogo.csv gravado: %d produtos", n)
    return n


