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
`uv run macro fetch CL` · `check CL` · `analyze CL` · `status CL` · `show CL <id> -n 12` · `bcch-search <texto> [--frequency MONTHLY|QUARTERLY|DAILY]`

## Estado (ver README → Hoja de ruta)
Hecho: pasos 1, 2a, 3a. El almacén `data/warehouse.duckdb` no está versionado: correr `macro fetch CL` en una sesión nueva.

## Próximo: Paso 2b — BCCh
1. Verificar credenciales: `uv run macro bcch-search IMACEC`.
2. Buscar y verificar códigos para: IMACEC (desestacionalizado y original), PIB trimestral y componentes (cuentas nacionales),
   IPC general, IPC SAE, IPC bienes/servicios, expectativas de inflación EEE (11 meses y 23 meses) y EOF,
   Índice de Remuneraciones (nominal/real), TPM diaria, dólar observado, tasas BCP-2/5/10 y BCU-5/10, tasa interbancaria.
3. Añadirlos a `CL.yaml` con `bcch` como fuente primaria; mantener respaldos públicos y añadir cross_checks BCCh vs BIS/OCDE.
4. Confirmar con BCCh la caída del PIB 2026-Q3 (OCDE: −1,8% t/t, −2,1% a/a) y el salto del consumo de gobierno 2026-Q1 (+6,6% t/t).
5. Actualizar `facts.py`: IPC SAE, tasa real ex ante con expectativas EEE, función de reacción con IPC SAE / expectativas.

## Después: Paso 3b — modelo semiestructural (QPM) con filtro de Kalman, r* (HLW), nowcast DFM, fan charts.
