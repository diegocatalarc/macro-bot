"""Exporta los datos del sitio web (Paso 6) a web/src/data/.

La web no calcula ni redacta: consume
- <país>_<lang>.json : narrativa validada del idioma (mismo `build_payload` que el PDF; con LLM sale de caché)
- <país>_data.json   : cifras (facts), series para gráficos, modelos, calidad y metadatos (sin texto narrativo)
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from .config import ROOT, CountryConfig
from .report.build import build_payload

WEB_DATA = ROOT / "web" / "src" / "data"


def _clean(x):
    if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
        return None
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_clean(v) for v in x]
    return x


def export_web(cfg: CountryConfig, facts: dict, langs=("es", "en"), llm_client=None, out: Path = WEB_DATA) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for lang in langs:
        payload, f = build_payload(facts, lang, llm_client)
        payload["used_fact_ids"] = sorted(f.used_ids)
        p = out / f"{cfg.iso2}_{lang}.json"
        p.write_text(json.dumps(_clean(payload), ensure_ascii=False))
        paths.append(p)
    data = {"meta": facts["meta"], "facts": facts["facts"], "series": facts["series"], "models": facts["models"],
            "quality": facts["quality"],
            "indicators": [{"id": i.id, "label_es": i.label_es, "label_en": i.label_en, "unit": i.unit, "freq": i.freq,
                            "block": i.block, "sources": [s.source for s in i.sources]} for i in cfg.indicators]}
    p = out / f"{cfg.iso2}_data.json"
    p.write_text(json.dumps(_clean(data), ensure_ascii=False, default=str))
    paths.append(p)
    # descargas públicas: cifras (JSON/CSV) y PDF del informe si existen
    pub = ROOT / "web" / "public"
    (pub / "data").mkdir(parents=True, exist_ok=True)
    (pub / "data" / f"{cfg.iso2}_facts.json").write_text(json.dumps(_clean(facts["facts"]), ensure_ascii=False, indent=1))
    import csv

    with open(pub / "data" / f"{cfg.iso2}_facts.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "value", "unit", "period", "source", "label_es", "label_en"])
        for k, x in facts["facts"].items():
            w.writerow([k, x["value"], x["unit"], x["period"], x["source"], x["label_es"], x["label_en"]])
    (pub / "pdf").mkdir(parents=True, exist_ok=True)
    import shutil

    for lang in langs:
        src = ROOT / "reports" / f"{cfg.iso2}_{facts['meta']['vintage']}_{lang}.pdf"
        if src.exists():
            shutil.copy(src, pub / "pdf" / src.name)
    return paths
