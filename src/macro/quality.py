"""Controles de calidad de datos: actualidad, huecos, valores atípicos y contraste entre fuentes.

Cada control devuelve un `Check` con estado ok | warn | fail. El reporte se guarda como JSON
en data/quality/ y acompaña al informe (anexo metodológico).
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import date

import numpy as np
import pandas as pd

from .config import DATA_DIR, CountryConfig, Indicator
from .store import Store


@dataclass
class Check:
    kind: str        # staleness | gaps | outlier | cross_source
    target: str
    status: str      # ok | warn | fail
    detail: str
    value: float | None = None


# ----------------------------------------------------------------------------- utilidades

def period_index(period: str, freq: str) -> int:
    """Convierte un período en un entero ordinal para medir distancias."""
    y = int(period[:4])
    if freq == "M":
        return y * 12 + int(period[5:7]) - 1
    if freq == "Q":
        return y * 4 + int(period[-1]) - 1
    return y


def current_index(freq: str, today: date) -> int:
    if freq == "M":
        return today.year * 12 + today.month - 1
    if freq == "Q":
        return today.year * 4 + (today.month - 1) // 3
    return today.year


def is_rate(ind: Indicator) -> bool:
    """Series en % o pp se analizan en diferencias; el resto en variación logarítmica."""
    return "%" in ind.unit or ind.unit.startswith("pp")


def robust_z(x: pd.Series) -> pd.Series:
    med = x.median()
    mad = (x - med).abs().median() * 1.4826
    return (x - med) / mad if mad > 0 else x * 0


def annual_growth_from_quarterly(s: pd.DataFrame) -> pd.Series:
    """Crecimiento anual (promedio del año) a partir de niveles trimestrales; solo años completos."""
    df = s.assign(year=s["period"].str[:4].astype(int))
    g = df.groupby("year")["value"].agg(["mean", "count"])
    g = g[g["count"] == 4]["mean"]
    return (g.pct_change() * 100).dropna()


# ----------------------------------------------------------------------------- controles

def check_staleness(ind: Indicator, s: pd.DataFrame, max_lag: dict, today: date) -> Check:
    last = s["period"].iloc[-1]
    lag = current_index(ind.freq, today) - period_index(last, ind.freq)
    limit = max_lag.get(ind.freq, 3)
    status = "ok" if lag <= limit else ("warn" if lag <= 2 * limit else "fail")
    return Check("staleness", ind.id, status, f"último dato {last} (atraso {max(lag, 0)} períodos, máx. {limit})", float(lag))


def check_gaps(ind: Indicator, s: pd.DataFrame) -> Check:
    idx = s["period"].map(lambda p: period_index(p, ind.freq))
    expected = idx.iloc[-1] - idx.iloc[0] + 1
    missing = int(expected - idx.nunique())
    return Check("gaps", ind.id, "ok" if missing == 0 else "warn",
                 "sin huecos" if missing == 0 else f"{missing} período(s) faltante(s)", float(missing))


def check_outliers(ind: Indicator, s: pd.DataFrame, z_lim: float, recent: int) -> list[Check]:
    v = s.set_index("period")["value"]
    chg = v.diff() if is_rate(ind) or (v <= 0).any() else np.log(v).diff() * 100
    z = robust_z(chg.dropna())
    flagged = z[z.abs() > z_lim].tail(recent) if len(z) else z
    flagged = flagged[flagged.index.isin(v.index[-recent:])]
    if flagged.empty:
        return [Check("outlier", ind.id, "ok", f"sin variaciones atípicas en los últimos {recent} períodos")]
    unit = "pp" if is_rate(ind) else "%"
    return [Check("outlier", ind.id, "warn",
                  f"{p}: variación {chg[p]:+.2f}{unit} (z robusto {z[p]:+.1f})", float(z[p]))
            for p in flagged.index]


def check_cross(spec: dict, store: Store, country: str) -> Check:
    a = store.series(country, spec["a"])
    b = store.series(country, spec["b"])
    label = spec.get("label", f"{spec['a']} vs {spec['b']}")
    if a.empty or b.empty:
        return Check("cross_source", label, "warn", "una de las series no está disponible")
    t, tol = spec["transform"], float(spec["tol"])

    if t == "annual_growth":
        ga = annual_growth_from_quarterly(a)
        gb = b.assign(year=b["period"].astype(int)).set_index("year")["value"]
        common = ga.index.intersection(gb.index)[-10:]
        diff = (ga[common] - gb[common])
        unit = "pp"
    elif t == "qoq_growth":
        va, vb = a.set_index("period")["value"], b.set_index("period")["value"]
        ga, gb = (va / va.shift(1) - 1) * 100, (vb / vb.shift(1) - 1) * 100
        common = ga.dropna().index.intersection(gb.dropna().index)[-12:]
        diff = ga[common] - gb[common]
        unit = "pp"
    elif t == "yoy_vs_level":
        va = a.set_index("period")["value"]
        yoy = (va / va.shift(12) - 1) * 100
        vb = b.set_index("period")["value"]
        common = yoy.dropna().index.intersection(vb.index)[-24:]
        diff = yoy[common] - vb[common]
        unit = "pp"
    else:
        va, vb = a.set_index("period")["value"], b.set_index("period")["value"]
        common = va.index.intersection(vb.index)[-24:]
        diff = (va[common] / vb[common] - 1) * 100 if t == "level_pct" else va[common] - vb[common]
        unit = "%" if t == "level_pct" else "pp"

    if len(common) == 0:
        return Check("cross_source", label, "warn", "sin períodos en común")
    worst = diff.abs().idxmax()
    mx = float(diff.abs().max())
    n_bad = int((diff.abs() > tol).sum())
    status = "ok" if n_bad == 0 else ("warn" if n_bad <= max(1, len(common) // 5) else "fail")
    detail = (f"{len(common)} períodos comparados; máx. desvío {mx:.2f}{unit} en {worst}; "
              f"{n_bad} fuera de tolerancia ±{tol}{unit}")
    return Check("cross_source", label, status, detail, mx)


# ----------------------------------------------------------------------------- orquestación

def run_checks(cfg: CountryConfig, store: Store, today: date | None = None) -> list[Check]:
    today = today or date.today()
    q = cfg.quality
    max_lag = q.get("max_lag", {"M": 3, "Q": 2, "A": 2})
    z_lim = float(q.get("outlier_z", 4.0))
    skip = set(q.get("skip_outliers", []))
    out: list[Check] = []
    for ind in cfg.indicators:
        s = store.series(cfg.iso2, ind.id)
        if s.empty:
            out.append(Check("staleness", ind.id, "fail", "sin datos en el almacén"))
            continue
        out.append(check_staleness(ind, s, max_lag, today))
        out.append(check_gaps(ind, s))
        recent = {"M": 12, "Q": 4, "A": 2}[ind.freq]
        if ind.id not in skip:
            out.extend(check_outliers(ind, s, z_lim, recent))
    for spec in q.get("cross_checks", []):
        out.append(check_cross(spec, store, cfg.iso2))
    return out


def save_report(cfg: CountryConfig, checks: list[Check], today: date | None = None) -> str:
    today = today or date.today()
    d = DATA_DIR / "quality"
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{cfg.iso2}_{today.isoformat()}.json"
    summary = {s: sum(c.status == s for c in checks) for s in ("ok", "warn", "fail")}
    path.write_text(json.dumps({"country": cfg.iso2, "date": today.isoformat(), "summary": summary,
                                "checks": [asdict(c) for c in checks]}, ensure_ascii=False, indent=2))
    return str(path)
