"""Modelo semiestructural de proyección trimestral (QPM) para economía pequeña y abierta.

Estructura a la Berg, Karam y Laxton (2006, IMF WP/06/80), con expectativas consistentes con el modelo,
tendencias no observadas estimadas con el filtro de Kalman y la meta de inflación como ancla nominal.

Notación (trimestral): niveles en 100·log; tasas e inflación en % anualizado; z = −100·log(TCR BIS),
de modo que z sube con una depreciación real.

  Producto       y = ȳ + ŷ ;  ȳ_t = ȳ_{t-1} + g_t/4 + ε_ȳ ;  g_t = ρ_g g_{t-1} + (1−ρ_g) g_ss + ε_g
  Demanda (IS)   ŷ_t = b1 ŷ_{t-1} + b2 E_t ŷ_{t+1} − b3 [b4 r̂_t − (1−b4) ẑ_t] + ε_ŷ
  Phillips       π_t = a1 π_{t-1} + (1−a1) E_t π_{t+1} + a2 [a3 ŷ_t + (1−a3) ẑ_t] + ε_π   (π: IPC sin volátiles)
  Inflación a/a  π4_t = (π_t + π_{t-1} + π_{t-2} + π_{t-3})/4
  IPC general    πh_t = π_t + v_t ;  v_t = ρ_v v_{t-1} + ε_v   (componente volátil, transitorio)
                 πh4_t = π4_t + (v_t + v_{t-1} + v_{t-2} + v_{t-3})/4
  Política       i_t = c1 i_{t-1} + (1−c1)[r̄_t + π* + c2 (E_t π4_{t+3} − π*) + c3 ŷ_t] + ε_i
  Tasa real      r_t = i_t − E_t π_{t+1} ;  r̂ = r − r̄ ;  r̄_t = ρ_r r̄_{t-1} + (1−ρ_r) r_ss + ε_r̄
  Tipo de cambio z = z̄ + ẑ ;  z̄_t = z̄_{t-1} + Δz̄_t/4 + ε_z̄ ;  Δz̄_t = ρ_dz Δz̄_{t-1} + (1−ρ_dz) dz_ss + ε_Δz̄
  UIP real       z_t = (1−e1) E_t z_{t+1} + e1 (z_{t-1} + Δz̄_t/2) − (r̂_t − r̂w_t + Δz̄_t)/4 + ε_z
                 (premio por riesgo de tendencia implícito: prem̄ = r̄ − r̄w − Δz̄, como en BKL)
  Tasa externa   rw = r̄w + r̂w ;  r̄w_t = ρ_rw r̄w_{t-1} + (1−ρ_rw) rw_ss + ε_r̄w ;  r̂w_t = ρ_rwg r̂w_{t-1} + ε_r̂w

Observables: PIB s.a. (y), IPC sin volátiles a/a (π4), IPC general a/a (πh4), TPM (i), z, tasa real externa
ex post (Fed funds − IPC EE.UU. a/a, con error de medida) y la expectativa EEE a 11 meses ≈ E_t πh4_{t+3}
(con error de medida). La política reacciona a la inflación subyacente esperada: el componente volátil es
transitorio y separarlo evita que su ruido se propague como si fuera persistente.

Parámetros estructurales: CALIBRADOS (config `analysis.qpm.params`), salvo los estados estacionarios
r_ss y g_ss, que se estiman (config `analysis.qpm.param_priors`) para que la tasa neutral y el crecimiento
tendencial no queden fijados por supuesto. Desviaciones de los shocks: moda posterior con priors gaussianos
(config `analysis.qpm.shock_priors`). Las constantes se modelan con un estado `const`≡1.

Solución: x_t = P x_{t-1} + S ε_t, con P la raíz estable de A + B P + C P² = 0 (iteración de
Binder-Pesaran, 1995). Se verifica el residuo y que el radio espectral de P sea ≤ 1.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from .kalman import kalman_filter

VARS = ["const", "y", "ybar", "yhat", "g", "pi", "pi4", "pi_l1", "pi_l2", "pi_l3", "f1", "f2", "f3",
        "v", "v_l1", "v_l2", "v_l3", "pih4",
        "i", "r", "rbar", "rgap", "z", "zbar", "zgap", "dzbar", "rw", "rwbar", "rwgap"]
SHOCKS = ["e_ybar", "e_g", "e_yhat", "e_pi", "e_v", "e_i", "e_rbar", "e_z", "e_zbar", "e_dz", "e_rwbar", "e_rwgap"]
OBS = ["y", "pi4", "pih4", "i", "z", "rw", "exp11"]
NONSTATIONARY = {"y", "ybar", "z", "zbar"}

DEFAULT_PARAMS = {
    "b1": 0.75, "b2": 0.10, "b3": 0.12, "b4": 0.65,
    "a1": 0.60, "a2": 0.12, "a3": 0.75,
    "c1": 0.70, "c2": 2.00, "c3": 0.50,
    "e1": 0.30, "rho_v": 0.30,
    "rho_g": 0.95, "g_ss": 2.0,
    "rho_r": 0.95, "r_ss": 1.0,
    "rho_dz": 0.80, "dz_ss": 0.0,
    "rho_rw": 0.95, "rw_ss": 0.5, "rho_rwg": 0.80,
    "pi_star": 3.0,
}


def _equations(p: dict) -> list[tuple[dict, dict]]:
    """Cada ecuación: ({(var, lag): coef}, {shock: coef}) con lag ∈ {-1, 0, 1}; Σ coef·x = Σ coef·ε."""
    rmci = lambda w: {("rgap", 0): w * p["b4"], ("zgap", 0): -w * (1 - p["b4"])}  # noqa: E731
    e = []
    e.append(({("const", 0): 1, ("const", -1): -1}, {}))
    e.append(({("y", 0): 1, ("ybar", 0): -1, ("yhat", 0): -1}, {}))
    e.append(({("ybar", 0): 1, ("ybar", -1): -1, ("g", 0): -0.25}, {"e_ybar": 1}))
    e.append(({("g", 0): 1, ("g", -1): -p["rho_g"], ("const", 0): -(1 - p["rho_g"]) * p["g_ss"]}, {"e_g": 1}))
    is_ = {("yhat", 0): 1, ("yhat", -1): -p["b1"], ("yhat", 1): -p["b2"]}
    for k, v in rmci(p["b3"]).items():
        is_[k] = is_.get(k, 0) + v
    e.append((is_, {"e_yhat": 1}))
    e.append(({("pi", 0): 1, ("pi", -1): -p["a1"], ("pi", 1): -(1 - p["a1"]),
               ("yhat", 0): -p["a2"] * p["a3"], ("zgap", 0): -p["a2"] * (1 - p["a3"])}, {"e_pi": 1}))
    e.append(({("pi4", 0): 1, ("pi", 0): -0.25, ("pi_l1", 0): -0.25, ("pi_l2", 0): -0.25, ("pi_l3", 0): -0.25}, {}))
    e.append(({("pi_l1", 0): 1, ("pi", -1): -1}, {}))
    e.append(({("pi_l2", 0): 1, ("pi_l1", -1): -1}, {}))
    e.append(({("pi_l3", 0): 1, ("pi_l2", -1): -1}, {}))
    e.append(({("v", 0): 1, ("v", -1): -p["rho_v"]}, {"e_v": 1}))
    e.append(({("v_l1", 0): 1, ("v", -1): -1}, {}))
    e.append(({("v_l2", 0): 1, ("v_l1", -1): -1}, {}))
    e.append(({("v_l3", 0): 1, ("v_l2", -1): -1}, {}))
    e.append(({("pih4", 0): 1, ("pi4", 0): -1, ("v", 0): -0.25, ("v_l1", 0): -0.25, ("v_l2", 0): -0.25,
               ("v_l3", 0): -0.25}, {}))
    e.append(({("f1", 0): 1, ("pi", 1): -1}, {}))
    e.append(({("f2", 0): 1, ("f1", 1): -1}, {}))
    e.append(({("f3", 0): 1, ("f2", 1): -1}, {}))
    w = 1 - p["c1"]
    e.append(({("i", 0): 1, ("i", -1): -p["c1"], ("rbar", 0): -w,
               ("const", 0): -w * (1 - p["c2"]) * p["pi_star"],
               ("pi", 0): -w * p["c2"] / 4, ("f1", 0): -w * p["c2"] / 4, ("f2", 0): -w * p["c2"] / 4,
               ("f3", 0): -w * p["c2"] / 4, ("yhat", 0): -w * p["c3"]}, {"e_i": 1}))
    e.append(({("r", 0): 1, ("i", 0): -1, ("f1", 0): 1}, {}))
    e.append(({("rgap", 0): 1, ("r", 0): -1, ("rbar", 0): 1}, {}))
    e.append(({("rbar", 0): 1, ("rbar", -1): -p["rho_r"], ("const", 0): -(1 - p["rho_r"]) * p["r_ss"]}, {"e_rbar": 1}))
    e.append(({("z", 0): 1, ("zbar", 0): -1, ("zgap", 0): -1}, {}))
    e.append(({("zbar", 0): 1, ("zbar", -1): -1, ("dzbar", 0): -0.25}, {"e_zbar": 1}))
    e.append(({("dzbar", 0): 1, ("dzbar", -1): -p["rho_dz"], ("const", 0): -(1 - p["rho_dz"]) * p["dz_ss"]},
              {"e_dz": 1}))
    e.append(({("z", 0): 1, ("z", 1): -(1 - p["e1"]), ("z", -1): -p["e1"], ("dzbar", 0): -p["e1"] / 2 + 0.25,
               ("rgap", 0): 0.25, ("rwgap", 0): -0.25}, {"e_z": 1}))
    e.append(({("rw", 0): 1, ("rwbar", 0): -1, ("rwgap", 0): -1}, {}))
    e.append(({("rwbar", 0): 1, ("rwbar", -1): -p["rho_rw"], ("const", 0): -(1 - p["rho_rw"]) * p["rw_ss"]},
              {"e_rwbar": 1}))
    e.append(({("rwgap", 0): 1, ("rwgap", -1): -p["rho_rwg"]}, {"e_rwgap": 1}))
    return e


def solve(p: dict, tol: float = 1e-10, maxit: int = 20000) -> tuple[np.ndarray, np.ndarray]:
    """Devuelve (P, S) tales que x_t = P x_{t-1} + S ε_t."""
    n, m = len(VARS), len(SHOCKS)
    eqs = _equations(p)
    if len(eqs) != n:
        raise ValueError(f"{len(eqs)} ecuaciones para {n} variables")
    A, B, C, D = np.zeros((n, n)), np.zeros((n, n)), np.zeros((n, n)), np.zeros((n, m))
    vi, si = {v: k for k, v in enumerate(VARS)}, {s: k for k, s in enumerate(SHOCKS)}
    for r, (terms, shocks) in enumerate(eqs):
        for (v, lag), c in terms.items():
            {-1: A, 0: B, 1: C}[lag][r, vi[v]] += c
        for s, c in shocks.items():
            D[r, si[s]] -= c
    P = np.zeros((n, n))
    for _ in range(maxit):
        P_new = -np.linalg.solve(B + C @ P, A)
        if np.max(np.abs(P_new - P)) < tol:
            P = P_new
            break
        P = P_new
    else:
        raise RuntimeError("QPM: el algoritmo de solución no convergió")
    resid = np.max(np.abs(A + B @ P + C @ P @ P))
    if resid > 1e-6 or np.max(np.abs(np.linalg.eigvals(P))) > 1 + 1e-6:
        raise RuntimeError(f"QPM: solución inválida (residuo {resid:.1e})")
    S = -np.linalg.solve(B + C @ P, D)
    return P, S


@dataclass
class QPMResult:
    params: dict
    shock_sd: dict
    meas_sd: dict
    loglike: float
    sample: str
    smoothed: pd.DataFrame       # estados suavizados (VARS)
    smoothed_sd: pd.DataFrame
    filtered: pd.DataFrame
    P: np.ndarray
    S: np.ndarray
    x_last: np.ndarray
    P_last: np.ndarray


def _obs_matrix(meas: dict, p: dict):
    vi = {v: k for k, v in enumerate(VARS)}
    H = np.zeros((len(OBS), len(VARS)))
    for r, o in enumerate(OBS):
        if o == "exp11":  # E_t πh4_{t+3} = (π + f1 + f2 + f3)/4 + v_t (1+ρ+ρ²+ρ³)/4
            for v in ("pi", "f1", "f2", "f3"):
                H[r, vi[v]] = 0.25
            H[r, vi["v"]] = sum(p["rho_v"] ** k for k in range(4)) / 4
        else:
            H[r, vi[o]] = 1.0
    R = np.diag([meas.get(o, 0.0) ** 2 + 1e-8 for o in OBS])
    return H, R


def _initial_state(obs: pd.DataFrame, p: dict):
    vi = {v: k for k, v in enumerate(VARS)}
    x0 = np.zeros(len(VARS))
    P0 = np.eye(len(VARS)) * 4.0
    first = obs.bfill().iloc[0]
    x0[vi["const"]], P0[vi["const"], vi["const"]] = 1.0, 0.0
    for v in ("y", "ybar"):
        x0[vi[v]] = first["y"]
    for v in ("z", "zbar"):
        x0[vi[v]] = first["z"]
    for v in NONSTATIONARY:
        P0[vi[v], vi[v]] = 25.0
    x0[vi["g"]], x0[vi["rbar"]], x0[vi["rwbar"]] = p["g_ss"], p["r_ss"], p["rw_ss"]
    for v in ("pi", "pi4", "pi_l1", "pi_l2", "pi_l3", "f1", "f2", "f3", "pih4"):
        x0[vi[v]] = first["pi4"]
    x0[vi["i"]] = first["i"]
    return x0, P0


def estimate_qpm(obs: pd.DataFrame, params: dict | None = None, shock_priors: dict | None = None,
                 meas_priors: dict | None = None, param_priors: dict | None = None) -> QPMResult:
    """obs: DataFrame trimestral con columnas OBS (NaN permitidos).
    param_priors: {param: [media, desv]} para parámetros estimados (además de las desviaciones de shocks)."""
    p0 = DEFAULT_PARAMS | (params or {})
    param_priors = param_priors or {}
    est = list(param_priors)
    shock_priors = shock_priors or {}
    meas_priors = meas_priors or {"rw": [0.5, 0.2], "exp11": [0.3, 0.1]}
    names = SHOCKS + [f"m_{o}" for o in meas_priors]
    prior = {**{s: shock_priors.get(s, [0.5, 0.5]) for s in SHOCKS},
             **{f"m_{o}": v for o, v in meas_priors.items()}}
    Y = obs[OBS].to_numpy(dtype=float)
    ns = len(names)

    def unpack(v):
        sd = dict(zip(names, np.exp(v[:ns])))
        p = p0 | dict(zip(est, v[ns:]))
        return {s: sd[s] for s in SHOCKS}, {o: sd[f"m_{o}"] for o in meas_priors}, p

    def post(v, smooth=False):
        sh, me, p = unpack(v)
        P, S = solve(p)
        x0, P0 = _initial_state(obs, p)
        Q = S @ np.diag([sh[s] ** 2 for s in SHOCKS]) @ S.T
        H, R = _obs_matrix(me, p)
        out = kalman_filter(Y, P, H, Q, R, x0, P0, smooth=smooth)
        sd = np.exp(v[:ns])
        lp = sum(-0.5 * ((sd[k] - prior[n][0]) / prior[n][1]) ** 2 for k, n in enumerate(names))
        lp += sum(-0.5 * ((p[k] - m) / d) ** 2 for k, (m, d) in param_priors.items())
        return out, out.loglike, lp, P, S, p

    def neg(v):
        try:
            _, ll, lp, *_ = post(v)
        except RuntimeError:
            return 1e12
        return -(ll + lp) if np.isfinite(ll) else 1e12

    v0 = np.concatenate([np.log([max(prior[n][0], 0.02) for n in names]), [param_priors[k][0] for k in est]])
    bounds = [(np.log(0.005), np.log(10.0))] * ns + [(m - 4 * d, m + 4 * d) for m, d in param_priors.values()]
    res = minimize(neg, v0, method="L-BFGS-B", bounds=bounds, options={"maxiter": 500})
    out, ll, _, P, S, p = post(res.x, smooth=True)
    sh, me, _ = unpack(res.x)
    idx = obs.index
    sm = pd.DataFrame(out.x_smooth, index=idx, columns=VARS)
    smsd = pd.DataFrame(np.sqrt(np.maximum(np.einsum("tii->ti", out.P_smooth), 0)), index=idx, columns=VARS)
    filt = pd.DataFrame(out.x_filt, index=idx, columns=VARS)
    return QPMResult(p, sh, me, float(ll), f"{idx[0]}–{idx[-1]}", sm, smsd, filt, P, S,
                     out.x_smooth[-1], out.P_smooth[-1])


def forecast(res: QPMResult, horizon: int = 12, n_draws: int = 4000, seed: int = 0,
             quantiles=(0.05, 0.16, 0.5, 0.84, 0.95)) -> dict[str, pd.DataFrame]:
    """Proyección con incertidumbre de estado y de shocks (simulación). Devuelve cuantiles por variable
    para PIB a/a, inflación a/a, TPM, brecha y r̄."""
    rng = np.random.default_rng(seed)
    n = len(VARS)
    vi = {v: k for k, v in enumerate(VARS)}
    L0 = np.linalg.cholesky(res.P_last + 1e-9 * np.eye(n))
    sd = np.array([res.shock_sd[s] for s in SHOCKS])
    hist_y = res.smoothed["y"].to_numpy()[-4:]
    x = res.x_last[None, :] + rng.standard_normal((n_draws, n)) @ L0.T
    x[:, vi["const"]] = 1.0
    paths = np.zeros((n_draws, horizon, n))
    for h in range(horizon):
        x = x @ res.P.T + (rng.standard_normal((n_draws, len(SHOCKS))) * sd) @ res.S.T
        paths[:, h] = x
    last = res.smoothed.index[-1]
    fidx = pd.period_range(last + 1, periods=horizon, freq="Q")
    y_all = np.concatenate([np.tile(hist_y, (n_draws, 1)), paths[:, :, vi["y"]]], axis=1)
    gdp_yoy = (np.exp((y_all[:, 4:] - y_all[:, :-4]) / 100) - 1) * 100
    out = {}
    for name, arr in {"gdp_yoy": gdp_yoy, "cpi_yoy": paths[:, :, vi["pih4"]], "cpi_core_yoy": paths[:, :, vi["pi4"]],
                      "tpm": paths[:, :, vi["i"]],
                      "output_gap": paths[:, :, vi["yhat"]], "rbar": paths[:, :, vi["rbar"]]}.items():
        out[name] = pd.DataFrame(np.quantile(arr, quantiles, axis=0).T, index=fidx,
                                 columns=[f"q{int(q * 100):02d}" for q in quantiles])
    return out
