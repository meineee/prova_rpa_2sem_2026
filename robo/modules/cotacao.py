from __future__ import annotations

import asyncio
import logging
import time
from decimal import Decimal

import httpx

log = logging.getLogger("robo.cotacao")

class ErroCotacao(RuntimeError):
    pass

def interpretar_cotacao(moeda: str, dados: dict) -> Decimal:
    """Formato AwesomeAPI: {"USDBRL": {"bid": "5.4321", ...}}."""
    try:
        return Decimal(str(dados[f"{moeda}BRL"]["bid"]))
    except (KeyError, TypeError, ArithmeticError) as exc:
        raise ErroCotacao(f"Resposta não esperada para {moeda}: {dados!r}") from exc

async def _buscar(cliente: httpx.AsyncClient, base_url: str, moeda: str) -> tuple[str, Decimal]:
    resp = await cliente.get(f"{base_url}/api/cotacao/{moeda}-BRL")
    if resp.status_code != 200:
        raise ErroCotacao(f"cotacao {moeda}-BRL: HTTP {resp.status_code}")
    return moeda, interpretar_cotacao(moeda, resp.json())

async def _buscar_todas(base_url: str, moedas: list[str], timeout: float, user_agent: str) -> dict[str, Decimal]:
    async with httpx.AsyncClient(timeout=timeout, headers={"User-Agent": user_agent}) as cliente:
        resultados = await asyncio.gather(*(_buscar(cliente, base_url, m) for m in moedas), return_exceptions=True)
    cotacoes: dict[str, Decimal] = {}
    for moeda, r in zip(moedas, resultados):
        if isinstance(r, BaseException):
            log.error("Falha na cotação de %s: %s", moeda, r)
        else:
            cotacoes[r[0]] = r[1]
    return cotacoes

def obter_cotacoes(base_url: str, moedas: list[str], timeout: float, user_agent: str) -> dict[str, Decimal]:
    estrangeiras = sorted({m for m in moedas if m and m != "BRL"})
    inicio = time.perf_counter()
    cotacoes = asyncio.run(_buscar_todas(base_url, estrangeiras, timeout, user_agent)) if estrangeiras else {}
    log.info("Cotações %s obtidas em paralelo em %.2fs: %s", estrangeiras, time.perf_counter() - inicio,
             {k: str(v) for k, v in cotacoes.items()})
    cotacoes["BRL"] = Decimal("1")
    return cotacoes

