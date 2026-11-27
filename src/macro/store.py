"""Almacén DuckDB en formato largo, con vintages (fecha de descarga) para trazabilidad."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import duckdb
import pandas as pd

from .config import DATA_DIR

SCHEMA = """
CREATE TABLE IF NOT EXISTS observations (
    country    VARCHAR NOT NULL,
    indicator  VARCHAR NOT NULL,
    period     VARCHAR NOT NULL,   -- 'YYYY' | 'YYYY-Qn' | 'YYYY-MM'
    date       DATE    NOT NULL,   -- inicio del período, para ordenar y graficar
    value      DOUBLE  NOT NULL,
    freq       VARCHAR NOT NULL,
    source     VARCHAR NOT NULL,
    source_key VARCHAR NOT NULL,
    vintage    DATE    NOT NULL,
    PRIMARY KEY (country, indicator, period, vintage)
);
CREATE TABLE IF NOT EXISTS fetch_log (
    country VARCHAR, indicator VARCHAR, source VARCHAR, source_key VARCHAR,
    vintage DATE, status VARCHAR, n_obs INTEGER, last_period VARCHAR, message VARCHAR,
    ts TIMESTAMP DEFAULT current_timestamp
);
"""


def period_to_date(period: str) -> date:
    if "-Q" in period:
        y, q = period.split("-Q")
        return date(int(y), 3 * int(q) - 2, 1)
    if len(period) == 4:
        return date(int(period), 1, 1)
    if len(period) == 7:
        return date(int(period[:4]), int(period[5:7]), 1)
    return date.fromisoformat(period[:10])


class Store:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or DATA_DIR / "warehouse.duckdb"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.con = duckdb.connect(str(self.path))
        self.con.execute(SCHEMA)

    def write(self, country: str, indicator: str, freq: str, source: str, key: str,
              df: pd.DataFrame, vintage: date) -> int:
        out = df.assign(
            country=country, indicator=indicator, freq=freq, source=source,
            source_key=key, vintage=vintage, date=df["period"].map(period_to_date),
        )[["country", "indicator", "period", "date", "value", "freq", "source", "source_key", "vintage"]]
        self.con.execute(
            "DELETE FROM observations WHERE country=? AND indicator=? AND vintage=?",
            [country, indicator, vintage],
        )
        self.con.register("tmp_obs", out)
        self.con.execute("INSERT INTO observations SELECT * FROM tmp_obs")
        self.con.unregister("tmp_obs")
        return len(out)

    def log(self, **kw) -> None:
        cols = ["country", "indicator", "source", "source_key", "vintage", "status", "n_obs", "last_period", "message"]
        self.con.execute(
            f"INSERT INTO fetch_log ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
            [kw.get(c) for c in cols],
        )

    def series(self, country: str, indicator: str, vintage: date | None = None) -> pd.DataFrame:
        """Serie de la vintage indicada (por defecto la más reciente)."""
        q = """
            SELECT period, date, value, source FROM observations
            WHERE country=? AND indicator=? AND vintage = COALESCE(?,
                (SELECT max(vintage) FROM observations WHERE country=? AND indicator=?))
            ORDER BY date
        """
        return self.con.execute(q, [country, indicator, vintage, country, indicator]).df()

    def summary(self, country: str) -> pd.DataFrame:
        return self.con.execute(
            """
            WITH latest AS (
                SELECT indicator, max(vintage) v FROM observations WHERE country=? GROUP BY indicator
            )
            SELECT o.indicator, any_value(o.source) source, any_value(o.freq) freq,
                   count(*) n, min(o.period) first, max(o.period) last,
                   arg_max(o.value, o.date) last_value, o.vintage
            FROM observations o JOIN latest l ON o.indicator=l.indicator AND o.vintage=l.v
            WHERE o.country=? GROUP BY o.indicator, o.vintage ORDER BY o.indicator
            """,
            [country, country],
        ).df()
