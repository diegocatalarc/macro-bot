from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = ROOT / "config" / "countries"
DATA_DIR = ROOT / "data"


@dataclass(frozen=True)
class SourceSpec:
    source: str
    key: str
    # Agregación de datos de mayor frecuencia (p. ej. diarios BCCh) al período del indicador:
    # "mean" (promedio) o "last" (último dato). Solo la usan fuentes que la soportan (bcch).
    agg: str | None = None
    # Factor multiplicativo para homogeneizar unidades entre fuentes (p. ej. 0.001: millones → miles de millones).
    scale: float | None = None


@dataclass(frozen=True)
class Indicator:
    id: str
    label_es: str
    label_en: str
    unit: str
    freq: str  # A | Q | M
    block: str
    sources: list[SourceSpec] = field(default_factory=list)


@dataclass(frozen=True)
class CountryConfig:
    iso2: str
    meta: dict
    start: str
    indicators: list[Indicator]
    quality: dict = field(default_factory=dict)
    analysis: dict = field(default_factory=dict)
    report: dict = field(default_factory=dict)

    def indicator(self, ind_id: str) -> Indicator:
        for i in self.indicators:
            if i.id == ind_id:
                return i
        raise KeyError(ind_id)


def load_country(iso2: str) -> CountryConfig:
    path = CONFIG_DIR / f"{iso2.upper()}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"No existe configuración para {iso2}: {path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    inds = [
        Indicator(**{**i, "sources": [SourceSpec(**s) for s in i["sources"]]})
        for i in raw["indicators"]
    ]
    ids = [i.id for i in inds]
    if len(ids) != len(set(ids)):
        raise ValueError(f"IDs de indicador duplicados en {path}")
    return CountryConfig(iso2=raw["country"]["iso2"], meta=raw["country"], start=raw.get("start", "1990-01"), indicators=inds,
                         quality=raw.get("quality", {}), analysis=raw.get("analysis", {}),
                         report=raw.get("report", {}))
