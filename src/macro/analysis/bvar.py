"""BVAR de estado estacionario (Villani, 2009, JAE) para proyecciones con fan charts.

    y_t − μ = Σ_{l=1..p} Π_l (y_{t−l} − μ) + ε_t,     ε_t ~ N(0, Σ)

Variables estacionarias (tasas trimestrales anualizadas y niveles de tasas de interés). Priors:
- Π: Minnesota independiente (Litterman, 1986): media δ_i en el primer rezago propio, 0 en el resto;
  desviación λ1/l^λ3 (propios) y λ1·λ2·σ_i/(σ_j·l^λ3) (cruzados).
- μ: normal con media y desviación EXPLÍCITAS (config `analysis.bvar.steady_state`): aquí entra el juicio
  sobre el largo plazo (meta de inflación, crecimiento tendencial, tasa neutral), como hacen el Riksbank o
  Norges Bank con este modelo.
- Σ: prior difuso de Jeffreys.

Muestreo de Gibbs en tres bloques (Π | μ,Σ; Σ | Π,μ; μ | Π,Σ). Se descartan las extracciones con raíces
no estacionarias. Los trimestres de `exclude` (COVID) no entran como ecuaciones, pero sí como rezagos.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.stats import invwishart


@dataclass
class BVARResult:
    variables: list[str]
    lags: int
    draws_Pi: np.ndarray     # (D, n*p, n)
    draws_Sigma: np.ndarray  # (D, n, n)
    draws_mu: np.ndarray     # (D, n)
    sample: str
    last_obs: pd.DataFrame   # últimos `lags` datos (más reciente al final)
    acceptance: float        # fracción de extracciones estacionarias
    hyper: dict


def _stationary(Pi: np.ndarray, n: int, p: int) -> bool:
    C = np.zeros((n * p, n * p))
    C[:n, :] = Pi.T
    C[n:, :-n] = np.eye(n * (p - 1))
    return np.max(np.abs(np.linalg.eigvals(C))) < 0.999


def estimate_bvar(data: pd.DataFrame, steady_state: dict, lags: int = 4, delta: dict | None = None,
                  lambda1: float = 0.2, lambda2: float = 0.5, lambda3: float = 1.0,
                  exclude: list[str] | None = None, n_iter: int = 6000, burn: int = 2000, thin: int = 2,
                  seed: int = 0) -> BVARResult:
    """data: DataFrame trimestral (PeriodIndex) de variables estacionarias.
    steady_state: {var: [media, desv]} prior de μ. delta: {var: media del primer rezago propio}."""
    rng = np.random.default_rng(seed)
    df = data.dropna()
    names = list(df.columns)
    n, p = len(names), lags
    Yall = df.to_numpy()
    idx = df.index[p:]
    keep = ~idx.isin(pd.PeriodIndex(exclude or [], freq="Q"))
    Y = Yall[p:][keep]
    Xlags = np.stack([Yall[p - l - 1:len(Yall) - l - 1] for l in range(p)], axis=1)[keep]  # (T, p, n)
    T = Y.shape[0]

    # escala: desviación residual de AR(4) univariados
    sig = np.zeros(n)
    for i in range(n):
        yi = Yall[p:, i]
        Xi = np.column_stack([Yall[p - l - 1:len(Yall) - l - 1, i] for l in range(p)] + [np.ones(len(yi))])
        b = np.linalg.lstsq(Xi, yi, rcond=None)[0]
        sig[i] = np.std(yi - Xi @ b)

    delta = delta or {}
    k = n * p
    m0 = np.zeros((k, n))
    v0 = np.zeros((k, n))
    for l in range(p):
        for j in range(n):          # regresor: variable j en el rezago l+1
            for i in range(n):      # ecuación i
                r = l * n + j
                if i == j:
                    v0[r, i] = (lambda1 / (l + 1) ** lambda3) ** 2
                    if l == 0:
                        m0[r, i] = delta.get(names[i], 0.0)
                else:
                    v0[r, i] = (lambda1 * lambda2 * sig[i] / (sig[j] * (l + 1) ** lambda3)) ** 2
    prior_prec = np.diag(1 / v0.T.ravel())          # vec por ecuación: [eq0 coefs..., eq1 coefs...]
    prior_mean = m0.T.ravel()
    mu0 = np.array([steady_state[v][0] for v in names])
    Om0_inv = np.diag([1 / steady_state[v][1] ** 2 for v in names])

    mu = mu0.copy()
    Sigma = np.diag(sig ** 2)
    Pi = m0.copy()
    keep_Pi, keep_S, keep_mu = [], [], []
    accepted = total = 0
    for it in range(n_iter):
        # 1) Π | μ, Σ  (regresión SUR con regresores comunes y prior normal independiente)
        Z = Y - mu
        X = (Xlags - mu).reshape(T, k)
        Si = np.linalg.inv(Sigma)
        XtX = X.T @ X
        prec = prior_prec + np.kron(Si, XtX)
        rhs = prior_prec @ prior_mean + (X.T @ Z @ Si).T.ravel()
        L = np.linalg.cholesky(prec)
        mean = np.linalg.solve(L.T, np.linalg.solve(L, rhs))
        cand = (mean + np.linalg.solve(L.T, rng.standard_normal(k * n))).reshape(n, k).T
        total += 1
        if _stationary(cand, n, p):
            Pi = cand
            accepted += 1
        # 2) Σ | Π, μ
        E = Z - X @ Pi
        Sigma = invwishart.rvs(df=T, scale=E.T @ E, random_state=rng)
        # 3) μ | Π, Σ :  y_t − Σ Π_l' y_{t−l} = (I − Σ Π_l') μ + ε_t
        Pl = [Pi[l * n:(l + 1) * n].T for l in range(p)]   # Π_l como (n, n): y_t = Σ Π_l y_{t-l}
        W = Y - sum(Xlags[:, l, :] @ Pl[l].T for l in range(p))
        A = np.eye(n) - sum(Pl)
        Si = np.linalg.inv(Sigma)
        prec_mu = Om0_inv + T * A.T @ Si @ A
        rhs_mu = Om0_inv @ mu0 + A.T @ Si @ W.sum(axis=0)
        Lm = np.linalg.cholesky(prec_mu)
        mu = np.linalg.solve(Lm.T, np.linalg.solve(Lm, rhs_mu)) + np.linalg.solve(Lm.T, rng.standard_normal(n))
        if it >= burn and (it - burn) % thin == 0:
            keep_Pi.append(Pi.copy())
            keep_S.append(Sigma.copy())
            keep_mu.append(mu.copy())
    return BVARResult(names, p, np.array(keep_Pi), np.array(keep_S), np.array(keep_mu),
                      f"{df.index[p]}–{df.index[-1]}", df.iloc[-p:], accepted / total,
                      {"lambda1": lambda1, "lambda2": lambda2, "lambda3": lambda3, "delta": delta,
                       "steady_state": steady_state, "excluded": exclude or []})


def simulate(res: BVARResult, horizon: int = 12, seed: int = 1) -> np.ndarray:
    """Trayectorias simuladas (D, horizon, n) integrando incertidumbre de parámetros y shocks."""
    rng = np.random.default_rng(seed)
    D = res.draws_Pi.shape[0]
    n, p = len(res.variables), res.lags
    out = np.zeros((D, horizon, n))
    hist0 = res.last_obs.to_numpy()[::-1]
    for d in range(D):
        Pi, mu = res.draws_Pi[d], res.draws_mu[d]
        Ls = np.linalg.cholesky(res.draws_Sigma[d])
        hist = hist0 - mu
        for h in range(horizon):
            y = hist[:p].ravel() @ Pi + Ls @ rng.standard_normal(n)
            out[d, h] = y + mu
            hist = np.vstack([y, hist[:-1]])
    return out


def fan(paths: np.ndarray, variables: list[str], history: pd.DataFrame, transforms: dict,
        quantiles=(0.05, 0.16, 0.5, 0.84, 0.95)) -> dict[str, pd.DataFrame]:
    """transforms: {nombre: (variable, tipo)}; tipo "yoy_from_qoq_saar" convierte tasas trimestrales
    anualizadas en variación a/a usando la historia; "level" deja la variable tal cual."""
    h = paths.shape[1]
    fidx = pd.period_range(history.index[-1] + 1, periods=h, freq="Q")
    vi = {v: k for k, v in enumerate(variables)}
    out = {}
    for name, (var, kind) in transforms.items():
        arr = paths[:, :, vi[var]]
        if kind == "yoy_from_qoq_saar":
            prev = np.tile(history[var].to_numpy()[-3:], (arr.shape[0], 1))
            full = np.concatenate([prev, arr], axis=1) / 400        # log-diferencias trimestrales
            arr = (np.exp(np.lib.stride_tricks.sliding_window_view(full, 4, axis=1).sum(axis=2)) - 1) * 100
        out[name] = pd.DataFrame(np.quantile(arr, quantiles, axis=0).T, index=fidx,
                                 columns=[f"q{int(q * 100):02d}" for q in quantiles])
    return out
