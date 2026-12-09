"""Informe: trazabilidad de cifras y generación independiente por idioma."""

import json

import pytest

from macro.config import DATA_DIR
from macro.report.fmt import Fmt, validate_text

FACTS = DATA_DIR / "facts" / "CL_latest.json"


def test_format_by_language():
    facts = {"x": {"value": -1234.56, "unit": "%", "decimals": 2, "period": "2026Q3"}}
    es, en = Fmt(facts, "es"), Fmt(facts, "en")
    assert es.v("x", decimals=2) == "−1.234,56%" and en.v("x", decimals=2) == "−1,234.56%"
    assert es.period("x") == "tercer trimestre de 2026" and en.period("x") == "the third quarter of 2026"


def test_validator_rejects_invented_numbers():
    f = Fmt({"cpi": {"value": 4.5, "unit": "%", "decimals": 1, "period": "2026-10"}}, "es")
    ok = f"La inflación fue {f.v('cpi')} y la EEE a 23 meses (Villani, 2009)."
    assert validate_text(ok, f) == []
    assert validate_text(ok + " El PIB creció 2,3%.", f) == ["2,3%."]
    # una cifra emitida no "blanquea" dígitos dentro de otro número
    f.literal("2")
    assert validate_text("año 2017 con 2 casos", f) == ["2017"]


@pytest.mark.skipif(not FACTS.exists(), reason="requiere `macro analyze CL`")
@pytest.mark.parametrize("lang", ["es", "en"])
def test_payload_numbers_all_traceable(lang):
    from macro.report.build import build_payload

    facts = json.loads(FACTS.read_text())
    payload, f = build_payload(facts, lang)   # lanza NumberValidationError si hay cifras sin origen
    assert f.used_ids <= set(facts["facts"]) | {"—"}
    assert len(payload["sections"]) >= 6


@pytest.mark.skipif(not FACTS.exists(), reason="requiere `macro analyze CL`")
def test_languages_are_written_separately():
    from macro.report.build import build_payload

    facts = json.loads(FACTS.read_text())
    es, _ = build_payload(facts, "es")
    en, _ = build_payload(facts, "en")
    assert es["title"] != en["title"]
    assert "4,5%" in " ".join(es["summary"]) or "," in " ".join(es["summary"])
    # mismas cifras, distinta redacción: ningún párrafo idéntico entre idiomas
    pes = {p for s in es["sections"] for p in s["paragraphs"]}
    pen = {p for s in en["sections"] for p in s["paragraphs"]}
    assert not pes & pen


@pytest.mark.skipif(not FACTS.exists(), reason="requiere `macro analyze CL`")
@pytest.mark.parametrize("lang", ["es", "en"])
def test_section_fact_ids_are_exact(lang):
    """Cada sección registra solo sus cifras: la tabla que ve el LLM no puede mezclar medidas."""
    from macro.report.build import build_payload

    facts = json.loads(FACTS.read_text())
    payload, _ = build_payload(facts, lang)
    by_id = {s["id"]: set(s["fact_ids"]) for s in payload["sections"]}
    assert "output_gap_qpm" in by_id["outlook"] and "output_gap" not in by_id["outlook"]
    assert by_id["labour"] <= {"unemployment", "unemployment_chg_12m", "wages_nominal_yoy", "wages_real_yoy"}
    assert all(i in facts["facts"] for ids in by_id.values() for i in ids)


@pytest.mark.skipif(not FACTS.exists(), reason="requiere `macro analyze CL`")
def test_fact_periods_are_language_neutral():
    """Los períodos de facts.json son fechas o códigos neutros: ningún idioma se filtra al otro."""
    import re

    facts = json.loads(FACTS.read_text())["facts"]
    ok = re.compile(r"\d{4}(-?Q[1-4]|-\d{2})?|\d+q|est|assumption|—")
    bad = {k: v["period"] for k, v in facts.items() if not ok.fullmatch(str(v["period"]))}
    assert not bad
    es, en = Fmt(facts, "es"), Fmt(facts, "en")
    assert es.period("nowcast_rmse_dfm") == "últimos 8 trimestres" and en.period("nowcast_rmse_dfm") == "the last 8 quarters"


@pytest.mark.skipif(not FACTS.exists(), reason="requiere `macro analyze CL`")
@pytest.mark.parametrize("lang", ["es", "en"])
def test_final_assessment_closes_report(lang):
    from macro.report.build import build_payload

    payload, _ = build_payload(json.loads(FACTS.read_text()), lang)
    last = payload["sections"][-1]
    assert last["id"] == "conclusion" and len(last["paragraphs"]) == 3 and not last["figures"]


def test_policy_call_follows_rules():
    from macro.report.narrative_en import _stance_call
    from macro.report.narrative_es import _verdict

    base = {"inflation_target": 3.0, "infl_exp_eee_23m": 3.0, "cpi_core_yoy": 3.3, "output_gap_qpm": -2.0}
    mk = lambda **kw: Fmt({k: {"value": v, "unit": "%", "decimals": 1, "period": "2026Q3"}  # noqa: E731
                           for k, v in {**base, **kw}.items()}, "es")
    assert _verdict(mk()) == _stance_call(mk()) == "ease"
    assert _verdict(mk(cpi_core_yoy=4.0)) == _stance_call(mk(cpi_core_yoy=4.0)) == "caution"
    assert _verdict(mk(output_gap_qpm=0.5)) == _stance_call(mk(output_gap_qpm=0.5)) == "hold"


@pytest.mark.skipif(not FACTS.exists(), reason="requiere `macro analyze CL`")
def test_update_summary_marks_changes():
    import copy

    from macro.summary import build_summary

    new = json.loads(FACTS.read_text())
    old = copy.deepcopy(new)
    old["facts"]["cpi_yoy"]["value"] = 3.1
    old["meta"]["vintage"] = "2026-10-27"
    md = build_summary(new, old)
    row = next(line for line in md.splitlines() if line.startswith("| Inflación IPC anual"))
    assert "◆" in row and "3,1%" in row
    assert "◆" not in next(line for line in md.splitlines() if line.startswith("| TPM"))
