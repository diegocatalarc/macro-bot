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
