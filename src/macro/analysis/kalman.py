"""Filtro de Kalman y suavizador RTS para modelos lineales gaussianos con datos faltantes.

    x_t = F x_{t-1} + c + w_t,      w_t ~ N(0, Q)
    y_t = H x_t + d_t + v_t,        v_t ~ N(0, R)

`d_t` puede variar en el tiempo (términos exógenos/rezagos observados). Las observaciones NaN
se omiten período a período (filtro con observación parcial), lo que permite enmascarar
episodios atípicos (COVID) o combinar series con distinto inicio.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

LOG2PI = np.log(2 * np.pi)


@dataclass
class KalmanOutput:
    loglike: float
    x_pred: np.ndarray   # (T, n)  E[x_t | y_{1:t-1}]
    P_pred: np.ndarray   # (T, n, n)
    x_filt: np.ndarray   # (T, n)  E[x_t | y_{1:t}]
    P_filt: np.ndarray
    x_smooth: np.ndarray | None = None
    P_smooth: np.ndarray | None = None


def kalman_filter(y: np.ndarray, F: np.ndarray, H: np.ndarray, Q: np.ndarray, R: np.ndarray,
                  x0: np.ndarray, P0: np.ndarray, d: np.ndarray | None = None,
                  c: np.ndarray | None = None, smooth: bool = False) -> KalmanOutput:
    T, k = y.shape
    n = F.shape[0]
    d = np.zeros((T, k)) if d is None else d
    c = np.zeros(n) if c is None else c
    xp, Pp = np.zeros((T, n)), np.zeros((T, n, n))
    xf, Pf = np.zeros((T, n)), np.zeros((T, n, n))
    x, P = x0.astype(float), P0.astype(float)
    ll = 0.0
    for t in range(T):
        x = F @ x + c
        P = F @ P @ F.T + Q
        xp[t], Pp[t] = x, P
        obs = ~np.isnan(y[t])
        if obs.any():
            Ht, Rt = H[obs], R[np.ix_(obs, obs)]
            v = y[t, obs] - Ht @ x - d[t, obs]
            S = Ht @ P @ Ht.T + Rt
            S = 0.5 * (S + S.T)
            try:
                L = np.linalg.cholesky(S)
            except np.linalg.LinAlgError:
                return KalmanOutput(-np.inf, xp, Pp, xf, Pf)
            Sinv_v = np.linalg.solve(S, v)
            ll += -0.5 * (obs.sum() * LOG2PI + 2 * np.log(np.diag(L)).sum() + v @ Sinv_v)
            K = P @ Ht.T @ np.linalg.inv(S)
            x = x + K @ v
            P = P - K @ Ht @ P
            P = 0.5 * (P + P.T)
        xf[t], Pf[t] = x, P
    out = KalmanOutput(float(ll), xp, Pp, xf, Pf)
    if smooth:
        xs, Ps = xf.copy(), Pf.copy()
        for t in range(T - 2, -1, -1):
            J = Pf[t] @ F.T @ np.linalg.pinv(Pp[t + 1])
            xs[t] = xf[t] + J @ (xs[t + 1] - xp[t + 1])
            Ps[t] = Pf[t] + J @ (Ps[t + 1] - Pp[t + 1]) @ J.T
        out.x_smooth, out.P_smooth = xs, Ps
    return out
