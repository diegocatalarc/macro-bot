"""Tests de los modelos del Paso 3b con datos sintéticos de solución conocida."""

import numpy as np
import pandas as pd
import pytest

from macro.analysis.bvar import estimate_bvar, fan, simulate
from macro.analysis.kalman import kalman_filter
from macro.analysis.qpm import DEFAULT_PARAMS, SHOCKS, VARS, solve
from macro.analysis.rstar import HLWData, estimate_hlw


def test_kalman_matches_statsmodels_local_level():
    from statsmodels.tsa.statespace.structural import UnobservedComponents

    rng = np.random.default_rng(0)
    mu = np.cumsum(rng.normal(0, 0.5, 120))
    y = mu + rng.normal(0, 1.0, 120)
    y[[10, 50, 51]] = np.nan
    out = kalman_filter(y[:, None], np.eye(1), np.eye(1), np.eye(1) * 0.25, np.eye(1) * 1.0,
                        np.array([0.0]), np.eye(1) * 1e7, smooth=True)
    m = UnobservedComponents(y, "llevel")
    m.ssm.initialize_approximate_diffuse(1e7)
    r = m.smooth([1.0, 0.25])
    assert np.allclose(out.x_smooth[:, 0], r.smoothed_state[0], atol=1e-4)
    # verosimilitud: misma salvo el término de la observación inicial difusa
    assert abs(out.loglike - r.llf) < 10


def test_qpm_solution_and_steady_state():
    p = DEFAULT_PARAMS
    P, S = solve(p)
    vi = {v: k for k, v in enumerate(VARS)}
    x = np.zeros(len(VARS))
    x[vi["const"]] = 1.0
    x += S @ np.eye(len(SHOCKS))[SHOCKS.index("e_pi")] * 2.0   # shock de inflación
    for _ in range(400):
        x = P @ x
    assert abs(x[vi["pi4"]] - p["pi_star"]) < 1e-3
    assert abs(x[vi["i"]] - (p["r_ss"] + p["pi_star"])) < 1e-3
    assert abs(x[vi["yhat"]]) < 1e-3 and abs(x[vi["zgap"]]) < 1e-3
    # una subida de tasa aprecia el tipo de cambio y reduce brecha e inflación en el impacto
    imp = S[:, SHOCKS.index("e_i")]
    assert imp[vi["zgap"]] < 0 and imp[vi["yhat"]] < 0 and imp[vi["pi"]] < 0


def test_bvar_recovers_steady_state():
    rng = np.random.default_rng(3)
    T, mu = 220, np.array([2.0, 3.0])
    A = np.array([[0.5, 0.1], [0.0, 0.6]])
    y = np.zeros((T, 2))
    y[0] = mu
    for t in range(1, T):
        y[t] = mu + A @ (y[t - 1] - mu) + rng.normal(0, 0.5, 2)
    df = pd.DataFrame(y, columns=["a", "b"], index=pd.period_range("1970Q1", periods=T, freq="Q"))
    res = estimate_bvar(df, {"a": [0.0, 10.0], "b": [0.0, 10.0]}, lags=2, n_iter=1500, burn=500, thin=1)
    assert np.allclose(res.draws_mu.mean(0), mu, atol=0.25)
    fc = fan(simulate(res, 8), res.variables, df, {"b": ("b", "level")})["b"]
    assert (fc["q05"] <= fc["q50"]).all() and (fc["q50"] <= fc["q95"]).all()
    assert abs(fc["q50"].iloc[-1] - 3.0) < 0.4


def test_hlw_runs_and_identity_holds():
    rng = np.random.default_rng(5)
    idx = pd.period_range("2000Q1", periods=100, freq="Q")
    g = 0.6 + np.cumsum(rng.normal(0, 0.02, 100))
    y = pd.Series(np.cumsum(g) + rng.normal(0, 0.5, 100) + 1000, idx)
    pi = pd.Series(3 + rng.normal(0, 1, 100), idx)
    r = pd.Series(1 + rng.normal(0, 1, 100), idx)
    de = pd.Series(rng.normal(0, 5, 100), idx)
    res = estimate_hlw(HLWData(y, pi, r, de, mask=["2010Q1"]), 0.05, 0.03, start="2001Q2",
                       priors={"a_r": [-0.1, 0.03], "b_y": [0.12, 0.05]}, z_rho=0.95)
    assert np.isfinite(res.loglike)
    assert np.allclose(res.rstar_smoothed, res.g_annual_smoothed + res.z_smoothed)
    assert res.params["a_r"] < 0 and res.params["b_y"] > 0
    assert (res.rstar_smoothed_se > 0).all()


@pytest.mark.slow
def test_nowcast_tracks_synthetic_gdp():
    from macro.analysis.nowcast import run_nowcast

    rng = np.random.default_rng(7)
    months = pd.period_range("2005-01", periods=180, freq="M")
    f = np.zeros(180)
    for t in range(1, 180):
        f[t] = 0.6 * f[t - 1] + rng.normal()
    M = pd.DataFrame({f"x{i}": 0.8 * f + rng.normal(0, 0.6, 180) for i in range(4)}, index=months)
    qs = pd.period_range("2005Q1", periods=60, freq="Q")
    fq = pd.Series(f, index=months).groupby(months.asfreq("Q")).mean()
    gdp = pd.Series(0.5 + 0.7 * fq.to_numpy() + rng.normal(0, 0.1, 60), index=qs)
    nc = run_nowcast(M, gdp.iloc[:-1], {c: ["real"] for c in M}, [], [], n_eval=3)
    assert nc.target_quarter == str(qs[-1])
    assert nc.band68[0] < nc.gdp_qoq < nc.band68[1]
    assert nc.rmse_dfm < nc.rmse_ar1
