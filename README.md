# macro-bot

Pipeline que recopila datos macroeconómicos de un país, los analiza con herramientas de banco central
y genera (1) un informe de política monetaria estilo banco central independiente y (2) una presentación
web interactiva, en **español e inglés generados por separado** (sin traducción automática).

País piloto: **Chile**.

## Arquitectura

```
fuentes oficiales ─► ingesta ─► almacén DuckDB ─► controles de calidad ─► análisis ─► facts.json ─► narrativa ES/EN ─► informe PDF + web
(BCCh, BIS, OCDE,    (adaptadores) (con vintages)   (actualidad, huecos,  (brechas,    (fuente única
 FMI, Banco Mundial,                                  atípicos, contraste)  Taylor,      de cifras)
 FRED)                                                                      modelos)
```

## Uso

```bash
uv sync
uv run macro fetch CL       # descarga todos los indicadores
uv run macro check CL       # controles de calidad → data/quality/
uv run macro analyze CL     # análisis → data/facts/CL_latest.json
uv run macro status CL      # inventario del almacén
uv run macro show CL cpi_yoy -n 12
uv run macro report CL      # PDF en reports/ (es y en)
uv run macro web CL         # datos para la web; luego: cd web && npm install && npm run build
uv run pytest
```

Credenciales del Banco Central de Chile (API BDE, registro gratuito): API Key Token
en la variable de entorno `BCCH_TOKEN` (BDE → "Mi Cuenta" → "Apikey Token"; vence al año; antes hay que
activar el uso de la API en https://si3.bcentral.cl/Siete/ES/Siete/API). Respaldo para usuarios antiguos:
`BCCH_USER` y `BCCH_PASS`. También sirve un archivo `.env` local (ignorado por git). Sin ellas se usan las fuentes públicas.

## Publicación y operación (GitHub)

- **Web pública**: https://diegocatalarc.github.io/macro-bot/ (GitHub Pages, se despliega al aprobar una actualización).
- **Historial**: cada vintage publicada queda como *Release* (`CL-AAAA-MM-DD`) con los PDF y las cifras (JSON/CSV).

### Flujo mensual con aprobación
1. El día 10 de cada mes (o cuando quieras, desde **Actions → Actualizar informe → Run workflow**, eligiendo país,
   idiomas y redacción) GitHub corre todo el pipeline: datos → controles → modelos → PDF → web → tests.
2. El resultado llega como **pull request** con un resumen: cifras clave, qué cambió respecto de lo publicado,
   controles de calidad y qué secciones redactó el LLM. Los PDF están en *Files changed*.
3. **Merge** = publicar (web + release). **Cerrar sin merge** = no se publica nada.

### Configuración única (Settings del repositorio)
- **Pages** → *Build and deployment* → *Source*: **GitHub Actions**.
- **Actions → General → Workflow permissions**: marcar **Allow GitHub Actions to create and approve pull requests**.
- **Secrets and variables → Actions → New repository secret**:
  - `BCCH_TOKEN` (**obligatorio**): API Key Token del BCCh. Se obtiene entrando con el email y la contraseña de la BDE en
    https://si3.bcentral.cl/Siete/ES/Siete/API → "Mi Cuenta" → "Apikey Token" (vence al año; ahí mismo se renueva).
    Alternativa: `BCCH_USER` y `BCCH_PASS`. Sin credenciales el workflow se detiene: varias series solo existen en el BCCh.
  - `DEEPSEEK_API_KEY` (opcional): clave de la plataforma de DeepSeek (https://platform.deepseek.com). Sin ella, el texto
    se genera por reglas.

### Workflows
| Archivo | Cuándo | Qué hace |
|---|---|---|
| `.github/workflows/update.yml` | día 10 de cada mes, o manual | pipeline completo y PR para aprobación |
| `.github/workflows/pages.yml` | merge en `main` | despliega la web y crea el release de la vintage |
| `.github/workflows/ci.yml` | pull requests | tests y build de la web |

## Estructura

| Ruta | Contenido |
|---|---|
| `config/countries/CL.yaml` | Catálogo de indicadores (fuente primaria y respaldos), controles de calidad, parámetros de análisis |
| `src/macro/sources/` | Adaptadores: `bis`, `oecd`, `imf_weo`, `worldbank`, `fred`, `bcch` |
| `src/macro/store.py` | Almacén DuckDB en formato largo con vintages |
| `src/macro/quality.py` | Controles de calidad |
| `src/macro/analysis/` | Panel trimestral, brecha de producto (HP bilateral/unilateral, Hamilton), reglas de Taylor, función de reacción |
| `src/macro/facts.py` | Genera `facts.json` |

## Hoja de ruta

- [x] 1. Ingesta y almacén
- [x] 2a. Componentes del PIB, mercados, controles de calidad
- [x] 2b. Series del BCCh (IMACEC, PIB y componentes, IPC sin volátiles/SAE, expectativas EEE/EOF, remuneraciones, TPM, dólar, BCP/BCU, interbancaria) con respaldos públicos y contrastes BCCh vs BIS/OCDE
- [x] 3a. Brecha de producto, reglas de Taylor, función de reacción, `facts.json`
- [x] 3b. Modelo semiestructural (QPM) con filtro de Kalman, tasa neutral (HLW), nowcasting (DFM), fan charts (BVAR de estado estacionario)
- [x] 4. Informe PDF (Typst), ES y EN generados por separado desde `facts.json`, con validador de cifras
- [x] 5. Narrativa con LLM (DeepSeek) con cifras por marcadores, revisor independiente y validador
- [x] 6. Web (Astro + Observable Plot): informe interactivo, modelos y datos, ES/EN
- [ ] 7. Multi-país y automatización (hecho: publicación en GitHub Pages y actualización mensual con aprobación por PR)
