from __future__ import annotations

import logging
import queue
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests
from tenacity import (
    RetryError,
    Retrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from modules.arquivos import escrever_csv
from modules.estado import Estado
from modules.normalizacao import fmt_decimal

log = logging.getLogger("robo.erp")

COLUNAS = ["numero", "status", "id_erp", "tentativas"]
LANCADO, JA_LANCADO, FALHA = "LANCADO", "JA_LANCADO", "FALHA"
_FIM = object()

class ErroTransitorio(Exception):
    """503 ou falha de rede: Tente de novo."""

@dataclass(frozen=True)
class ParametrosErp:
    url: str
    token: str
    timeout: float
    max_tentativas: int
    espera_base: float = 0.5
    espera_max: float = 8.0

def montar_payload(fatura: dict[str, Any]) -> dict[str, Any]:
    return {
        "numero": str(fatura["numero"]),
        "documento": str(fatura["documento"]),
        "vencimento": str(fatura["vencimento"]),
        "valor_brl": float(fmt_decimal(fatura["valor_brl"])),
    }

def enviar_fatura(sessao: requests.Session, fatura: dict[str, Any], p: ParametrosErp) -> dict[str, Any]:
    payload = montar_payload(fatura)
    tentativas = 0

    def _post() -> requests.Response:
        nonlocal tentativas
        tentativas += 1
        try:
            resp = sessao.post(p.url, json=payload, timeout=p.timeout,
                               headers={"Authorization": f"Bearer {p.token}"})
        except (requests.ConnectionError, requests.Timeout) as exc:
            log.warning("%s: Tentativa %d falhou na rede (%s)", payload["numero"], tentativas, type(exc).__name__)
            raise ErroTransitorio(str(exc)) from exc
        if resp.status_code == 503:
            log.warning("%s: Tentativa %d -> 503 (ERP instável), será realizado uma nova tentativa", payload["numero"], tentativas)
            raise ErroTransitorio("503")
        return resp

    retentador = Retrying(
        retry=retry_if_exception_type(ErroTransitorio),
        stop=stop_after_attempt(p.max_tentativas),
        wait=wait_exponential(multiplier=p.espera_base, max=p.espera_max),
        reraise=False,
    )

    try:
        resp = retentador(_post)
    except RetryError:
        log.error("%s: Falha após %d tentativas (ERP indisponível)", payload["numero"], tentativas)
        return {"numero": payload["numero"], "status": FALHA, "id_erp": "", "tentativas": tentativas}

    if resp.status_code == 201:
        id_erp = _json(resp).get("id_erp", "")
        log.info("%s: Lançado como %s (Tentativas=%d)", payload["numero"], id_erp, tentativas)
        return {"numero": payload["numero"], "status": LANCADO, "id_erp": id_erp, "tentativas": tentativas}
    if resp.status_code == 409:
        log.info("%s: ERP informa que já existe (409) -> JA_LANCADO", payload["numero"])
        return {"numero": payload["numero"], "status": JA_LANCADO, "id_erp": "", "tentativas": tentativas}
    
    log.error("%s: Erro definitivo HTTP %d: %s", payload["numero"], resp.status_code, _json(resp).get("erro", ""))
    return {"numero": payload["numero"], "status": FALHA, "id_erp": "", "tentativas": tentativas}

def _json(resp: requests.Response) -> dict[str, Any]:
    try:
        dado = resp.json()
        return dado if isinstance(dado, dict) else {}
    except ValueError:
        return {}

def _worker(fila: "queue.Queue[Any]", resultados: dict[int, dict[str, Any]], estado: Estado,
            p: ParametrosErp, trava: threading.Lock) -> None:
    sessao = requests.Session()
    while True:
        item = fila.get()
        try:
            if item is _FIM:
                return
            indice, fatura = item
            numero = str(fatura["numero"])
            anterior = estado.obter("erp", numero)
            if anterior:
                linha = {"numero": numero, "status": JA_LANCADO, "id_erp": anterior.get("id_erp", ""), "tentativas": 0}
                log.info("%s: Já lançado em outra execução (estado.json) -> Sem POST", numero)
            else:
                try:
                    linha = enviar_fatura(sessao, fatura, p)
                except Exception:
                    log.exception("%s: Erro inesperado", numero)
                    linha = {"numero": numero, "status": FALHA, "id_erp": "", "tentativas": 0}
                if linha["status"] in (LANCADO, JA_LANCADO):
                    estado.marcar("erp", numero, {"status": linha["status"], "id_erp": linha["id_erp"]})
            with trava:
                resultados[indice] = linha
        finally:
            fila.task_done()

def lancar(faturas: list[dict[str, Any]], estado: Estado, p: ParametrosErp, n_workers: int) -> list[dict[str, Any]]:
    fila: "queue.Queue[Any]" = queue.Queue()
    resultados: dict[int, dict[str, Any]] = {}
    trava = threading.Lock()
    threads = [threading.Thread(target=_worker, args=(fila, resultados, estado, p, trava),
                                name=f"erp-worker-{i + 1}", daemon=True) for i in range(n_workers)]
    for t in threads:
        t.start()
    for item in enumerate(faturas):
        fila.put(item)
    fila.join()
    for _ in threads:
        fila.put(_FIM)
    for t in threads:
        t.join()
    return [resultados[i] for i in sorted(resultados)]

def executar(faturas: list[dict[str, Any]], estado: Estado, p: ParametrosErp, n_workers: int,
             saida_dir: Path) -> dict[str, int]:
    linhas = lancar(faturas, estado, p, n_workers)
    escrever_csv(saida_dir / "lancamentos_erp.csv", COLUNAS, linhas)
    contagem: dict[str, int] = {}
    for l in linhas:
        contagem[l["status"]] = contagem.get(l["status"], 0) + 1
    log.info("lancamentos_erp.csv gravado: %s", contagem)
    return contagem






