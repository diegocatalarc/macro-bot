import numpy as np
import pandas as pd

from macro.analysis.gaps import hamilton, hp_one_sided, hp_two_sided, output_gap
from macro.analysis.policy import TaylorParams, estimate_reaction, taylor_rules

IDX = pd.period_range("2000Q1", periods=100, freq="Q")


def test_gaps_on_trend_plus_cycle():
    rng = np.random.default_rng(0)
    cycle = 2 * np.sin(np.arange(100) / 4)
    y = pd.Series(100 + 0.8 * np.arange(100) + cycle + rng.normal(0, 0.1, 100), index=IDX)
    g = output_gap(y)
    assert set(g.columns) >= {"hp_2s", "hp_1s", "hamilton", "consensus", "low", "high"}
    assert np.corrcoef(hp_two_sided(y), cycle)[0, 1] > 0.9
    d = g.dropna()
    assert (d["low"] <= d["consensus"]).all() and (d["consensus"] <= d["high"]).all()


def test_hp_one_sided_does_not_use_future():
    y = pd.Series(np.cumsum(np.ones(60)), index=IDX[:60])
    a = hp_one_sided(y)
    b = hp_one_sided(pd.concat([y, pd.Series([500.0], index=IDX[60:61])]))
    assert np.allclose(a.dropna(), b.iloc[:60].dropna())


def test_hamilton_length():
    y = pd.Series(np.arange(100, dtype=float), index=IDX)
    assert len(hamilton(y, h=8, p=4)) == 100 - 8 - 3


def test_taylor_at_steady_state_equals_neutral():
    s = pd.Series(3.0, index=IDX)
    tr = taylor_rules(s, s * 0, s * 0 + 4.0, TaylorParams(r_star=1.0, pi_star=3.0))
    assert np.allclose(tr["taylor_1993"], 4.0) and np.allclose(tr["taylor_inertial"].dropna(), 4.0)


def test_reaction_recovers_known_rule():
    rng = np.random.default_rng(1)
    pi = pd.Series(3 + rng.normal(0, 1, 100), index=IDX)
    x = pd.Series(rng.normal(0, 1, 100), index=IDX)
    i = [4.0]
    for t in range(1, 100):
        target = 1.0 + 1.5 * pi.iloc[t] - 1.5 * 3 + 3 + 0.5 * x.iloc[t]
        i.append(0.7 * i[-1] + 0.3 * target + rng.normal(0, 0.02))
    rf = estimate_reaction(pd.Series(i, index=IDX), pi, x, "2000Q2", "2024Q4", 3.0)
    assert abs(rf.rho - 0.7) < 0.05 and abs(rf.beta_pi - 1.5) < 0.15 and abs(rf.implied_neutral - 4.0) < 0.3
