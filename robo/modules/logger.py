from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

FORMATO = "%(asctime)s | %(levelname)-8s | %(threadName)-12s | %(name)s | %(message)s"
_RE_EMAIL = re.compile(r"([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")

def configurar_logs(pasta_logs: Path, nivel: str = "INFO") -> logging.Logger:
    pasta_logs.mkdir(parents=True, exist_ok=True)
    raiz = logging.getLogger("robo")
    if raiz.handlers:
        return raiz
    raiz.setLevel(getattr(logging, nivel, logging.INFO))
    fmt = logging.Formatter(FORMATO, datefmt="%Y-%m-%d %H:%M:%S")
    arquivo = RotatingFileHandler(pasta_logs / "robo.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    arquivo.setFormatter(fmt)
    console = logging.StreamHandler()
    console.setFormatter(fmt)
    raiz.addHandler(arquivo)
    raiz.addHandler(console)
    raiz.propagate = False
    return raiz

# Regra LGPD
def mascarar_email(email: str) -> str:
    return _RE_EMAIL.sub(lambda m: f"{m.group(1)}***@{m.group(2)}", email or "")