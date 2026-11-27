"""Contrato común para todos los adaptadores de fuentes de datos.

Cada adaptador recibe la `key` específica de su fuente (definida en el YAML del país)
y devuelve un DataFrame normalizado con columnas: period, value.
`period` es un string en formato canónico: 'YYYY' (A), 'YYYY-Qn' (Q), 'YYYY-MM' (M).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar

import httpx
import pandas as pd

TIMEOUT = httpx.Timeout(90.0, connect=20.0)
HEADERS = {"User-Agent": "macro-report/0.1 (research pipeline)"}


class SourceError(RuntimeError):
    pass


class Source(ABC):
    name: ClassVar[str]

    def __init__(self) -> None:
        self.client = httpx.Client(timeout=TIMEOUT, headers=HEADERS, follow_redirects=True)

    def get(self, url: str, **kw) -> httpx.Response:
        last: Exception | None = None
        for _ in range(3):
            try:
                r = self.client.get(url, **kw)
                r.raise_for_status()
                return r
            except httpx.HTTPError as e:  # reintento simple
                last = e
        raise SourceError(f"{self.name}: fallo al descargar {url}: {last}")

    @abstractmethod
    def fetch(self, key: str, freq: str, start: str | None = None) -> pd.DataFrame:
        """Devuelve DataFrame[period:str, value:float] ordenado por period."""


def tidy(periods, values) -> pd.DataFrame:
    df = pd.DataFrame({"period": list(periods), "value": pd.to_numeric(list(values), errors="coerce")})
    df = df.dropna(subset=["value"]).drop_duplicates("period", keep="last")
    return df.sort_values("period").reset_index(drop=True)
