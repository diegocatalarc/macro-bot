# macro-bot — contexto para Claude

Proyecto: pipeline de informes macroeconómicos estilo banco central independiente (piloto Chile).
Entregables: informe PDF + web profunda, **en español e inglés generados por separado** (nunca traducir
el texto de un idioma al otro; ambos parten de `facts.json` con guías de estilo propias).
Nivel analítico pedido: "lo más serio posible" (QPM semiestructural, Kalman, HLW, DFM nowcast, BVAR fan charts).
El usuario conversa en español.

## Reglas
- **Antes de usar cualquier API** (nueva, o ante un error de autenticación o un formato inesperado), leer primero la
  documentación oficial vigente de la entidad que la publica: endpoint, autenticación, activación, parámetros,
  formato de respuesta y límites. No asumir de memoria cómo funciona. Documentar en este archivo la URL consultada.
  - BCCh: https://si3.bcentral.cl/estadisticas/Principal1/Web_Services/acceso_api.html y `.../documentacion.html`
    (la API debe activarse manualmente una vez en https://si3.bcentral.cl/Siete/ES/Siete/API; acepta API Key Token
    `token=` o, para usuarios antiguos, `user`/`pass`; puede responder en Latin-1).
- Toda cifra en textos debe venir de `data/facts/<país>_latest.json` (ids estables). Nada inventado.
- Credenciales BCCh solo vía variable de entorno `BCCH_TOKEN` (API Key Token; respaldo `BCCH_USER` / `BCCH_PASS`) o `.env` (ignorado). Nunca pedirlas en el chat ni escribirlas en archivos versionados.
- No poner códigos de series BCCh de memoria: verificarlos con `uv run macro bcch-search <texto>` antes de añadirlos a `config/countries/CL.yaml`.
- Fuentes de respaldo públicas se mantienen en `sources:` detrás de `bcch` (orden = prioridad).
- Tests: `uv run pytest`. Mantenerlos en verde antes de cada commit.

## Comandos
`uv run macro fetch CL` · `check CL` · `analyze CL` · `report CL [--lang es,en] [--narrative rules|llm]` · `web CL` (luego `cd web && npm install && npm run build`) · `status CL` · `show CL <id> -n 12` · `bcch-search <texto> [--frequency MONTHLY|QUARTERLY|DAILY]`

## Estado (ver README → Hoja de ruta)
Hecho: pasos 1, 2a, 2b, 3a, 3b, 4, 5, 6. El almacén `data/warehouse.duckdb` no está versionado: correr `macro fetch CL` en una sesión nueva.

### Notas del Paso 2b (2026-11-27)
- 41 de 62 indicadores vienen del BCCh; respaldos BIS/OCDE quedan detrás (con `scale: 0.001` en OCDE: millones → miles de millones).
- Series diarias BCCh se agregan con `agg` (`last` para TPM y encuestas EOF; `mean` para dólar y bonos). Con `mean` se excluye el mes en curso (promedio parcial).
- Subyacente: con la canasta 2023 el BCCh usa **IPC sin volátiles** (G073.IPCSV, desde 1998). El IPC SAE oficial INE empalmado solo parte en 2009-12.
- Confirmado con BCCh: PIB s.a. 2026-Q3 −1,80% t/t (−2,15% a/a s.a.; −1,09% a/a serie original); consumo de gobierno 2026-Q1 +6,83% t/t (+6,6% era la diferencia log).
- Función de reacción con expectativas usa EEE a 11 meses: la de 23 meses está anclada (σ≈0,12 pp en 2002–2019) y deja β_π sin identificar.

### Notas del Paso 3b (2026-11-27) — módulos en `src/macro/analysis/`, cifras en `facts_models.py`
- `kalman.py`: filtro/suavizador propio (datos faltantes, intercepto variable). Test contra statsmodels.
- `rstar.py` (HLW adaptado): con z paseo aleatorio y MV, a_r→0 y r* no se identifica (r* final entre +2 y −9 según λ_z,
  verosimilitud plana; crítica de Buncic 2022). Solución: moda posterior con priors (`analysis.rstar.priors`) y z AR(1) con
  ρ=0,95 (anclaje de economía abierta). Se reporta la grilla de sensibilidad a λ_g/λ_z (`models.hlw.sensitivity`).
- `qpm.py`: QPM BKL con expectativas racionales (solver Binder-Pesaran, verifica residuo y radio espectral). Separar inflación
  subyacente (IPC sin volátiles) de un componente volátil AR(1) fue clave: sin eso el ruido de alimentos/energía se propagaba
  como persistente y los fan charts explotaban. r_ss y g_ss se estiman (si se fijan, r̄ sigue al supuesto).
- `bvar.py`: BVAR de estado estacionario de Villani (Gibbs). El BVAR en niveles (BGR 2010) se descartó: raíces ≈1 y la
  inflación no volvía a la meta. Priors de largo plazo en `analysis.bvar.steady_state`.
- `nowcast.py`: DFM de statsmodels con 2 bloques (real/financiero). Con un factor global el PIB no cargaba (≈−0,07).
  RMSE pseudo fuera de muestra 0,21 vs AR(1) 1,12 (con el trimestre completo de IMACEC; sin datos del trimestre es ≈ arrastre).
- `r_star_real: estimated` → las reglas de Taylor usan el promedio de HLW, QPM, BVAR y EEE.
- `macro analyze CL` tarda ~90 s (la grilla HLW es lo más caro).

### Notas del Paso 4 (2026-11-27) — `src/macro/report/`
- Typst vía el paquete PyPI `typst` (sin Quarto: no está instalado y solo envolvería a Typst). Fuente Inter.
- `narrative_es.py` / `narrative_en.py`: redacción independiente por idioma (guías en `report/style/`). Las frases
  cualitativas (anclada, neutral, lideraron la caída…) se deciden con umbrales sobre los datos, nunca fijas.
- `fmt.py`: toda cifra del texto pasa por `Fmt` (formato por idioma); `validate_text` rechaza cualquier dígito no
  emitido por `Fmt` salvo números definicionales (horizontes "23 meses", "68%", años de citas). Si falla, no hay PDF.
- `charts.py`: paleta dataviz validada (modo claro), etiquetas directas + leyenda; datos desde `facts.json["series"]`.
- `templates/report.typ`: solo maquetación; el contenido llega como JSON (`sys.inputs.payload`).
- Salida: `reports/<país>_<vintage>_<lang>.pdf` (intermedios en `reports/build/`, ignorados).

### Notas del Paso 5 (2026-11-27) — `report/llm.py`, `report/llm_narrative.py`
- Proveedor: DeepSeek (docs https://api-docs.deepseek.com/), modelo `deepseek-v4-pro`, razonamiento `high`, modo JSON.
  Credencial: `DEEPSEEK_API_KEY`; en la nube la inyecta el proxy (no hay variable; el código envía un marcador).
- El LLM NO escribe cifras: usa marcadores `{{id}}`, `{{id|abs}}`, `{{id|sign}}`, `{{id@period}}`, `{{id@short}}` que
  `Fmt` reemplaza. Se valida contra un `Fmt` nuevo (no puede copiar una cifra del borrador). Luego un revisor LLM
  independiente busca contradicciones con las cifras y el borrador; reintentos con retroalimentación (máx. 3) y, si
  no pasa, la sección queda con el texto por reglas. Auditoría en `reports/build/<...>/llm_audit.json`.
- Cada idioma con sus prompts y llamadas propias; ningún prompt recibe texto del otro idioma.
- Caché en `data/narrative_cache/` (hash de prompt, modelo, borrador y tabla de cifras). `PROMPT_VERSION` invalida.
- Config `report.narrative` en CL.yaml (llm por defecto); `--narrative rules` para generar sin red.

### Notas del Paso 6 (2026-11-27) — `web/` (Astro 7 + Observable Plot 0.6.19)
- Docs consultadas: docs.astro.build (v7: i18n con `prefixDefaultLocale`, scripts procesados, salida estática).
  observablehq.com respondió 429: la API de Plot se verificó en las definiciones de tipos del paquete (`src/*.d.ts`).
- `macro web CL` exporta a `web/src/data/`: `CL_es.json`/`CL_en.json` (narrativa validada, misma que el PDF, LLM desde caché)
  y `CL_data.json` (facts, series, modelos, calidad, catálogo). La web no calcula ni redacta. También copia descargas
  a `web/public/data/` (JSON/CSV) y los PDF a `web/public/pdf/` (ignorado).
- Páginas: `/es/` `/es/modelos/` `/es/datos/` y `/en/` `/en/models/` `/en/data/`. Textos de interfaz por idioma en
  `src/i18n/ui.js` (sin cifras). Gráficos: `src/lib/specs.js` (qué datos) + `src/lib/render.js` (cómo): cruz que se ajusta
  al período, un tooltip con todas las series (textContent), teclado, tabla de datos bajo cada gráfico, modo oscuro
  con paleta validada, recorte cuando la escala es fija.
- Los períodos de facts.json son fechas o códigos neutros (`8q`, `est`, `assumption`) que cada idioma traduce (test).

### Notas de publicación (2026-12-09) — `.github/workflows/`
- Docs consultadas: docs.astro.build/en/guides/deploy/github, docs.github.com (Pages con Actions, eventos schedule/
  workflow_dispatch, GITHUB_TOKEN), docs.astral.sh/uv/guides/integration/github. Versiones: checkout@v7, setup-node@v7,
  cache@v6, withastro/action@v6, deploy-pages@v5, setup-uv fijado por SHA (v10.4.0).
- `update.yml` (día 10, 12:37 UTC, o manual) → PR con `macro summary` como cuerpo; `pages.yml` (merge) → Pages + release.
  Los eventos de GITHUB_TOKEN no disparan otros workflows: por eso los tests corren dentro de `update.yml`.
- Web con `base` desde `BASE_PATH` (Pages: `/macro-bot`); enlaces internos siempre con `url()` de `web/src/lib/paths.js`.
- En los runners se instala `fonts-inter` (apt) para el PDF y los gráficos.

## Próximo: Paso 7 — multi-país (otro YAML de país) y app de escenarios (Streamlit) para operar supuestos.

