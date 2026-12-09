import pytest

from macro.sources.base import SourceError
from macro.sources.others import BCCh


def test_token_preferido(monkeypatch):
    monkeypatch.setenv("BCCH_TOKEN", "t")
    monkeypatch.setenv("BCCH_USER", "u")
    monkeypatch.setenv("BCCH_PASS", "p")
    assert BCCh.auth_params() == {"token": "t"}


def test_respaldo_usuario(monkeypatch):
    monkeypatch.delenv("BCCH_TOKEN", raising=False)
    monkeypatch.setenv("BCCH_USER", "u")
    monkeypatch.setenv("BCCH_PASS", "p")
    assert BCCh.auth_params() == {"user": "u", "pass": "p"}


def test_sin_credenciales(monkeypatch):
    for k in ("BCCH_TOKEN", "BCCH_USER", "BCCH_PASS"):
        monkeypatch.delenv(k, raising=False)
    assert not BCCh.available()
    with pytest.raises(SourceError):
        BCCh.auth_params()


def test_agregacion_diaria_a_mensual():
    from macro.sources.others import bcch_obs_to_frame

    obs = [{"indexDateString": d, "value": v, "statusCode": s} for d, v, s in [
        ("02-01-2026", "5.0", "OK"), ("30-01-2026", "4.5", "OK"),
        ("02-02-2026", "NaN", "ND"), ("27-02-2026", "4.25", "OK")]]
    m = bcch_obs_to_frame(obs, "M", "mean").set_index("period")["value"]
    assert m["2026-01"] == 4.75 and m["2026-02"] == 4.25
    last = bcch_obs_to_frame(obs, "M", "last").set_index("period")["value"]
    assert last["2026-01"] == 4.5
    q = bcch_obs_to_frame([{"indexDateString": "01-07-2026", "value": "1", "statusCode": "OK"}], "Q")
    assert q["period"].tolist() == ["2026-Q3"]


def test_promedio_excluye_mes_en_curso():
    from datetime import date

    from macro.sources.others import bcch_obs_to_frame

    obs = [{"indexDateString": d, "value": "1", "statusCode": "OK"}
           for d in ("30-10-2026", "31-10-2026", "02-11-2026", "27-11-2026")]
    m = bcch_obs_to_frame(obs, "M", "mean", today=date(2026, 11, 27))
    assert m["period"].tolist() == ["2026-10"]
    last = bcch_obs_to_frame(obs, "M", "last", today=date(2026, 11, 27))
    assert last["period"].tolist() == ["2026-10", "2026-11"]
