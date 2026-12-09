"""Empaqueta web/dist (6 páginas) en una sola página autocontenida (vistas por #hash), apta para publicarse como
página privada sin servidor. Uso: python web/scripts/pack_artifact.py salida.html"""
import json, re, sys
from pathlib import Path

DIST = Path(__file__).resolve().parents[1] / "dist"   # web/dist (correr después de `npm run build`)
OUT = Path(sys.argv[1])
VIEWS = [("es", "es/index.html", "es", "report"), ("es-modelos", "es/modelos/index.html", "es", "models"),
         ("es-datos", "es/datos/index.html", "es", "data"), ("en", "en/index.html", "en", "report"),
         ("en-models", "en/models/index.html", "en", "models"), ("en-data", "en/data/index.html", "en", "data")]
NAV = {"es": [("es", "Informe"), ("es-modelos", "Modelos"), ("es-datos", "Datos")],
       "en": [("en", "Report"), ("en-models", "Models"), ("en-data", "Data")]}
OTHER = {"es": "es", "es-modelos": "en-models", "es-datos": "en-data", "en": "en", "en-models": "es-modelos", "en-data": "es-datos"}

css = next((DIST / "_astro").glob("*.css")).read_text()
bundle = next((DIST / "_astro").glob("render.*.js")).read_text()
m = re.search(r"export\{(\w+) as \w+\};?\s*$", bundle)
assert m, "no se encontró el export del bundle"
bundle = bundle[: m.start()] + f"window.__mountCharts={m.group(1)};"
assert "import" not in bundle[:200]

def body_of(html):
    main = re.search(r"<main><div class=\"wrap\">(.*)</div></main>", html, re.S).group(1)
    footer = re.search(r"<p class=\"disclaimer\">(.*?)</p>", html[html.index("</main>"):], re.S).group(1)
    return main, footer

views_html, footers = [], {}
for vid, path, lang, kind in VIEWS:
    html = (DIST / path).read_text()
    main, footer = body_of(html)
    # descargas y enlaces a archivos no funcionan dentro de un Artifact: se quitan
    main = re.sub(r"\s*·\s*<a href=\"/pdf/[^\"]*\"[^>]*>.*?</a>", "", main)
    main = re.sub(r"<p class=\"small\">[^<]*<a href=\"/data/.*?</p>", "", main, flags=re.S)
    # ids y anclas con prefijo de vista (los dos idiomas comparten ids)
    main = re.sub(r'\bid="([^"]+)"', lambda mm: f'id="{vid}--{mm.group(1)}"', main)
    main = re.sub(r'\baria-labelledby="([^"]+)"', lambda mm: f'aria-labelledby="{vid}--{mm.group(1)}"', main)
    main = re.sub(r'href="#([^"]+)"', lambda mm: f'href="#{vid}--{mm.group(1)}"', main)
    assert 'href="/' not in main, (vid, re.findall(r'href="/[^"]*"', main)[:3])
    views_html.append(f'<section class="view" data-view="{vid}" data-lang="{lang}" lang="{lang}" hidden>{main}</section>')
    footers[vid] = footer

page_css = css + """
.wrap { padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); }
header.site { top: env(safe-area-inset-top, 0px); }
body::before { content: ""; position: fixed; inset: 0 0 auto; height: env(safe-area-inset-top, 0px); z-index: 10; background: var(--surface); }
.view h2 { scroll-margin-top: calc(72px + env(safe-area-inset-top, 0px)); }
@media (prefers-reduced-motion: reduce) { html { scroll-behavior: auto; } }
"""
router = r"""
const views = [...document.querySelectorAll(".view")];
const ids = views.map((v) => v.dataset.view);
const NAV = %NAV%, OTHER = %OTHER%, FOOT = %FOOT%;
const nav = document.getElementById("nav"), langA = document.getElementById("lang-switch"), foot = document.getElementById("foot");
const brand = document.getElementById("brand");
let current = null, mounted = false;
function show(hash, scrollTo) {
  let vid = ids.includes(hash) ? hash : null, target = null;
  if (!vid && hash) { target = document.getElementById(hash); vid = target?.closest(".view")?.dataset.view ?? null; }
  vid = vid ?? current ?? "es";
  if (vid !== current) {
    views.forEach((v) => { v.hidden = v.dataset.view !== vid; });
    current = vid;
    const lang = vid.startsWith("en") ? "en" : "es";
    document.documentElement.lang = lang;
    nav.replaceChildren(...NAV[lang].map(([h, t]) => { const a = document.createElement("a"); a.href = "#" + h; a.textContent = t;
      if (h === vid) a.setAttribute("aria-current", "page"); return a; }));
    langA.href = "#" + OTHER[vid]; langA.textContent = lang === "es" ? "English" : "Español";
    brand.href = "#" + lang; brand.textContent = lang === "es" ? "Chile · Informe macro independiente" : "Chile · Independent macro report";
    foot.textContent = FOOT[vid];
    if (!mounted) { window.__mountCharts(); mounted = true; } else { window.dispatchEvent(new Event("themechange")); }
    if (!target) window.scrollTo(0, 0);
  }
  if (target) target.scrollIntoView();
}
window.addEventListener("hashchange", () => show(decodeURIComponent(location.hash.slice(1))));
show(decodeURIComponent(location.hash.slice(1)));
// filtro de la tabla de cifras (una por idioma)
document.querySelectorAll("input.filter").forEach((input) => {
  const rows = [...input.closest(".view").querySelectorAll("table[id$='--facts'] tbody tr")];
  input.addEventListener("input", () => { const q = input.value.trim().toLowerCase();
    rows.forEach((r) => { r.hidden = q !== "" && !r.dataset.q.includes(q); }); });
});
"""
router = (router.replace("%NAV%", json.dumps(NAV)).replace("%OTHER%", json.dumps(OTHER))
          .replace("%FOOT%", json.dumps(footers, ensure_ascii=False)))

page = f"""<title>Informe Macro Chile</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>{page_css}</style>
<header class="site"><div class="wrap">
  <a class="brand" id="brand" href="#es">Chile · Informe macro independiente</a>
  <nav id="nav"></nav>
  <div class="tools"><a id="lang-switch" href="#en">English</a></div>
</div></header>
<main><div class="wrap">{''.join(views_html)}</div></main>
<footer class="wrap"><p class="disclaimer" id="foot"></p></footer>
<script type="module">{bundle}
{router}</script>
"""
OUT.write_text(page)
print(OUT, len(page) // 1024, "KB")
