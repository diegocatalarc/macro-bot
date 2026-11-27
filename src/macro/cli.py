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


@app.command("bcch-search")
def bcch_search(text: str, frequency: str = "MONTHLY") -> None:
    """Busca códigos de series en la API BDE del Banco Central de Chile (requiere credenciales)."""
    from .sources.others import BCCh

    if not BCCh.available():
        raise typer.Exit("Faltan BCCH_USER / BCCH_PASS en .env")
    c = BCCh()
    d = c.get(c.base, params={"user": os.environ["BCCH_USER"], "pass": os.environ["BCCH_PASS"],
                              "function": "SearchSeries", "frequency": frequency}).json()
    for s in d.get("SeriesInfos", []):
        if text.lower() in (s.get("spanishTitle", "") + s.get("englishTitle", "")).lower():
            console.print(f"{s['seriesId']}  |  {s['spanishTitle']}  |  {s['lastObservation']}")


if __name__ == "__main__":
    app()
