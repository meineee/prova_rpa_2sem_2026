from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Iterable

def escrever_csv(caminho: Path, colunas: list[str], linhas: Iterable[dict[str, Any]]) -> int:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with open(caminho, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=colunas, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        for linha in linhas:
            w.writerow({c: ("" if linha.get(c) is None else linha.get(c)) for c in colunas})
            n += 1
    return n

def ler_csv(caminho: Path) -> list[dict[str, str]]:
    if not caminho.exists():
        return []
    with open(caminho, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))



    