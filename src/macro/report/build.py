"""Construye el informe PDF por idioma: gráficos (SVG) + narrativa + plantilla Typst.

Flujo: facts.json → narrative_<lang>.build (texto con cifras trazables) → validación (ningún dígito fuera de
`Fmt`) → payload JSON → Typst → reports/<país>_<vintage>_<lang>.pdf

Los dos idiomas parten de facts.json por separado; no se traduce texto entre ellos.
"""

from __future__ import annotations

import json
import shutil
from importlib import resources
from pathlib import Path

import typst

from ..config import ROOT, CountryConfig
from . import narrative_en, narrative_es
from .charts import build_charts
from .fmt import Fmt, validate_text

NARRATIVES = {"es": narrative_es, "en": narrative_en}
OUT_DIR = ROOT / "reports"


class NumberValidationError(ValueError):
    pass


def _annex_tables(f: Fmt, facts: dict, AL: dict) -> list[dict]:
    rows = []
    for m in ("qpm", "bvar"):
        for var in ("gdp_yoy", "cpi_yoy", "tpm"):
            for h in (4, 8):
                b = f"proj_{m}_{var}_h{h}"
                if f.has(b, f"{b}_lo68", f"{b}_hi68", f"{b}_lo90", f"{b}_hi90"):
                    rows.append([f"{AL['models'][m]} · {AL['vars'][var]}", f.period(b, short=True),
                                 f.v(b, unit=False, decimals=1),
                                 f"{f.v(b + '_lo68', unit=False)} {AL['to']} {f.v(b + '_hi68', unit=False)}",
                                 f"{f.v(b + '_lo90', unit=False)} {AL['to']} {f.v(b + '_hi90', unit=False)}"])
    rs = []
    unc = {"r_star_hlw": "r_star_hlw_se", "r_star_qpm": "r_star_qpm_sd", "r_star_bvar": "r_star_bvar_sd"}
    for k, lab in AL["rstar_rows"].items():
        if not f.has(k):
            continue
        if k in unc and f.has(unc[k]):
            u = "±" + f.v(unc[k], decimals=2, unit=False)
        elif k == "r_star_estimate":
            u = f"{f.v('r_star_estimate_low', decimals=2)} {AL['to']} {f.v('r_star_estimate_high', decimals=2)}"
        else:
            u = "—"
        rs.append([lab, f.v(k, decimals=2), u])
    q = facts["quality"]["summary"]
    qrows = [[AL["quality_rows"][k], f.literal(str(q[k]))] for k in ("ok", "warn", "fail")]
    return [{"title": AL["rstar_title"], "header": AL["rstar_header"], "rows": rs},
            {"title": AL["proj_title"], "header": AL["proj_header"], "rows": rows},
            {"title": AL["quality_title"], "header": AL["quality_header"], "rows": qrows}]


def _all_text(payload: dict) -> str:
    parts = list(payload["summary"])
    parts += [" ".join(r) for r in payload["key_figures"]]
    for s in payload["sections"]:
        parts += s["paragraphs"] + [fig["caption"] for fig in s["figures"]]
    parts += payload["annex"]["paragraphs"]
    for t in payload["annex"].get("tables", []):
        parts += [" ".join(r) for r in t["rows"]]
    return " ".join(parts)


def build_payload(facts: dict, lang: str, llm_client=None, audit_path: Path | None = None,
                  use_cache: bool = True) -> tuple[dict, Fmt]:
    """Narrativa por reglas; con `llm_client`, el resumen y las secciones se reescriben con el LLM
    (llm_narrative.py) y cada sección que no supera los controles conserva el texto por reglas."""
    f = Fmt(facts["facts"], lang)
    payload = NARRATIVES[lang].build(f, facts["meta"])
    llm_note = payload.pop("llm_note", None)
    payload["narrative_meta"] = {"engine": "rules"}
    if llm_client is not None:
        from .llm_narrative import enhance_payload, save_audit

        audit = enhance_payload(payload, facts, lang, llm_client, f, use_cache=use_cache)
        if audit_path is not None:
            save_audit(audit, audit_path, getattr(llm_client, "usage", None))
        if llm_note and any(v == "llm" for v in payload["narrative_meta"]["sections"].values()):
            payload["annex"]["paragraphs"].append(llm_note)
    payload["annex"]["tables"] = _annex_tables(f, facts, payload.pop("annex_labels"))
    payload["key_figures"] = [list(r) for r in payload["key_figures"]]
    bad = validate_text(_all_text(payload), f)
    if bad:
        raise NumberValidationError(f"[{lang}] cifras sin origen en facts.json: {bad[:10]}")
    return payload, f


def build_report(cfg: CountryConfig, facts: dict, lang: str, out_dir: Path = OUT_DIR, llm_client=None) -> Path:
    vintage = facts["meta"]["vintage"]
    work = out_dir / "build" / f"{cfg.iso2}_{vintage}_{lang}"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    payload, f = build_payload(facts, lang, llm_client, audit_path=work / "llm_audit.json")
    build_charts(facts, lang, work)
    tpl = resources.files("macro.report").joinpath("templates/report.typ").read_bytes()
    (work / "main.typ").write_bytes(tpl)
    (work / "payload.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1))
    (work / "used_fact_ids.json").write_text(json.dumps(sorted(f.used_ids), indent=0))
    pdf = out_dir / f"{cfg.iso2}_{vintage}_{lang}.pdf"
    typst.compile(str(work / "main.typ"), output=str(pdf), root=str(work),
                  sys_inputs={"payload": json.dumps(payload, ensure_ascii=False)})
    return pdf
