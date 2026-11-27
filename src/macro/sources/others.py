"""Adaptadores REST: FMI (WEO DataMapper), Banco Mundial, FRED y Banco Central de Chile."""

from __future__ import annotations

import io
import json
import os
from datetime import date

import pandas as pd

from .base import Source, SourceError, tidy


class IMF_WEO(Source):
    """FMI World Economic Outlook vía DataMapper. key: 'INDICADOR/ISO3' (incluye proyecciones)."""

    name = "imf_weo"
    base = "https://www.imf.org/external/datamapper/api/v1"

    def fetch(self, key, freq, start=None):
        ind, iso3 = key.split("/")
        d = self.get(f"{self.base}/{ind}/{iso3}").json()
        vals = d.get("values", {}).get(ind, {}).get(iso3)
        if not vals:
            raise SourceError(f"imf_weo: sin datos para {key}")
        df = tidy(vals.keys(), vals.values())
        return df[df.period >= start[:4]] if start else df


class WorldBank(Source):
    """Banco Mundial API v2. key: 'INDICADOR/ISO2'."""

    name = "worldbank"
    base = "https://api.worldbank.org/v2"

    def fetch(self, key, freq, start=None):
        ind, iso2 = key.split("/")
        d = self.get(f"{self.base}/country/{iso2}/indicator/{ind}",
                     params={"format": "json", "per_page": 20000}).json()
        if len(d) < 2 or not d[1]:
            raise SourceError(f"worldbank: sin datos para {key}")
        df = tidy((o["date"] for o in d[1]), (o["value"] for o in d[1]))
        return df[df.period >= start[:4]] if start else df


class FRED(Source):
    """FRED (St. Louis Fed) vía descarga CSV pública. key: ID de serie."""

    name = "fred"

    def fetch(self, key, freq, start=None):
        r = self.get("https://fred.stlouisfed.org/graph/fredgraph.csv", params={"id": key})
        df = pd.read_csv(io.StringIO(r.text))
        date_col = df.columns[0]
        dates = pd.to_datetime(df[date_col])
        if freq == "M":
            per = dates.dt.strftime("%Y-%m")
        elif freq == "Q":
            per = dates.dt.year.astype(str) + "-Q" + dates.dt.quarter.astype(str)
        else:
            per = dates.dt.strftime("%Y")
        out = tidy(per, df[key])
        return out[out.period >= start] if start else out


class BCCh(Source):
    """Banco Central de Chile — API BDE (SieteRestWS). Requiere registro gratuito en
    https://si3.bcentral.cl/estadisticas/Principal1/Web_Services/index.htm
    Autenticación: API Key Token (BDE → "Mi Cuenta" → "Apikey Token", vence al año) en la
    variable de entorno BCCH_TOKEN (preferida). Como respaldo, BCCH_USER / BCCH_PASS para
    usuarios antiguos. Siempre vía entorno o archivo .env, nunca en git.
    key: código de serie BDE, p.ej. 'F032.IMC.IND.Z.Z.EP18.Z.Z.0.M'."""

    name = "bcch"
    base = "https://si3.bcentral.cl/SieteRestWS/SieteRestWS.ashx"

    @staticmethod
    def available() -> bool:
        return bool(os.getenv("BCCH_TOKEN") or (os.getenv("BCCH_USER") and os.getenv("BCCH_PASS")))

    @staticmethod
    def auth_params() -> dict[str, str]:
        """Parámetros de autenticación: token si existe; si no, usuario/contraseña."""
        if os.getenv("BCCH_TOKEN"):
            return {"token": os.environ["BCCH_TOKEN"]}
        if os.getenv("BCCH_USER") and os.getenv("BCCH_PASS"):
            return {"user": os.environ["BCCH_USER"], "pass": os.environ["BCCH_PASS"]}
        raise SourceError("bcch: faltan credenciales (BCCH_TOKEN, o BCCH_USER/BCCH_PASS)")

    def call(self, **params) -> dict:
        """Llamada a la API REST; lanza SourceError si BCCh devuelve Codigo != 0."""
        raw = self.get(self.base, params={**self.auth_params(), **params}).content
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:  # la API a veces responde en Latin-1
            text = raw.decode("latin-1")
        d = json.loads(text)
        if d.get("Codigo") != 0:
            raise SourceError(f"bcch: error {d.get('Codigo')}: {d.get('Descripcion')}")
        return d

    def fetch(self, key, freq, start=None, agg: str = "mean"):
        """Series diarias se agregan al período de `freq` con `agg` ("mean" o "last")."""
        params = {"function": "GetSeries", "timeseries": key}
        if start:
            params["firstdate"] = f"{start[:4]}-01-01"
        try:
            d = self.call(**params)
        except SourceError as e:
            raise SourceError(f"{e} ({key})") from None
        obs = d["Series"]["Obs"] or []
        if not obs:
            raise SourceError(f"bcch: serie sin observaciones ({key})")
        return bcch_obs_to_frame(obs, freq, agg)


def bcch_obs_to_frame(obs: list[dict], freq: str, agg: str = "mean", today: date | None = None) -> pd.DataFrame:
    """Agrega observaciones BCCh a `freq`. Con agg="mean", el período en curso (incompleto) se descarta
    para no publicar como mensual/trimestral un promedio parcial."""
    if agg not in ("mean", "last"):
        raise ValueError(f"agg desconocido: {agg}")
    dates = pd.to_datetime([o["indexDateString"] for o in obs], format="%d-%m-%Y")
    vals = pd.to_numeric([o["value"] if o.get("statusCode") == "OK" else None for o in obs], errors="coerce")
    if freq == "M":
        per = dates.strftime("%Y-%m")
    elif freq == "Q":
        per = pd.Index([f"{d.year}-Q{d.quarter}" for d in dates])
    elif freq == "D":
        per = dates.strftime("%Y-%m-%d")
    else:
        per = dates.strftime("%Y")
    df = pd.DataFrame({"period": per, "value": vals}).dropna()
    g = df.groupby("period", sort=True)["value"]
    out = g.mean() if agg == "mean" else g.last()
    if agg == "mean" and freq in ("M", "Q") and len(dates) and (dates.max() - dates.min()).days > 0:
        today = today or date.today()
        current = today.strftime("%Y-%m") if freq == "M" else f"{today.year}-Q{(today.month - 1) // 3 + 1}"
        daily = len(df) > out.size  # solo si hay más de una observación por período (serie diaria)
        if daily:
            out = out[out.index < current]
    return tidy(out.index, out.values)
