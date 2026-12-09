"""Controles de la narrativa con LLM, probados con un cliente simulado (sin red)."""

import pytest

from macro.report import llm_narrative as ln
from macro.report.fmt import Fmt

FACTS = {
    "cpi_yoy": {"value": 4.52, "unit": "%", "decimals": 1, "period": "2026-10", "label_es": "Inflación", "label_en": "CPI"},
    "gdp_qoq": {"value": -1.8, "unit": "%", "decimals": 1, "period": "2026Q3", "label_es": "PIB t/t", "label_en": "GDP q/q"},
}


class FakeClient:
    model = "fake"

    def __init__(self, writes, reviews):
        self.writes, self.reviews = list(writes), list(reviews)
        self.calls = []

    def complete_json(self, system, user):
        self.calls.append((system[:30], user))
        if "issues" in system:
            return {"issues": self.reviews.pop(0)}
        return {"paragraphs": self.writes.pop(0)}


@pytest.fixture(autouse=True)
def no_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(ln, "CACHE_DIR", tmp_path / "cache")


def test_render_placeholders_by_language():
    es, en = Fmt(FACTS, "es"), Fmt(FACTS, "en")
    t, err = ln.render("El PIB cayó {{gdp_qoq|abs}} en el {{gdp_qoq@period}}; IPC {{ cpi_yoy }}.", es)
    assert t == "El PIB cayó 1,8% en el tercer trimestre de 2026; IPC 4,5%." and not err
    t, _ = ln.render("GDP {{gdp_qoq|sign}} in {{gdp_qoq@short}}", en)
    assert ln.render("in {{gdp_qoq@period}}", en)[0] == "in the third quarter of 2026"
    assert t == "GDP −1.8% in 2026-Q3"
    _, err = ln.render("{{no_existe}}", es)
    assert err == ["id desconocido: no_existe"]


def test_accepts_clean_text_and_caches():
    c = FakeClient([["La inflación llegó a {{cpi_yoy}}."]], [[]])
    r = ln.rewrite_section(c, FACTS, "es", "inflation", "Inflación", ["La inflación fue 4,5%."], [], use_cache=True)
    assert r.source == "llm" and r.paragraphs == ["La inflación llegó a 4,5%."]
    assert "cpi_yoy" in r.used_ids
    # segunda vez: desde caché, sin llamar al modelo
    c2 = FakeClient([], [])
    r2 = ln.rewrite_section(c2, FACTS, "es", "inflation", "Inflación", ["La inflación fue 4,5%."], [], use_cache=True)
    assert r2.paragraphs == r.paragraphs and not c2.calls


def test_rejects_digits_then_retries_with_feedback():
    c = FakeClient([["La inflación llegó a 4,5%."], ["La inflación llegó a {{cpi_yoy}}."]], [[]])
    r = ln.rewrite_section(c, FACTS, "es", "s", "S", ["borrador"], [], use_cache=False)
    assert r.source == "llm"
    assert r.rounds[0]["stage"] == "validation" and "cifras escritas sin marcador" in r.rounds[0]["problems"][0]
    assert "problems" in c.calls[1][1]          # el segundo intento recibe la retroalimentación


def test_reviewer_issue_forces_rewrite_and_fallback():
    bad = [["El PIB subió {{gdp_qoq|abs}}."]] * 3
    issues = [[{"cita": "subió", "problema": "el PIB cayó"}]] * 3
    c = FakeClient(bad, issues)
    r = ln.rewrite_section(c, FACTS, "es", "act", "Actividad", ["El PIB cayó 1,8%."], [], max_rounds=3,
                           use_cache=False)
    assert r.source == "rules" and r.paragraphs == ["El PIB cayó 1,8%."]
    assert all(x["issues"] for x in r.rounds)


def test_llm_cannot_launder_a_number_copied_from_the_draft():
    # el borrador contiene "4,5%"; si el LLM lo copia como texto, debe rechazarse igual
    c = FakeClient([["Inflación de 4,5%."]] * 3, [])
    r = ln.rewrite_section(c, FACTS, "es", "s", "S", ["Inflación de 4,5%."], [], use_cache=False)
    assert r.source == "rules"


def test_prompts_keep_double_brace_placeholders():
    for lang in ("es", "en"):
        sysmsg = ln.PROMPTS[lang]["writer"].replace("{style}", "x").replace("{n_par}", "2")
        assert "{{id}}" in sysmsg and "{{id|abs}}" in sysmsg and '{"paragraphs"' in sysmsg


def test_structural_errors_catch_duplicated_units():
    assert ln.structural_errors(["La brecha (−2,1% del PIB potencial del PIB potencial según el QPM)."])
    assert ln.structural_errors(["Growth in the the third quarter."])
    assert not ln.structural_errors(["La TPM bajó 25 pb y la inflación subió a 4,5%."])


def test_cached_text_is_revalidated(tmp_path):
    c = FakeClient([["El PIB cayó {{gdp_qoq|abs}} del PIB del PIB."], ["El PIB cayó {{gdp_qoq|abs}}."]], [[], []])
    r1 = ln.rewrite_section(c, FACTS, "es", "a", "A", ["El PIB cayó 1,8%."], [], max_rounds=1)
    assert r1.source == "rules"                      # el primer texto tenía una frase repetida
    r2 = ln.rewrite_section(c, FACTS, "es", "a", "A", ["El PIB cayó 1,8%."], [], max_rounds=1)
    assert r2.source == "llm" and r2.paragraphs == ["El PIB cayó 1,8%."]


def test_spanish_month_article_normalized():
    es = Fmt(FACTS, "es")
    assert ln.render("Llegó a {{cpi_yoy}} en el {{cpi_yoy@period}}.", es)[0] == "Llegó a 4,5% en octubre de 2026."
    assert ln.render("En el {{gdp_qoq@period}}", es)[0] == "En el tercer trimestre de 2026"
