from datetime import date

import pandas as pd

from macro.config import load_country
from macro.store import Store, period_to_date


def test_period_to_date():
    assert period_to_date("2026-Q3") == date(2026, 7, 1)
    assert period_to_date("2026-10") == date(2026, 10, 1)
    assert period_to_date("2026") == date(2026, 1, 1)


def test_store_roundtrip_and_vintages(tmp_path):
    s = Store(tmp_path / "w.duckdb")
    df = pd.DataFrame({"period": ["2026-01", "2026-02"], "value": [1.0, 2.0]})
    s.write("CL", "x", "M", "bis", "K", df, date(2026, 3, 1))
    s.write("CL", "x", "M", "bis", "K", df.assign(value=[1.0, 2.5]), date(2026, 4, 1))
    assert s.series("CL", "x")["value"].tolist() == [1.0, 2.5]            # última vintage
    assert s.series("CL", "x", date(2026, 3, 1))["value"].tolist() == [1.0, 2.0]
    s.write("CL", "x", "M", "bis", "K", df, date(2026, 4, 1))              # reescritura idempotente
    assert len(s.series("CL", "x")) == 2


def test_country_config_loads():
    cfg = load_country("CL")
    assert cfg.meta["inflation_target"] == 3.0
    assert all(i.sources for i in cfg.indicators)
