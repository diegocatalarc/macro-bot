"""Política monetaria: tasa real, reglas de Taylor (calibradas) y función de reacción estimada."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import statsmodels.api as sm


@dataclass
class TaylorParams:
    r_star: float        # tasa neutral real (%)
    pi_star: float       # meta de inflación (%)
    a_pi: float = 0.5    # peso de la desviación de inflación
    a_y: float = 0.5     # peso de la brecha
    rho: float = 0.85    # inercia (variante con suavizamiento)


def taylor_rules(infl: pd.Series, gap: pd.Series, tpm: pd.Series, p: TaylorParams) -> pd.DataFrame:
    """Taylor (1993), variante con mayor peso en brecha (1999) y variante inercial.

    La inercial usa la TPM efectiva rezagada: i_t = ρ i_{t-1} + (1-ρ) i*_t.
    """
    base = p.r_star + infl
    df = pd.DataFrame({
        "tpm": tpm,
        "taylor_1993": base + p.a_pi * (infl - p.pi_star) + p.a_y * gap,
        "taylor_1999": base + p.a_pi * (infl - p.pi_star) + 1.0 * gap,
    })
    df["taylor_inertial"] = p.rho * tpm.shift(1) + (1 - p.rho) * df["taylor_1993"]
    df["neutral_nominal"] = p.r_star + p.pi_star
    return df.dropna(subset=["taylor_1993"])


@dataclass
class ReactionFunction:
    sample: str
    nobs: int
    rho: float
    beta_pi: float      # coeficiente de largo plazo sobre inflación (principio de Taylor: >1)
    beta_y: float       # coeficiente de largo plazo sobre la brecha
    implied_neutral: float  # constante de largo plazo: r* + (1-β_π)π* → tasa con π=π*, brecha=0
    r2: float
    fitted: pd.Series
    se: dict


def estimate_reaction(tpm: pd.Series, infl: pd.Series, gap: pd.Series, start: str, end: str,
                      pi_star: float) -> ReactionFunction:
    """i_t = c + ρ i_{t-1} + (1-ρ)(β_π π_t + β_y x_t) + ε  — estimado por OLS en forma reducida."""
    d = pd.concat({"i": tpm, "i_l": tpm.shift(1), "pi": infl, "x": gap}, axis=1).loc[start:end].dropna()
    res = sm.OLS(d["i"], sm.add_constant(d[["i_l", "pi", "x"]])).fit(cov_type="HAC", cov_kwds={"maxlags": 4})
    c, rho, bpi, bx = res.params[["const", "i_l", "pi", "x"]]
    lr = 1 - rho
    beta_pi, beta_y = bpi / lr, bx / lr
    implied = c / lr + beta_pi * pi_star
    full = pd.concat({"i_l": tpm.shift(1), "pi": infl, "x": gap}, axis=1).dropna()
    fitted = res.predict(sm.add_constant(full[["i_l", "pi", "x"]]))
    return ReactionFunction(f"{d.index[0]}–{d.index[-1]}", int(res.nobs), float(rho), float(beta_pi),
                            float(beta_y), float(implied), float(res.rsquared), fitted.rename("reaction_fitted"),
                            {k: float(v) for k, v in res.bse.items()})
