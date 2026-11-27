"""Nowcast del PIB con un modelo de factores dinámicos de frecuencia mixta (mensual/trimestral).

Implementación: `statsmodels.tsa.statespace.dynamic_factor_mq.DynamicFactorMQ` (Bańbura y Modugno, 2014;
agregación trimestral de Mariano y Murasawa, 2011), estimado por EM. Dos bloques de factores con dinámica VAR(2) cada uno —"real" (actividad y mercado
laboral) y "financiero/externo" (cobre, bolsa, tipo de cambio)— y componentes idiosincráticos AR(1).
El PIB carga en ambos bloques. Con un único factor global, el factor captura el ciclo financiero y el PIB
apenas carga en él (se comprobó: carga ≈ −0,07), por eso se usan bloques como en Bańbura y Modugno (2014).

Variables mensuales transformadas a crecimiento (100·Δlog) o diferencias; el PIB entra como crecimiento
trimestral s.a. (100·Δlog). El episodio COVID se enmascara (NaN) para que no domine la estimación por EM.

Evaluación: pseudo fuera de muestra con datos de la vintage actual (no tiempo real: ignora revisiones y
rezagos de publicación). Para cada trimestre evaluado se recorta la muestra al último mes del trimestre y
se oculta su PIB; se compara con un AR(1) del crecimiento del PIB.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass

import numpy as np
import pandas as pd
from statsmodels.tsa.ar_model import AutoReg
from statsmodels.tsa.statespace.dynamic_factor_mq import DynamicFactorMQ


@dataclass
class Nowcast:
    target_quarter: str
    gdp_qoq: float               # % t/t s.a. (no anualizado)
    gdp_qoq_ar1: float
    band68: tuple[float, float]  # banda del modelo (incertidumbre de estado), no incluye la de parámetros
    band90: tuple[float, float]
    monthly_info: dict           # último mes con dato por serie
    evaluation: pd.DataFrame     # trimestre, actual, dfm, ar1
    rmse_dfm: float
    rmse_ar1: float
    loadings: dict


def _fit(monthly: pd.DataFrame, quarterly: pd.DataFrame, blocks: dict[str, list[str]]):
    factors = {c: blocks[c] for c in monthly.columns} | {c: sorted({b for v in blocks.values() for b in v})
                                                          for c in quarterly.columns}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        mod = DynamicFactorMQ(monthly, endog_quarterly=quarterly, factors=factors,
                              factor_orders={b: 2 for b in factors[quarterly.columns[0]]}, idiosyncratic_ar1=True)
        return mod.fit(disp=False, maxiter=300, tolerance=1e-6)


def _predict_quarter(res, quarterly_name: str, quarter: pd.Period, bands: bool = False):
    """El crecimiento trimestral se lee en el último mes del trimestre (el panel ya llega hasta ese mes)."""
    end_month = quarter.asfreq("M", how="end")
    pr = res.get_prediction(start=end_month, end=end_month)
    mean = float(pr.predicted_mean.loc[end_month, quarterly_name])
    if not bands:
        return mean
    out = [mean]
    for alpha in (0.32, 0.10):
        ci = pr.conf_int(alpha=alpha)
        out.append((float(ci[f"lower {quarterly_name}"].iloc[0]), float(ci[f"upper {quarterly_name}"].iloc[0])))
    return tuple(out)


def _ar1(gdp: pd.Series, quarter: pd.Period) -> float:
    s = gdp.loc[: quarter - 1].dropna()
    r = AutoReg(s.to_numpy(), lags=1, trend="c").fit()
    steps = int((quarter - s.index[-1]).n)
    return float(r.predict(start=len(s), end=len(s) + steps - 1)[-1])


def run_nowcast(monthly: pd.DataFrame, gdp_qoq: pd.Series, blocks: dict[str, list[str]], mask_months: list[str],
                mask_quarters: list[str], target: pd.Period | None = None, n_eval: int = 8) -> Nowcast:
    """monthly: DataFrame mensual (PeriodIndex M) ya transformado; gdp_qoq: Serie trimestral (% t/t).
    blocks: {variable mensual: [bloques de factores]}."""
    m = monthly.copy()
    m.loc[m.index.isin(pd.PeriodIndex(mask_months, freq="M"))] = np.nan
    q = gdp_qoq.rename("gdp").to_frame()
    q.loc[q.index.isin(pd.PeriodIndex(mask_quarters, freq="Q"))] = np.nan
    last_gdp = gdp_qoq.dropna().index[-1]
    target = target or last_gdp + 1
    # extender el panel mensual hasta el fin del trimestre objetivo (los NaN los rellena el filtro)
    end = target.asfreq("M", how="end")
    m = m.reindex(pd.period_range(m.index[0], max(end, m.index[-1]), freq="M"))
    q = q.reindex(pd.period_range(q.index[0], target, freq="Q"))
    res = _fit(m, q, blocks)
    now, b68, b90 = _predict_quarter(res, "gdp", target, bands=True)
    loadings = {}
    for key, val in res.params.filter(like="loading.").items():
        loadings[key.removeprefix("loading.")] = round(float(val), 3)

    rows = []
    for k in range(n_eval, 0, -1):
        tq = last_gdp - k + 1
        mm = m.loc[: tq.asfreq("M", how="end")]
        qq = q.loc[:tq].copy()
        qq.loc[tq] = np.nan
        try:
            r = _fit(mm, qq, blocks)
            rows.append({"quarter": str(tq), "actual": float(gdp_qoq.loc[tq]),
                         "dfm": _predict_quarter(r, "gdp", tq), "ar1": _ar1(gdp_qoq, tq)})
        except Exception as e:  # noqa: BLE001 — una falla de EM en un recorte no invalida el resto
            rows.append({"quarter": str(tq), "actual": float(gdp_qoq.loc[tq]), "dfm": np.nan,
                         "ar1": _ar1(gdp_qoq, tq), "error": str(e)[:80]})
    ev = pd.DataFrame(rows)
    rm = lambda c: float(np.sqrt(np.nanmean((ev[c] - ev["actual"]) ** 2)))  # noqa: E731
    info = {c: str(monthly[c].dropna().index[-1]) for c in monthly.columns}
    return Nowcast(str(target), now, _ar1(gdp_qoq, target), b68, b90, info, ev, rm("dfm"), rm("ar1"), loadings)
