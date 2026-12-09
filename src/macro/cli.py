"""CLI: `macro fetch CL`, `macro status CL`, `macro show CL cpi_yoy`, `macro bcch-search IMACEC`."""

from __future__ import annotations

import os
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from .config import ROOT, load_country
from .ingest import fetch_all
from .store import Store

app = typer.Typer(add_completion=False, help="Pipeline de informes macroeconómicos.")
console = Console()


def _load_dotenv(path: Path = ROOT / ".env") -> None:
    if path.exists():
        for line in path.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"'))


_load_dotenv()


@app.command()
def fetch(country: str = typer.Argument("CL"),
          only: list[str] = typer.Option(None, "--only", "-o", help="IDs de indicadores")) -> None:
    """Descarga todos los indicadores del país y los guarda en el almacén."""
    cfg = load_country(country)
    store = Store()
    t = Table(title=f"Ingesta — {cfg.meta['name_es']}")
    for c in ("indicador", "estado", "fuente", "obs", "último", "notas"):
        t.add_column(c)
    with console.status("Descargando…"):
        results = fetch_all(cfg, store, only)
    for r in results:
        color = "green" if r.status == "ok" else "red"
        t.add_row(r.indicator, f"[{color}]{r.status}[/]", r.source or "-", str(r.n_obs),
                  r.last_period or "-", r.message[:70])
    console.print(t)
    failed = [r for r in results if r.status != "ok"]
    if failed:
        console.print(f"[yellow]{len(failed)} indicador(es) sin datos.[/]")


@app.command()
def status(country: str = typer.Argument("CL")) -> None:
    """Resumen de lo que hay en el almacén (última vintage por indicador)."""
    df = Store().summary(country.upper())
    console.print(df.to_string(index=False) if not df.empty else "Almacén vacío. Ejecuta `macro fetch`.")


@app.command()
def show(country: str, indicator: str, n: int = typer.Option(12, "-n")) -> None:
    """Muestra las últimas N observaciones de un indicador."""
    console.print(Store().series(country.upper(), indicator).tail(n).to_string(index=False))


@app.command()
def check(country: str = typer.Argument("CL"),
          show_ok: bool = typer.Option(False, "--all", help="Mostrar también controles OK")) -> None:
    """Controles de calidad: actualidad, huecos, atípicos y contraste entre fuentes."""
    from .quality import run_checks, save_report

    cfg = load_country(country)
    checks = run_checks(cfg, Store())
    path = save_report(cfg, checks)
    t = Table(title=f"Calidad de datos — {cfg.meta['name_es']}")
    for c in ("control", "objetivo", "estado", "detalle"):
        t.add_column(c, overflow="fold")
    colors = {"ok": "green", "warn": "yellow", "fail": "red"}
    for c in checks:
        if show_ok or c.status != "ok" or c.kind == "cross_source":
            t.add_row(c.kind, c.target, f"[{colors[c.status]}]{c.status}[/]", c.detail)
    console.print(t)
    n = {s: sum(c.status == s for c in checks) for s in colors}
    console.print(f"ok={n['ok']}  warn={n['warn']}  fail={n['fail']}  →  {path}")


@app.command()
def analyze(country: str = typer.Argument("CL")) -> None:
    """Corre el análisis y genera data/facts/<país>_<fecha>.json (fuente única de cifras)."""
    from .facts import build_facts, save_facts

    cfg = load_country(country)
    with console.status("Analizando…"):
        facts = build_facts(cfg, Store())
    path = save_facts(cfg, facts)
    t = Table(title=f"Cifras clave — {cfg.meta['name_es']}")
    for col in ("id", "valor", "unidad", "período", "descripción"):
        t.add_column(col, overflow="fold")
    for k, f in facts["facts"].items():
        t.add_row(k, f"{f['value']:.{f['decimals']}f}", f["unit"], f["period"], f["label_es"])
    console.print(t)
    rf = facts["models"]["reaction_function"]
    console.print(f"Función de reacción {rf['sample']}: ρ={rf['rho']}, β_π={rf['beta_pi']}, "
                  f"β_y={rf['beta_y']}, neutral implícita={rf['implied_neutral_nominal']}%, R²={rf['r2']}")
    console.print(f"→ {path}")


@app.command()
def report(country: str = typer.Argument("CL"),
           lang: str = typer.Option("es,en", "--lang", help="Idiomas separados por coma"),
           narrative: str = typer.Option(None, "--narrative", help="rules | llm (por defecto: config report.narrative)"),
           ) -> None:
    """Genera el informe PDF por idioma desde data/facts/<país>_latest.json (correr `analyze` antes)."""
    import json

    from .config import DATA_DIR
    from .report.build import build_report

    cfg = load_country(country)
    path = DATA_DIR / "facts" / f"{cfg.iso2}_latest.json"
    if not path.exists():
        raise typer.Exit("No hay facts.json: ejecuta `macro analyze` primero.")
    facts = json.loads(path.read_text())
    rcfg = cfg.report or {}
    mode = narrative or rcfg.get("narrative", "rules")
    client = None
    if mode == "llm":
        from .report.llm import make_client

        client = make_client(rcfg.get("llm", {}))
    for lg in [x.strip() for x in lang.split(",") if x.strip()]:
        with console.status(f"Generando informe ({lg}, narrativa: {mode})…"):
            pdf = build_report(cfg, facts, lg, llm_client=client)
        console.print(f"[green]{lg}[/] → {pdf}")
        audit = pdf.parent / "build" / pdf.stem / "llm_audit.json"
        if client is not None and audit.exists():
            secs = json.loads(audit.read_text())["sections"]
            fb = [k for k, v in secs.items() if v["source"] != "llm"]
            console.print(f"   LLM: {len(secs) - len(fb)}/{len(secs)} secciones" + (f"; por reglas: {fb}" if fb else ""))
    if client is not None:
        console.print(f"Uso LLM ({client.model}): {client.usage}")


@app.command()
def web(country: str = typer.Argument("CL"),
        narrative: str = typer.Option(None, "--narrative", help="rules | llm (por defecto: config report.narrative)")) -> None:
    """Exporta cifras, series y narrativa validada a web/src/data/ (luego: cd web && npm run build)."""
    import json

    from .config import DATA_DIR
    from .web import export_web

    cfg = load_country(country)
    facts = json.loads((DATA_DIR / "facts" / f"{cfg.iso2}_latest.json").read_text())
    mode = narrative or (cfg.report or {}).get("narrative", "rules")
    client = None
    if mode == "llm":
        from .report.llm import make_client

        client = make_client(cfg.report.get("llm", {}))
    with console.status(f"Exportando datos web (narrativa: {mode})…"):
        paths = export_web(cfg, facts, llm_client=client)
    for p in paths:
        console.print(f"→ {p}")
    if client is not None:
        console.print(f"Uso LLM: {client.usage}")


@app.command()
def summary(country: str = typer.Argument("CL"),
            published: str = typer.Option(None, "--published", help="JSON de datos publicado (web/src/data/<país>_data.json de la rama base)"),
            out: str = typer.Option(None, "--out", help="Archivo Markdown de salida"),
            run_url: str = typer.Option(None, "--run-url")) -> None:
    """Resumen Markdown de la actualización (cuerpo del PR de aprobación)."""
    import json
    from pathlib import Path

    from .config import DATA_DIR, ROOT
    from .summary import build_summary

    cfg = load_country(country)
    new = json.loads((DATA_DIR / "facts" / f"{cfg.iso2}_latest.json").read_text())
    old = json.loads(Path(published).read_text()) if published and Path(published).exists() else None
    audits = {lg: ROOT / "reports" / "build" / f"{cfg.iso2}_{new['meta']['vintage']}_{lg}" / "llm_audit.json"
              for lg in ("es", "en")}
    md = build_summary(new, old, audits, run_url)
    if out:
        Path(out).write_text(md)
    console.print(md)


@app.command("bcch-search")
def bcch_search(text: str, frequency: str = "MONTHLY") -> None:
    """Busca códigos de series en la API BDE del Banco Central de Chile (requiere credenciales)."""
    from .sources.others import BCCh

    from .sources.base import SourceError

    if not BCCh.available():
        raise typer.Exit("Faltan credenciales BCCh: BCCH_TOKEN (o BCCH_USER / BCCH_PASS) en entorno o .env")
    try:
        d = BCCh().call(function="SearchSeries", frequency=frequency)
    except SourceError as e:
        raise typer.Exit(str(e)) from None
    for s in d.get("SeriesInfos", []):
        if text.lower() in (s.get("spanishTitle", "") + s.get("englishTitle", "")).lower():
            console.print(f"{s['seriesId']}  |  {s['spanishTitle']}  |  {s['lastObservation']}")


if __name__ == "__main__":
    app()
