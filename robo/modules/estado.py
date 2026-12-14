from __future__ import annotations

import json
import logging
import os
import shutil
import threading
from pathlib import Path
from typing import Any

log = logging.getLogger("robo.estado")


class Estado:
    def __init__(self, pasta: Path) -> None:
        self.pasta = pasta
        self.arquivo = pasta / "estado.json"
        self._lock = threading.Lock()
        self._dados: dict[str, dict[str, Any]] = self._carregar()

    def _carregar(self) -> dict[str, dict[str, Any]]:
        if not self.arquivo.exists():
            return {}
        try:
            with open(self.arquivo, encoding="utf-8") as fh:
                dados = json.load(fh)
            return dados if isinstance(dados, dict) else {}
        except (OSError, json.JSONDecodeError) as exc:
            log.error("Não foi possível ler estado.json (%s); Começando com estado vazio", exc)
            return {}

    def obter(self, etapa: str, chave: str) -> dict[str, Any] | None:
        with self._lock:
            return self._dados.get(etapa, {}).get(chave)

    def itens(self, etapa: str) -> dict[str, Any]:
        with self._lock:
            return dict(self._dados.get(etapa, {}))

    def marcar(self, etapa: str, chave: str, info: dict[str, Any]) -> None:
        with self._lock:
            self._dados.setdefault(etapa, {})[chave] = info
            self._gravar()

    def _gravar(self) -> None:
        self.pasta.mkdir(parents=True, exist_ok=True)
        tmp = self.arquivo.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self._dados, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, self.arquivo)


def limpar_estado(pasta: Path) -> None:
    if pasta.exists():
        shutil.rmtree(pasta)
    log.info("Estado apagado (%s)", pasta.name)


