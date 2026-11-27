"""Narrativa asistida por LLM con cifras garantizadas (Paso 5).

Por sección y por idioma (sin cruzar idiomas):
  1. GENERACIÓN: el LLM recibe el borrador por reglas del MISMO idioma (hechos y juicios correctos), la tabla de
     cifras permitidas con ids y la guía de estilo. Reescribe la sección usando MARCADORES en lugar de cifras:
     {{id}}, {{id|abs}} (valor absoluto), {{id|sign}} (con signo), {{id@period}} / {{id@short}} (período).
  2. RENDER + VALIDACIÓN DETERMINISTA: los marcadores se reemplazan con `Fmt`; ids desconocidos o cualquier dígito
     escrito por el LLM invalidan el intento. Se valida contra un `Fmt` nuevo, de modo que el LLM no pueda
     "colar" una cifra copiada del borrador.
  3. REVISIÓN: una llamada independiente compara el texto final con la tabla de cifras y el borrador y lista
     contradicciones (dirección, comparación con meta/umbral, período, atribución, hechos no respaldados).
  4. Si hay errores o reparos, se regenera con esa retroalimentación (máx. `max_rounds`); si no se logra un texto
     limpio, se usa el texto por reglas. Todo queda en un registro de auditoría.
Las respuestas se guardan en caché por hash de la entrada (reproducibilidad y costo).
"""

from __future__ import annotations

import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

from ..config import DATA_DIR
from .fmt import Fmt, UnknownFact, validate_text
from .llm import LLMClient, LLMError

PROMPT_VERSION = "2026-11-27.1"
PLACEHOLDER = re.compile(r"\{\{\s*([a-z0-9_]+)\s*(?:\|\s*(abs|sign)\s*)?(?:@\s*(period|short)\s*)?\}\}")
CACHE_DIR = DATA_DIR / "narrative_cache"

# --------------------------------------------------------------------------------------------- prompts
# Redactados por separado en cada idioma (no son traducciones mecánicas entre sí).
PROMPTS = {
    "es": {
        "writer": """Eres el economista jefe de un centro de análisis independiente y redactas, en español de Chile, \
una sección de un informe de política monetaria sobre Chile. Recibes un BORRADOR correcto pero mecánico y una TABLA \
DE CIFRAS. Tu tarea: reescribir la sección con mejor hilo argumental, transiciones naturales e interpretación \
económica prudente, como en un Informe de Política Monetaria de un banco central.

Reglas inviolables:
1. NUNCA escribas cifras con dígitos (ni años, ni porcentajes, ni montos). Toda cifra va como marcador de la tabla:
   {{id}} valor con unidad; {{id|abs}} valor absoluto (úsalo tras verbos como "cayó", "bajó"); {{id|sign}} con signo;
   {{id@period}} período largo ("tercer trimestre de 2026"); {{id@short}} período corto.
   Las palabras de horizonte que forman parte de un nombre se escriben en letras ("a veintitrés meses").
2. Solo usa ids que aparecen en la tabla.
3. Los hechos, direcciones (subió/bajó), comparaciones (sobre/bajo la meta) y juicios del borrador son correctos: \
no los contradigas ni los exageres. Puedes reordenar, fusionar y omitir detalles menores.
4. No agregues hechos externos (noticias, eventos, causas específicas, decisiones de autoridades) que no estén en \
el borrador o la tabla. La interpretación económica general está permitida si se presenta con prudencia.
5. Mantén aproximadamente la extensión del borrador ({n_par} párrafos).
Guía de estilo:
{style}

Responde SOLO en json con la forma: {"paragraphs": ["párrafo 1", "párrafo 2"]}""",
        "summary": """Eres el economista jefe de un centro de análisis independiente. Redacta en español de Chile los \
MENSAJES PRINCIPALES de un informe de política monetaria sobre Chile: {n_par} viñetas, una o dos oraciones cada una, \
de lo más importante a lo menos importante. Usa el BORRADOR (correcto) y la TABLA DE CIFRAS. Mismas reglas \
inviolables: cifras SOLO como marcadores {{id}}, {{id|abs}}, {{id|sign}}, {{id@period}}, {{id@short}}; solo ids de \
la tabla; no contradigas direcciones ni juicios del borrador; sin hechos externos.
Guía de estilo:
{style}

Responde SOLO en json: {"paragraphs": ["viñeta 1", "viñeta 2"]}""",
        "reviewer": """Eres revisor de un informe económico en español. Recibes un TEXTO FINAL (con cifras ya \
insertadas), el BORRADOR de referencia (hechos correctos) y la TABLA DE CIFRAS oficial. Señala SOLO errores \
concretos del texto final:
- dirección equivocada (dice que subió y bajó, o al revés);
- comparación falsa (sobre/bajo la meta, mayor/menor que otra cifra);
- cifra atribuida a un concepto o período distinto del que indica la tabla;
- hecho, causa o evento no respaldado por el borrador o la tabla;
- contradicción con un juicio del borrador.
No señales cuestiones de estilo. Responde SOLO en json: {"issues": [{"cita": "...", "problema": "..."}]} \
(lista vacía si no hay errores).""",
        "feedback": "El intento anterior fue rechazado. Corrige estos problemas y vuelve a escribir la sección completa:",
    },
    "en": {
        "writer": """You are chief economist at an independent research house, writing one section of a monetary \
policy report on Chile in clear international English. You receive a DRAFT that is factually correct but \
mechanical, and a FACT TABLE. Rewrite the section with a better argument, natural transitions and careful economic \
interpretation, in the style of a central bank's monetary policy report.

Hard rules:
1. NEVER write numbers as digits (no years, percentages or amounts). Every number must be a placeholder from the table:
   {{id}} value with unit; {{id|abs}} absolute value (use after verbs such as "fell", "declined"); {{id|sign}} signed;
   {{id@period}} long period ("the third quarter of 2026"); {{id@short}} short period.
   Horizon words that are part of a name are spelled out ("twenty-three months ahead").
2. Use only ids that appear in the table.
3. The draft's facts, directions (rose/fell), comparisons (above/below target) and judgments are correct: do not \
contradict or overstate them. You may reorder, merge and drop minor details.
4. Do not add outside facts (news, events, specific causes, policy decisions) that are not in the draft or the \
table. General economic interpretation is allowed if hedged.
5. Keep roughly the draft's length ({n_par} paragraphs).
Style guide:
{style}

Reply ONLY in json shaped as: {"paragraphs": ["paragraph 1", "paragraph 2"]}""",
        "summary": """You are chief economist at an independent research house. Write the KEY MESSAGES of a monetary \
policy report on Chile in English: {n_par} bullets, one or two sentences each, most important first. Use the DRAFT \
(correct) and the FACT TABLE. Same hard rules: numbers ONLY as placeholders {{id}}, {{id|abs}}, {{id|sign}}, \
{{id@period}}, {{id@short}}; only ids from the table; do not contradict the draft's directions or judgments; no \
outside facts.
Style guide:
{style}

Reply ONLY in json: {"paragraphs": ["bullet 1", "bullet 2"]}""",
        "reviewer": """You review an economic report written in English. You receive a FINAL TEXT (numbers already \
inserted), the reference DRAFT (correct facts) and the official FACT TABLE. Flag ONLY concrete errors in the final text:
- wrong direction (says it rose when it fell, or vice versa);
- false comparison (above/below target, larger/smaller than another figure);
- a number attributed to a concept or period other than the one in the table;
- a fact, cause or event not supported by the draft or the table;
- a contradiction of one of the draft's judgments.
Do not flag style. Reply ONLY in json: {"issues": [{"quote": "...", "problem": "..."}]} (empty list if none).""",
        "feedback": "The previous attempt was rejected. Fix these problems and rewrite the whole section:",
    },
}


def _style(lang: str) -> str:
    return resources.files("macro.report").joinpath(f"style/{lang}.md").read_text(encoding="utf-8")


def fact_table(facts: dict, lang: str) -> list[dict]:
    """Tabla de cifras permitidas, formateada en el idioma (con un Fmt aparte: no cuenta como emitido)."""
    f = Fmt(facts, lang)
    rows = []
    for fid, x in facts.items():
        try:
            rows.append({"id": fid, "label": x.get(f"label_{lang}", fid), "value": f.v(fid),
                         "period": f.period_label(str(x["period"]))})
        except (KeyError, ValueError, TypeError):
            continue
    return rows


def render(text: str, f: Fmt) -> tuple[str, list[str]]:
    """Reemplaza marcadores con cifras formateadas. Devuelve (texto, errores)."""
    errors = []

    def sub(m):
        fid, mode, per = m.group(1), m.group(2), m.group(3)
        try:
            if per:
                return f.period(fid, short=(per == "short"))
            return f.v(fid, absolute=(mode == "abs"), sign=(mode == "sign"))
        except UnknownFact:
            errors.append(f"id desconocido: {fid}")
            return "⟨?⟩"

    out = PLACEHOLDER.sub(sub, text)
    if "{{" in out or "}}" in out:
        errors.append("marcador mal formado")
    return out, errors


@dataclass
class SectionResult:
    key: str
    paragraphs: list[str]
    source: str                      # "llm" | "rules"
    rounds: list[dict] = field(default_factory=list)
    used_ids: set[str] = field(default_factory=set)
    emitted: set[str] = field(default_factory=set)


def _cache_key(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:24]


def rewrite_section(client: LLMClient, facts: dict, lang: str, key: str, title: str, draft: list[str],
                    table: list[dict], kind: str = "writer", max_rounds: int = 3, use_cache: bool = True) -> SectionResult:
    P = PROMPTS[lang]
    # sustitución explícita (no str.format): los marcadores {{id}} deben llegar literales al modelo
    system = P[kind].replace("{style}", _style(lang)).replace("{n_par}", str(len(draft)))
    base_user = {"section": title, "draft": draft, "fact_table": table}
    ck = _cache_key(PROMPT_VERSION, client.model, lang, kind, title, draft, table)
    cache = CACHE_DIR / f"{ck}.json"
    if use_cache and cache.exists():
        cached = json.loads(cache.read_text())
        f = Fmt(facts, lang)
        paras = [render(p, f)[0] for p in cached["placeholders"]]
        return SectionResult(key, paras, "llm", cached["rounds"] + [{"cache": ck}], f.used_ids, f.emitted)

    rounds, feedback = [], None
    for r in range(max_rounds):
        user = dict(base_user)
        if feedback:
            user["rejected_attempt"] = feedback["text"]
            user["problems"] = f"{P['feedback']} " + json.dumps(feedback["problems"], ensure_ascii=False)
        try:
            out = client.complete_json(system, json.dumps(user, ensure_ascii=False))
            raw = [str(p) for p in out.get("paragraphs", []) if str(p).strip()]
        except (LLMError, AttributeError) as e:
            rounds.append({"round": r, "error": str(e)[:200]})
            continue
        f = Fmt(facts, lang)
        paras, errs = [], []
        for p in raw:
            t, e = render(p, f)
            paras.append(t)
            errs += e
        if not raw:
            errs.append("sin párrafos")
        bad = validate_text(" ".join(paras), f)
        if bad:
            errs.append(f"cifras escritas sin marcador: {bad[:8]}")
        if errs:
            rounds.append({"round": r, "stage": "validation", "problems": errs})
            feedback = {"text": raw, "problems": errs}
            continue
        try:
            rev = client.complete_json(P["reviewer"], json.dumps(
                {"final_text": paras, "draft": draft, "fact_table": table}, ensure_ascii=False))
            issues = rev.get("issues", []) if isinstance(rev, dict) else []
        except LLMError as e:
            rounds.append({"round": r, "stage": "review", "error": str(e)[:200]})
            feedback = None
            continue
        rounds.append({"round": r, "stage": "review", "issues": issues})
        if issues:
            feedback = {"text": raw, "problems": issues}
            continue
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps({"placeholders": raw, "rounds": rounds, "model": client.model,
                                     "prompt_version": PROMPT_VERSION}, ensure_ascii=False, indent=1))
        return SectionResult(key, paras, "llm", rounds, f.used_ids, f.emitted)
    return SectionResult(key, list(draft), "rules", rounds)


def enhance_payload(payload: dict, facts_all: dict, lang: str, client: LLMClient, f_rules: Fmt,
                    workers: int = 8, use_cache: bool = True) -> dict:
    """Reescribe resumen y secciones; integra cifras emitidas al Fmt del informe; devuelve auditoría."""
    facts = facts_all["facts"]
    table = fact_table(facts, lang)
    jobs = [("summary", payload["labels"]["summary"], payload["summary"], "summary")]
    jobs += [(s["id"], s["title"], s["paragraphs"], "writer") for s in payload["sections"]]
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {k: ex.submit(rewrite_section, client, facts, lang, k, t, d, table, kind, 3, use_cache)
                for k, t, d, kind in jobs}
        res = {k: fu.result() for k, fu in futs.items()}
    audit = {}
    for k, r in res.items():
        if r.source == "llm":
            f_rules.emitted |= r.emitted
            f_rules.used_ids |= r.used_ids
            if k == "summary":
                payload["summary"] = r.paragraphs
            else:
                next(s for s in payload["sections"] if s["id"] == k)["paragraphs"] = r.paragraphs
        audit[k] = {"source": r.source, "rounds": r.rounds}
    payload["narrative_meta"] = {"engine": "llm", "model": client.model, "prompt_version": PROMPT_VERSION,
                                 "sections": {k: v["source"] for k, v in audit.items()}}
    return audit


def save_audit(audit: dict, path: Path, usage: dict | None = None) -> None:
    path.write_text(json.dumps({"sections": audit, "usage": usage}, ensure_ascii=False, indent=1, default=str))
