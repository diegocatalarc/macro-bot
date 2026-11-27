"""Cifras, tablas y metadatos de los modelos del Paso 3b para facts.json.

Ids estables por horizonte: `_h4` = 4 trimestres después del último dato de PIB, `_h8` = 8 trimestres.
El período concreto queda en el campo `period` de cada cifra.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .store import Store


def _r(x, d=3):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), d)


def _fan_table(fc: dict[str, pd.DataFrame]) -> dict:
    out = {}
    for name, df in fc.items():
        out[name] = {"period": [str(p) for p in df.index],
                     **{c: [round(float(v), 2) for v in df[c]] for c in df.columns}}
    return out


def add_structural(fb, res: dict, store: Store, c: str, q: pd.DataFrame, pi_star: float) -> tuple[float, dict, dict]:
    """Agrega cifras al FactBook. Devuelve (r* estimado, tablas de series, metadatos de modelos)."""
    hlw, grid, qpm, qfc = res["hlw"], res["hlw_grid"], res["qpm"], res["qpm_fc"]
    bv, bfc, nc = res["bvar"], res["bvar_fc"], res["nowcast"]
    own = "Cálculo propio"

    # ------------------------------------------------------------- tasa neutral
    p = str(hlw.rstar_smoothed.index[-1])
    rs_hlw = float(hlw.rstar_smoothed.iloc[-1])
    fb.add("r_star_hlw", rs_hlw, "%", p, "Tasa neutral real, HLW adaptado (suavizada)",
           "Neutral real rate, adapted HLW (smoothed)", own, 2)
    fb.add("r_star_hlw_se", hlw.rstar_smoothed_se.iloc[-1], "pp", p, "Tasa neutral HLW: error estándar de filtrado",
           "HLW neutral rate: filtering standard error", own, 2)
    fb.add("r_star_hlw_filtered", hlw.rstar_filtered.iloc[-1], "%", p,
           "Tasa neutral real, HLW (filtrada, tiempo real)", "Neutral real rate, HLW (one-sided, real time)", own, 2)
    fb.add("r_star_hlw_grid_low", grid["rstar_smoothed_last"].min(), "%", p,
           "Tasa neutral HLW: mínimo entre supuestos señal-ruido", "HLW neutral rate: lowest across signal-to-noise assumptions",
           own, 2)
    fb.add("r_star_hlw_grid_high", grid["rstar_smoothed_last"].max(), "%", p,
           "Tasa neutral HLW: máximo entre supuestos señal-ruido",
           "HLW neutral rate: highest across signal-to-noise assumptions", own, 2)
    fb.add("potential_growth_hlw", hlw.g_annual_smoothed.iloc[-1], "%", p, "Crecimiento tendencial (HLW)",
           "Trend growth (HLW)", own, 2)
    fb.add("output_gap_hlw", hlw.gap_smoothed.iloc[-1], "% del PIB potencial", p, "Brecha de producto (HLW)",
           "Output gap (HLW)", own)

    sq = qpm.smoothed
    pq = str(sq.index[-1])
    rs_qpm = float(sq["rbar"].iloc[-1])
    fb.add("r_star_qpm", rs_qpm, "%", pq, "Tasa neutral real, QPM (tendencia de la tasa real)",
           "Neutral real rate, QPM (real-rate trend)", own, 2)
    fb.add("r_star_qpm_sd", qpm.smoothed_sd["rbar"].iloc[-1], "pp", pq, "Tasa neutral QPM: desviación de suavizado",
           "QPM neutral rate: smoothing standard deviation", own, 2)
    fb.add("output_gap_qpm", sq["yhat"].iloc[-1], "% del PIB potencial", pq, "Brecha de producto (QPM)",
           "Output gap (QPM)", own)
    fb.add("output_gap_qpm_sd", qpm.smoothed_sd["yhat"].iloc[-1], "pp", pq, "Brecha QPM: desviación de suavizado",
           "QPM output gap: smoothing standard deviation", own)
    fb.add("potential_growth_qpm", sq["g"].iloc[-1], "%", pq, "Crecimiento tendencial (QPM)", "Trend growth (QPM)", own, 2)
    fb.add("rer_gap_qpm", sq["zgap"].iloc[-1], "%", pq, "Brecha del tipo de cambio real (QPM; + = depreciado)",
           "Real exchange rate gap (QPM; + = depreciated)", own)

    mu = dict(zip(bv.variables, bv.draws_mu.T))
    rs_bvar_draws = mu["tpm"] - mu["infl"]
    rs_bvar = float(np.mean(rs_bvar_draws))
    pb = str(bv.last_obs.index[-1])
    fb.add("r_star_bvar", rs_bvar, "%", pb, "Tasa neutral real implícita en el BVAR (TPM − inflación de largo plazo)",
           "Neutral real rate implied by the BVAR (long-run rate − long-run inflation)", own, 2)
    fb.add("r_star_bvar_sd", np.std(rs_bvar_draws), "pp", pb, "Tasa neutral BVAR: desviación posterior",
           "BVAR neutral rate: posterior standard deviation", own, 2)
    fb.add("potential_growth_bvar", np.mean(mu["gdp"]), "%", pb, "Crecimiento de largo plazo (BVAR)",
           "Long-run growth (BVAR)", own, 2)

    estimates = {"hlw": rs_hlw, "qpm": rs_qpm, "bvar": rs_bvar}
    tl, il = store.series(c, "tpm_exp_eee_lp"), store.series(c, "infl_exp_eee_lp")
    if not tl.empty and not il.empty:
        s = (tl.set_index("period")["value"] - il.set_index("period")["value"]).dropna()
        if len(s):
            estimates["survey"] = float(s.iloc[-1])
            fb.add("r_star_survey", s.iloc[-1], "%", s.index[-1],
                   "Tasa neutral real implícita en la EEE (TPM de largo plazo − inflación de largo plazo)",
                   "Survey-implied neutral real rate (EEE long-run rate − long-run inflation)", "Cálculo propio (BCCh)", 2)
    vals = list(estimates.values())
    r_star = float(np.mean(vals))
    fb.add("r_star_estimate", r_star, "%", p, "Tasa neutral real: promedio de estimaciones (HLW, QPM, BVAR, EEE)",
           "Neutral real rate: average of estimates (HLW, QPM, BVAR, EEE)", own, 2)
    fb.add("r_star_estimate_low", min(vals), "%", p, "Tasa neutral real: estimación más baja",
           "Neutral real rate: lowest estimate", own, 2)
    fb.add("r_star_estimate_high", max(vals), "%", p, "Tasa neutral real: estimación más alta",
           "Neutral real rate: highest estimate", own, 2)

    # ------------------------------------------------------------- proyecciones (QPM y BVAR)
    for model, fc, src in (("qpm", qfc, "QPM"), ("bvar", bfc, "BVAR")):
        for var, es, en in (("gdp_yoy", "PIB, variación anual", "GDP, y/y"),
                            ("cpi_yoy", "Inflación IPC anual", "CPI inflation, y/y"),
                            ("tpm", "TPM", "Policy rate")):
            df = fc[var]
            for h in (4, 8):
                if len(df) >= h:
                    row = df.iloc[h - 1]
                    per = str(df.index[h - 1])
                    base = f"proj_{model}_{var}_h{h}"
                    fb.add(base, row["q50"], "%", per, f"{es}: proyección {src} (mediana)",
                           f"{en}: {src} projection (median)", f"{own} ({src})", 2 if var == "tpm" else 1)
                    fb.add(f"{base}_lo68", row["q16"], "%", per, f"{es}: proyección {src}, banda 68% inferior",
                           f"{en}: {src} projection, 68% band lower", f"{own} ({src})", 1)
                    fb.add(f"{base}_hi68", row["q84"], "%", per, f"{es}: proyección {src}, banda 68% superior",
                           f"{en}: {src} projection, 68% band upper", f"{own} ({src})", 1)
                    fb.add(f"{base}_lo90", row["q05"], "%", per, f"{es}: proyección {src}, banda 90% inferior",
                           f"{en}: {src} projection, 90% band lower", f"{own} ({src})", 1)
                    fb.add(f"{base}_hi90", row["q95"], "%", per, f"{es}: proyección {src}, banda 90% superior",
                           f"{en}: {src} projection, 90% band upper", f"{own} ({src})", 1)
    # probabilidad de inflación dentro del rango de tolerancia (2–4%) a 8 trimestres se deja para el informe

    # ------------------------------------------------------------- nowcast
    t = nc.target_quarter
    fb.add("nowcast_gdp_qoq", nc.gdp_qoq, "%", t, "Nowcast del PIB s.a., variación trimestral (DFM)",
           "GDP s.a. nowcast, q/q (DFM)", f"{own} (DFM)", 2)
    fb.add("nowcast_gdp_qoq_lo68", nc.band68[0], "%", t, "Nowcast del PIB: banda 68% inferior",
           "GDP nowcast: 68% band lower", f"{own} (DFM)", 2)
    fb.add("nowcast_gdp_qoq_hi68", nc.band68[1], "%", t, "Nowcast del PIB: banda 68% superior",
           "GDP nowcast: 68% band upper", f"{own} (DFM)", 2)
    fb.add("nowcast_gdp_qoq_ar1", nc.gdp_qoq_ar1, "%", t, "Pronóstico ingenuo AR(1) del PIB t/t (referencia)",
           "Naive AR(1) GDP q/q forecast (benchmark)", own, 2)
    fb.add("nowcast_rmse_dfm", nc.rmse_dfm, "pp", f"últimos {len(nc.evaluation)} trim.",
           "Nowcast DFM: error cuadrático medio fuera de muestra (con el trimestre completo de datos mensuales)",
           "DFM nowcast: out-of-sample RMSE (with the full quarter of monthly data)", own, 2)
    fb.add("nowcast_rmse_ar1", nc.rmse_ar1, "pp", f"últimos {len(nc.evaluation)} trim.",
           "AR(1): error cuadrático medio fuera de muestra", "AR(1): out-of-sample RMSE", own, 2)
    if res.get("carryover") is not None:
        fb.add("imacec_carryover", res["carryover"], "%", t,
               "Arrastre estadístico del IMACEC s.a. para el trimestre (si se mantiene el último nivel)",
               "IMACEC s.a. statistical carry-over for the quarter (if the last level holds)", own, 2)

    # ------------------------------------------------------------- tablas
    hist_start = "2005Q1"
    rstar_tab = pd.DataFrame({"hlw_smoothed": hlw.rstar_smoothed, "hlw_smoothed_se": hlw.rstar_smoothed_se,
                              "hlw_filtered": hlw.rstar_filtered, "qpm_rbar": sq["rbar"],
                              "qpm_rbar_sd": qpm.smoothed_sd["rbar"], "real_rate_exante": q["tpm"] - q["infl_exp_11m"],
                              "trend_growth_hlw": hlw.g_annual_smoothed, "trend_growth_qpm": sq["g"]}).loc[hist_start:]
    gaps_tab = pd.DataFrame({"hlw": hlw.gap_smoothed, "qpm": sq["yhat"], "qpm_sd": qpm.smoothed_sd["yhat"],
                             "rer_gap_qpm": sq["zgap"]}).loc[hist_start:]
    tab = lambda df: {"period": [str(x) for x in df.index],  # noqa: E731
                      **{k: [None if pd.isna(v) else round(float(v), 2) for v in df[k]] for k in df.columns}}
    hist = pd.DataFrame({"gdp_yoy": q["gdp_yoy"], "cpi_yoy": q["infl_yoy"], "tpm": q["tpm"]}).loc["2015Q1":]
    series = {
        "neutral_rate": tab(rstar_tab),
        "structural_gaps": tab(gaps_tab),
        "fan_history": tab(hist),
        "fan_qpm": _fan_table(qfc),
        "fan_bvar": _fan_table(bfc),
        "nowcast_evaluation": {k: [(_r(v, 2) if not isinstance(v, str) else v) for v in nc.evaluation[k]]
                               for k in ("quarter", "actual", "dfm", "ar1")},
    }

    # ------------------------------------------------------------- metadatos de modelos
    models = {
        "hlw": {"spec": "Holston-Laubach-Williams (2017) adaptado a economía pequeña y abierta; moda posterior",
                "sample": hlw.sample, "lambda_g": hlw.lambda_g, "lambda_z": hlw.lambda_z,
                "params": {k: _r(v) for k, v in hlw.params.items()}, "loglike": _r(hlw.loglike, 2),
                "sensitivity": grid.round(3).to_dict(orient="records")},
        "qpm": {"spec": "QPM semiestructural (Berg-Karam-Laxton) con expectativas racionales; Kalman",
                "sample": qpm.sample, "loglike": _r(qpm.loglike, 2),
                "params": {k: _r(v) for k, v in qpm.params.items()},
                "shock_sd": {k: _r(v) for k, v in qpm.shock_sd.items()},
                "measurement_sd": {k: _r(v) for k, v in qpm.meas_sd.items()}},
        "bvar": {"spec": "BVAR de estado estacionario (Villani, 2009), Gibbs; prior Minnesota independiente",
                 "sample": bv.sample, "variables": bv.variables, "lags": bv.lags,
                 "draws": int(bv.draws_mu.shape[0]), "stationary_acceptance": _r(bv.acceptance),
                 "hyper": bv.hyper,
                 "steady_state_posterior": {v: {"mean": _r(np.mean(mu[v])), "sd": _r(np.std(mu[v]))}
                                            for v in bv.variables}},
        "nowcast": {"spec": "DFM de frecuencia mixta (Bańbura-Modugno), 2 bloques de factores, EM",
                    "target_quarter": t, "monthly_info": nc.monthly_info, "loadings": nc.loadings,
                    "band90": [_r(x, 2) for x in nc.band90],
                    "evaluation_note": "pseudo fuera de muestra con la vintage actual; ignora revisiones y rezagos de publicación"},
    }
    return r_star, series, models
