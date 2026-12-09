"""Resumen para revisar una actualización (cuerpo del pull request mensual).

Compara las cifras clave de la nueva vintage con las publicadas (web/src/data/<país>_data.json de la rama base) y
lista controles de calidad y el origen del texto (LLM o reglas) por sección. Toda cifra sale de facts.json vía `Fmt`.
"""

from __future__ import annotations

import json
from pathlib import Path

from .report.fmt import Fmt

KEY_IDS = ["gdp_qoq", "gdp_yoy_nsa", "nowcast_gdp_qoq", "output_gap_qpm", "unemployment", "cpi_yoy", "cpi_core_yoy",
           "infl_exp_eee_23m", "tpm", "real_rate_exante", "r_star_estimate", "proj_qpm_cpi_yoy_h8",
           "proj_bvar_cpi_yoy_h8", "proj_qpm_tpm_h4", "usdclp"]


def build_summary(new: dict, old: dict | None, audits: dict[str, Path] | None = None, run_url: str | None = None) -> str:
    fn, fo = Fmt(new["facts"], "es"), Fmt(old["facts"], "es") if old else None
    v_new = new["meta"]["vintage"]
    v_old = old["meta"]["vintage"] if old else "—"
    lines = [f"## Actualización {new['meta']['country']} · vintage {v_new}", "",
             f"Versión publicada actualmente: **{v_old}**. Al aprobar (merge) este pull request se publica la web y se "
             "crea un release con los PDF y las cifras.", "",
             "### Cifras clave", "", "| Cifra | Período | Nueva | Publicada |", "|---|---|---|---|"]
    for k in KEY_IDS:
        if k not in new["facts"]:
            continue
        f = new["facts"][k]
        prev = fo.v(k) if fo and k in old["facts"] else "—"
        prev_p = fo.period(k, short=True) if fo and k in old["facts"] else ""
        cur = fn.v(k)
        mark = "" if prev == cur and prev_p == fn.period(k, short=True) else " ◆"
        lines.append(f"| {f['label_es']} | {fn.period(k, short=True)} | {cur}{mark} | {prev} {prev_p} |")
    lines += ["", "◆ = cambió respecto de lo publicado.", ""]
    q = new["quality"]["summary"]
    lines += ["### Calidad de datos", "", f"Correctos {q['ok']} · advertencias {q['warn']} · fallas {q['fail']}", ""]
    fails = [i for i in new["quality"]["issues"] if i["status"] == "fail"]
    for i in fails[:10]:
        lines.append(f"- ❌ {i['kind']} · {i['target']}: {i['detail']}")
    if audits:
        lines += ["", "### Redacción", ""]
        for lang, path in audits.items():
            if path.exists():
                secs = json.loads(path.read_text())["sections"]
                rules = [k for k, v in secs.items() if v["source"] != "llm"]
                lines.append(f"- {lang}: {len(secs) - len(rules)}/{len(secs)} secciones por LLM"
                             + (f"; por reglas (no pasaron los controles): {', '.join(rules)}" if rules else ""))
            else:
                lines.append(f"- {lang}: texto por reglas (sin LLM)")
    lines += ["", "### Cómo revisar", "",
              "- Descarga los PDF de `reports/` desde la pestaña *Files changed* (o los artefactos del run).",
              "- Si algo no está bien, cierra el PR sin hacer merge: no se publica nada."]
    if run_url:
        lines += ["", f"Run: {run_url}"]
    return "\n".join(lines) + "\n"
