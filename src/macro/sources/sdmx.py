"""Adaptadores SDMX (CSV) para BIS y OCDE."""

from __future__ import annotations

import io

import pandas as pd

from .base import Source, SourceError, tidy


def _period(p: str, freq: str) -> str:
    # BIS/OCDE ya entregan 'YYYY-Qn', 'YYYY-MM', 'YYYY'; daily se recorta a mes si se pide M
    if freq == "M" and len(p) == 10:
        return p[:7]
    return p


class BIS(Source):
    """Bank for International Settlements — SDMX v2.
    key: 'DATAFLOW/SERIES_KEY', p.ej. 'WS_CBPOL/M.CL'."""

    name = "bis"
    base = "https://stats.bis.org/api/v2/data/dataflow/BIS"

    def fetch(self, key, freq, start=None):
        flow, series = key.split("/", 1)
        params = {"format": "csv"}
        if start:
            params["c[TIME_PERIOD]"] = f"ge:{start}"
        r = self.get(f"{self.base}/{flow}/1.0/{series}", params=params)
        df = pd.read_csv(io.StringIO(r.text), dtype=str)
        if df.empty or "TIME_PERIOD" not in df:
            raise SourceError(f"bis: sin datos para {key}")
        return tidy((_period(p, freq) for p in df["TIME_PERIOD"]), df["OBS_VALUE"])


class OECD(Source):
    """OCDE — SDMX REST. key: 'AGENCY,DATAFLOW,VERSION/SERIES_KEY'."""

    name = "oecd"
    base = "https://sdmx.oecd.org/public/rest/data"

    def fetch(self, key, freq, start=None):
        flow, series = key.split("/", 1)
        params = {"startPeriod": start} if start else {}
        r = self.get(
            f"{self.base}/{flow}/{series}",
            params=params,
            headers={"Accept": "application/vnd.sdmx.data+csv"},
        )
        if r.text.startswith("NoRecords"):
            raise SourceError(f"oecd: sin datos para {key}")
        df = pd.read_csv(io.StringIO(r.text), dtype=str)
        if df.empty:
            raise SourceError(f"oecd: sin datos para {key}")
        # Un key bien especificado debe devolver una sola serie; si hay varias, error explícito.
        dims = [c for c in df.columns if c not in {"DATAFLOW", "TIME_PERIOD", "OBS_VALUE"}
                and df[c].nunique() > 1 and c.isupper() and c not in {"OBS_STATUS", "CONF_STATUS", "DECIMALS", "UNIT_MULT", "BASE_PER", "REF_YEAR_PRICE"}]
        if dims:
            raise SourceError(f"oecd: key ambigua {key}; varía en {dims}")
        return tidy(df["TIME_PERIOD"], df["OBS_VALUE"])
