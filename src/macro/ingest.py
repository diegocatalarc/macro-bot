"""Orquesta la descarga: por cada indicador prueba sus fuentes en orden de prioridad."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from .config import CountryConfig, Indicator
from .sources import REGISTRY, SourceError
from .sources.others import BCCh
from .store import Store


@dataclass
class FetchResult:
    indicator: str
    status: str  # ok | failed
    source: str | None = None
    n_obs: int = 0
    last_period: str | None = None
    message: str = ""


def fetch_indicator(cfg: CountryConfig, ind: Indicator, store: Store, vintage: date) -> FetchResult:
    clients = {}
    errors = []
    for spec in ind.sources:
        if spec.source == "bcch" and not BCCh.available():
            errors.append("bcch: sin credenciales (omitido)")
            continue
        cls = REGISTRY[spec.source]
        client = clients.setdefault(spec.source, cls())
        try:
            kw = {"agg": spec.agg} if spec.agg else {}
            df = client.fetch(spec.key, ind.freq, start=cfg.start, **kw)
            if spec.scale is not None:
                df = df.assign(value=df["value"] * spec.scale)
            if df.empty:
                raise SourceError(f"{spec.source}: serie vacía")
        except SourceError as e:
            errors.append(str(e))
            store.log(country=cfg.iso2, indicator=ind.id, source=spec.source, source_key=spec.key,
                      vintage=vintage, status="failed", n_obs=0, message=str(e)[:500])
            continue
        n = store.write(cfg.iso2, ind.id, ind.freq, spec.source, spec.key, df, vintage)
        last = df["period"].iloc[-1]
        store.log(country=cfg.iso2, indicator=ind.id, source=spec.source, source_key=spec.key,
                  vintage=vintage, status="ok", n_obs=n, last_period=last, message="")
        return FetchResult(ind.id, "ok", spec.source, n, last, "; ".join(errors))
    return FetchResult(ind.id, "failed", message="; ".join(errors))


def fetch_all(cfg: CountryConfig, store: Store, only: list[str] | None = None,
              vintage: date | None = None) -> list[FetchResult]:
    vintage = vintage or date.today()
    inds = [i for i in cfg.indicators if not only or i.id in only]
    return [fetch_indicator(cfg, i, store, vintage) for i in inds]
