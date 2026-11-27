"""Tasa neutral real (r*) a la Holston-Laubach-Williams (2017), adaptada a economía pequeña y abierta.

Ecuaciones (frecuencia trimestral; y en 100·log; π y r en % anualizado):

    IS:       ỹ_t = a1 ỹ_{t-1} + a2 ỹ_{t-2} + (a_r/2) Σ_{j=1,2} (r_{t-j} − r*_{t-j}) + ε_ỹ
    Phillips: π_t = b_π π_{t-1} + (1−b_π) π̄_{t-2,4} + b_y ỹ_{t-1} + b_e Δe_{t-1} + ε_π
    r*_t = 4 g_t + z_t           (g: crecimiento tendencial trimestral; z: otros determinantes)
    y*_t = y*_{t-1} + g_{t-1} + ε_y*,   g_t = g_{t-1} + ε_g,   z_t = z_{t-1} + ε_z
    ỹ_t = y_t − y*_t

Diferencias respecto de HLW (EE.UU.):
- Tasa real ex ante r_t = TPM − expectativa de inflación a 11 meses (EEE), no un pronóstico AR(3).
- Curva de Phillips con depreciación nominal rezagada (Δe = variación % trimestral anualizada del CLP/USD),
  canal de traspaso relevante en una economía pequeña y abierta.
- Inflación: IPC sin volátiles desestacionalizado (STL), variación trimestral anualizada.
- Episodio COVID (por defecto 2020Q2–2021Q4) enmascarado: las ecuaciones de medida no se usan en esos
  trimestres y el filtro propaga los estados (HLW 2023 usan un índice de restricciones; aquí no existe uno
  comparable para Chile).

Razones señal-ruido: HLW las fijan con el estimador mediana-insesgado de Stock y Watson (1998) en etapas.
Aquí se tratan como SUPUESTOS explícitos (config `analysis.rstar.lambda_g/lambda_z`) y se reporta la
sensibilidad de r* a una grilla de valores alrededor del supuesto, además de la incertidumbre de filtrado.

    λ_g = σ_g / σ_y*          λ_z = |a_r| σ_z / (√2 σ_ỹ)

Identificación: con datos chilenos la máxima verosimilitud lleva a_r a ~0 (la IS no identifica el efecto
de la tasa real) y z deriva sin ancla — el problema de identificación débil documentado por Buncic (2022)
para HLW. Por eso se estima la MODA POSTERIOR con priors gaussianos explícitos sobre los parámetros
(config `analysis.rstar.priors`, formato {param: [media, desv]}), como en las variantes bayesianas de HLW.
Sin priors (`priors={}`) se obtiene la máxima verosimilitud.

Se reportan r* filtrado (unilateral, lo que se habría estimado en tiempo real) y suavizado.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from .kalman import kalman_filter

PARAMS = ["a1", "a2", "a_r", "b_pi", "b_y", "b_e", "s_ytilde", "s_pi", "s_ystar"]
# Restricciones a la HLW: a_r ≤ −0,0025 (aquí en % anualizado: a_r ≤ −0,01), b_y ≥ 0,025; a1+a2 < 1.
BOUNDS = {"a1": (0.0, 1.6), "a2": (-0.8, 0.8), "a_r": (-0.5, -0.01), "b_pi": (0.0, 1.0),
          "b_y": (0.025, 1.0), "b_e": (0.0, 0.2), "s_ytilde": (0.05, 3.0), "s_pi": (0.1, 5.0),
          "s_ystar": (0.05, 2.0)}


@dataclass
class HLWData:
    y: pd.Series        # 100·log PIB s.a.
    pi: pd.Series       # inflación trimestral anualizada (s.a.)
    r: pd.Series        # tasa real ex ante (% anual)
    de: pd.Series       # depreciación trimestral anualizada (%)
    mask: list[str] = field(default_factory=list)  # trimestres sin observación (p. ej. COVID)


@dataclass
class HLWResult:
    params: dict
    lambda_g: float
    lambda_z: float
    loglike: float
    sample: str
    rstar_filtered: pd.Series
    rstar_filtered_se: pd.Series
    rstar_smoothed: pd.Series
    rstar_smoothed_se: pd.Series
    g_annual_smoothed: pd.Series
    z_smoothed: pd.Series
    gap_smoothed: pd.Series
    gap_filtered: pd.Series
    potential_growth_filtered: pd.Series


def _build(theta: dict, lam_g: float, lam_z: float, D: dict, z_rho: float = 1.0):
    a1, a2, ar, bpi, by, be = (theta[k] for k in ("a1", "a2", "a_r", "b_pi", "b_y", "b_e"))
    s_yt, s_pi, s_ys = theta["s_ytilde"], theta["s_pi"], theta["s_ystar"]
    s_g = lam_g * s_ys
    s_z = lam_z * np.sqrt(2) * s_yt / abs(ar)
    # estado: [y*_t, y*_{t-1}, y*_{t-2}, g_t, g_{t-1}, g_{t-2}, z_t, z_{t-1}, z_{t-2}]
    F = np.zeros((9, 9))
    F[0, 0], F[0, 3] = 1.0, 1.0            # y*_t = y*_{t-1} + g_{t-1}  (g_{t-1} es la posición 3 de x_{t-1})
    F[1, 0] = F[2, 1] = 1.0
    F[3, 3] = 1.0
    F[4, 3] = F[5, 4] = 1.0
    F[6, 6] = z_rho                        # z_rho<1: z revierte a 0 (anclaje de economía abierta)
    F[7, 6] = F[8, 7] = 1.0
    Q = np.zeros((9, 9))
    Q[0, 0], Q[3, 3], Q[6, 6] = s_ys ** 2, s_g ** 2, s_z ** 2
    H = np.zeros((2, 9))
    H[0, 0], H[0, 1], H[0, 2] = 1.0, -a1, -a2
    H[0, 4] = H[0, 5] = -(ar / 2) * 4
    H[0, 7] = H[0, 8] = -(ar / 2)
    H[1, 1] = -by
    d = np.column_stack([
        a1 * D["y1"] + a2 * D["y2"] + (ar / 2) * (D["r1"] + D["r2"]),
        bpi * D["pi1"] + (1 - bpi) * D["pi234"] + by * D["y1"] + be * D["de1"],
    ])
    R = np.diag([s_yt ** 2, s_pi ** 2])
    return F, H, Q, R, d


def _prep(data: HLWData, start: str, end: str | None):
    df = pd.concat({"y": data.y, "pi": data.pi, "r": data.r, "de": data.de}, axis=1).sort_index()
    D = pd.DataFrame({
        "y": df["y"], "pi": df["pi"],
        "y1": df["y"].shift(1), "y2": df["y"].shift(2),
        "r1": df["r"].shift(1), "r2": df["r"].shift(2),
        "pi1": df["pi"].shift(1),
        "pi234": (df["pi"].shift(2) + df["pi"].shift(3) + df["pi"].shift(4)) / 3,
        "de1": df["de"].shift(1),
    }).loc[start:end]
    D = D.dropna(subset=["y1", "y2", "r1", "r2", "pi1", "pi234", "de1"])
    obs = D[["y", "pi"]].copy()
    for q in data.mask:
        if q in obs.index:
            obs.loc[q] = np.nan
    return D, obs


def _init(D: pd.DataFrame, theta: dict):
    """Estado inicial desde una tendencia lineal de los primeros 12 trimestres; varianza amplia."""
    y0 = D["y1"].iloc[:12].to_numpy()
    slope = np.polyfit(np.arange(len(y0)), y0, 1)[0]
    ys1 = D["y1"].iloc[0]
    x0 = np.array([ys1 + slope, ys1, ys1 - slope, slope, slope, slope, 0.0, 0.0, 0.0])
    P0 = np.diag([4.0, 4.0, 4.0, 0.25 ** 2, 0.25 ** 2, 0.25 ** 2, 2.0 ** 2, 2.0 ** 2, 2.0 ** 2])
    return x0, P0


def _arr(D):
    return {k: D[k].to_numpy() for k in D.columns}


def estimate_hlw(data: HLWData, lambda_g: float, lambda_z: float, start: str = "2002Q1",
                 end: str | None = None, priors: dict | None = None, z_rho: float = 1.0) -> HLWResult:
    priors = priors or {}
    D, obs = _prep(data, start, end)
    Da, Y = _arr(D), obs.to_numpy()
    theta0 = {"a1": 1.0, "a2": -0.2, "a_r": -0.1, "b_pi": 0.6, "b_y": 0.1, "b_e": 0.02,
              "s_ytilde": 0.5, "s_pi": 1.5, "s_ystar": 0.4} | {k: float(m) for k, (m, _) in priors.items()}

    def nll(v):
        th = dict(zip(PARAMS, v))
        if th["a1"] + th["a2"] >= 0.98:
            return 1e10
        F, H, Q, R, d = _build(th, lambda_g, lambda_z, Da, z_rho)
        x0, P0 = _init(D, th)
        ll = kalman_filter(Y, F, H, Q, R, x0, P0, d=d).loglike
        lp = sum(-0.5 * ((th[k] - m) / sd) ** 2 for k, (m, sd) in priors.items())
        return -(ll + lp) if np.isfinite(ll) else 1e10

    best = None
    for jitter in (0.0, 0.15):
        v0 = np.array([theta0[k] for k in PARAMS]) * (1 + jitter)
        v0 = np.clip(v0, [BOUNDS[k][0] for k in PARAMS], [BOUNDS[k][1] for k in PARAMS])
        res = minimize(nll, v0, method="L-BFGS-B", bounds=[BOUNDS[k] for k in PARAMS])
        if best is None or res.fun < best.fun:
            best = res
    th = dict(zip(PARAMS, best.x))
    F, H, Q, R, d = _build(th, lambda_g, lambda_z, Da, z_rho)
    x0, P0 = _init(D, th)
    loglike = kalman_filter(Y, F, H, Q, R, x0, P0, d=d).loglike
    x0, P0 = _init(D, th)
    out = kalman_filter(Y, F, H, Q, R, x0, P0, d=d, smooth=True)
    idx = D.index
    w = np.zeros(9)
    w[3], w[6] = 4.0, 1.0                                  # r* = 4g + z
    se = lambda P: np.sqrt(np.einsum("i,tij,j->t", w, P, w))  # noqa: E731
    return HLWResult(
        params={k: float(v) for k, v in th.items()} | {"s_g": float(lambda_g * th["s_ystar"]),
                                                       "s_z": float(lambda_z * np.sqrt(2) * th["s_ytilde"] / abs(th["a_r"]))},
        lambda_g=lambda_g, lambda_z=lambda_z, loglike=float(loglike),
        sample=f"{idx[0]}–{idx[-1]}",
        rstar_filtered=pd.Series(out.x_filt @ w, idx, name="rstar_filtered"),
        rstar_filtered_se=pd.Series(se(out.P_filt), idx),
        rstar_smoothed=pd.Series(out.x_smooth @ w, idx, name="rstar_smoothed"),
        rstar_smoothed_se=pd.Series(se(out.P_smooth), idx),
        g_annual_smoothed=pd.Series(4 * out.x_smooth[:, 3], idx),
        z_smoothed=pd.Series(out.x_smooth[:, 6], idx),
        gap_smoothed=pd.Series(D["y"].to_numpy() - out.x_smooth[:, 0], idx),
        gap_filtered=pd.Series(D["y"].to_numpy() - out.x_filt[:, 0], idx),
        potential_growth_filtered=pd.Series(4 * out.x_filt[:, 3], idx),
    )


def hlw_grid(data: HLWData, lambda_g: float, lambda_z: float, factors=(0.5, 1.0, 2.0),
             start: str = "2002Q1", priors: dict | None = None,
             z_rho: float = 1.0) -> tuple[HLWResult, pd.DataFrame]:
    """Estimación base y sensibilidad de r* (último trimestre) a λ_g, λ_z multiplicados por `factors`."""
    base = estimate_hlw(data, lambda_g, lambda_z, start, priors=priors, z_rho=z_rho)
    rows = []
    for fg in factors:
        for fz in factors:
            r = base if (fg == 1.0 and fz == 1.0) else estimate_hlw(data, lambda_g * fg, lambda_z * fz, start,
                                                                                 priors=priors, z_rho=z_rho)
            rows.append({"lambda_g": lambda_g * fg, "lambda_z": lambda_z * fz, "loglike": r.loglike,
                         "rstar_filtered_last": float(r.rstar_filtered.iloc[-1]),
                         "rstar_smoothed_last": float(r.rstar_smoothed.iloc[-1])})
    return base, pd.DataFrame(rows)
