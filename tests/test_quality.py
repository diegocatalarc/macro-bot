from datetime import date

import pandas as pd

from macro.config import Indicator
from macro.quality import annual_growth_from_quarterly, check_gaps, check_outliers, check_staleness

M = Indicator(id="x", label_es="", label_en="", unit="índice", freq="M", block="t")


def _s(periods, values):
    return pd.DataFrame({"period": periods, "value": values})


def test_staleness():
    s = _s(["2026-07"], [1.0])
    assert check_staleness(M, s, {"M": 3}, date(2026, 10, 15)).status == "ok"
    assert check_staleness(M, s, {"M": 3}, date(2027, 1, 15)).status == "warn"
    assert check_staleness(M, s, {"M": 3}, date(2027, 6, 15)).status == "fail"


def test_gaps():
    assert check_gaps(M, _s(["2026-01", "2026-02", "2026-04"], [1, 2, 3])).value == 1


def test_outlier_detected_only_in_recent_window():
    per = [f"{2020 + i // 12}-{i % 12 + 1:02d}" for i in range(60)]
    vals = [100 * 1.002 ** i + (0.05 if i % 2 else 0) for i in range(60)]
    vals[-1] *= 1.20  # salto de 20%
    res = check_outliers(M, _s(per, vals), 4.0, 12)
    assert res[0].status == "warn" and res[0].detail.startswith(per[-1])


def test_annual_growth_requires_full_years():
    s = _s(["2024-Q1", "2024-Q2", "2024-Q3", "2024-Q4", "2025-Q1", "2025-Q2", "2025-Q3", "2025-Q4", "2026-Q1"],
           [100, 100, 100, 100, 102, 102, 102, 102, 103])
    g = annual_growth_from_quarterly(s)
    assert list(g.index) == [2025] and abs(g[2025] - 2.0) < 1e-9
