"""Narrativa en español generada desde facts.json (guía: report/style/es.md).

Texto redactado de forma independiente del inglés: misma fuente de cifras, decisiones de redacción propias.
Toda cifra pasa por `Fmt` (trazable a un id de facts); el validador rechaza dígitos de otro origen.
"""

from __future__ import annotations

from .fmt import Fmt


def _dir(x: float, up: str, down: str, flat: str = "se mantuvo") -> str:
    return up if x > 0.05 else (down if x < -0.05 else flat)


COMP_ES = {"cons_private": "el consumo privado", "cons_government": "el consumo de gobierno",
           "gfcf": "la inversión", "exports": "las exportaciones", "imports": "las importaciones"}


def _components(f: Fmt) -> str:
    """Describe los componentes del gasto ordenados por su variación t/t (los datos deciden el relato)."""
    comps = [k for k in COMP_ES if f.has(f"{k}_qoq")]
    vals = {k: f.value(f"{k}_qoq") for k in comps}
    falls = sorted([k for k in comps if k != "imports" and vals[k] < -0.05], key=lambda k: vals[k])
    rises = sorted([k for k in comps if k != "imports" and vals[k] > 0.05], key=lambda k: -vals[k])
    parts = []
    if falls:
        lead = falls[:2]
        parts.append("la caída la lideraron " + " y ".join(
            f"{COMP_ES[k]} ({f.v(f'{k}_qoq', sign=True)} t/t)" for k in lead))
    if rises:
        parts.append("en cambio subieron " + " y ".join(f"{COMP_ES[k]} ({f.v(f'{k}_qoq', sign=True)})" for k in rises[:2]))
    if "imports" in vals:
        parts.append(f"las importaciones variaron {f.v('imports_qoq', sign=True)}")
    return "; ".join(parts) if parts else "los componentes del gasto se movieron poco"


def _rules_verdict(f: Fmt) -> str:
    tpm = f.value("tpm")
    rules = [f.value(k) for k in ("taylor_1993", "taylor_inertial", "reaction_implied_tpm", "reaction_implied_tpm_core")
             if f.has(k)]
    below = sum(r < tpm - 0.25 for r in rules)
    above = sum(r > tpm + 0.25 for r in rules)
    if below == len(rules):
        return "Todas las reglas quedan por debajo de la TPM actual, lo que apunta a espacio para recortes."
    if above == len(rules):
        return "Todas las reglas quedan por encima de la TPM actual, lo que apunta a presiones para subir la tasa."
    if below > above:
        return "La mayoría de las reglas queda por debajo de la TPM actual; la inercial, cerca de ella."
    if above > below:
        return "La mayoría de las reglas queda por encima de la TPM actual."
    return "Las reglas no dan una señal clara respecto de la TPM actual."


def _verdict(f: Fmt) -> str:
    """Veredicto de política según reglas explícitas (no fijo): subyacente vs. meta, anclaje y holgura."""
    V = f.value
    tgt = V("inflation_target")
    anchored = abs(V("infl_exp_eee_23m") - tgt) <= 0.2
    core_gap = V("cpi_core_yoy") - tgt
    slack = V("output_gap_qpm") < -0.5
    if anchored and abs(core_gap) <= 0.5 and slack:
        return "ease"
    if core_gap > 0.5 or not anchored:
        return "caution"
    return "hold"


def _conclusion(f: Fmt) -> dict:
    """Comentario final: síntesis del escenario con juicio condicionado a los datos."""
    V = f.value
    tgt = V("inflation_target")
    verdict = _verdict(f)
    p1 = (f"La economía chilena atraviesa un bache cíclico: el PIB {_dir(V('gdp_qoq'), 'creció', 'cayó')} "
          f"{f.v('gdp_qoq', absolute=True)} t/t en el {f.period('gdp_qoq')}, la brecha de producto se ubica en "
          f"{f.v('output_gap_qpm')} según el QPM y el desempleo está {f.v('unemployment_chg_12m', absolute=True)} "
          f"{_dir(V('unemployment_chg_12m'), 'por encima', 'por debajo', 'igual')} de su nivel de un año antes. "
          f"La inflación total ({f.v('cpi_yoy')}) ")
    if V("cpi_yoy") > V("target_band_high") and V("cpi_volatile_yoy") > V("cpi_yoy"):
        p1 += (f"está sobre el rango de tolerancia, pero el exceso se explica por los productos volátiles "
               f"({f.v('cpi_volatile_yoy')}): la subyacente ({f.v('cpi_core_yoy')}) y las expectativas a dos años "
               f"({f.v('infl_exp_eee_23m')}) siguen cerca de la meta. Es, por ahora, un shock de oferta sobre una "
               "economía con demanda débil, no un problema de exceso de gasto.")
    else:
        p1 += (f"se compara con una subyacente de {f.v('cpi_core_yoy')} y expectativas a dos años de "
               f"{f.v('infl_exp_eee_23m')}, frente a una meta de {f.v('inflation_target')}.")
    p2 = (f"Con la TPM en {f.v('tpm')} y una tasa real ex ante de {f.v('real_rate_exante')}, cerca de nuestra "
          f"estimación de la tasa neutral ({f.v('r_star_estimate')}), la política monetaria no está empujando la "
          "economía en ninguna dirección. ")
    if verdict == "ease":
        p2 += (f"Nuestra lectura es que hay espacio para recortes graduales hacia la tasa neutral nominal "
               f"({f.v('neutral_nominal')}): el QPM sitúa la TPM en {f.v('proj_qpm_tpm_h8')} a dos años y el BVAR en "
               f"{f.v('proj_bvar_tpm_h8')}. Ese espacio está condicionado a que el alza de los volátiles no se "
               "traspase a la inflación subyacente ni a las expectativas.")
    elif verdict == "caution":
        p2 += (f"Con la inflación subyacente o las expectativas alejadas de la meta, nuestra lectura es que "
               f"corresponde cautela: recortar antes de ver una convergencia clara arriesgaría el anclaje, aunque los "
               f"modelos sitúan la TPM en {f.v('proj_qpm_tpm_h8')} (QPM) y {f.v('proj_bvar_tpm_h8')} (BVAR) a dos años.")
    else:
        p2 += (f"Nuestra lectura es que lo adecuado es mantener la tasa mientras se confirma la trayectoria de la "
               f"inflación; los modelos sitúan la TPM en {f.v('proj_qpm_tpm_h8')} (QPM) y {f.v('proj_bvar_tpm_h8')} "
               "(BVAR) a dos años.")
    p3 = (f"En el escenario central, la actividad repunta en el {f.period('nowcast_gdp_qoq')} (nowcast de "
          f"{f.v('nowcast_gdp_qoq', sign=True)} t/t) y el crecimiento anual se ubica entre {f.v('proj_bvar_gdp_yoy_h4')} "
          f"(BVAR) y {f.v('proj_qpm_gdp_yoy_h4')} (QPM) en un año, mientras la inflación vuelve hacia la meta: entre "
          f"{f.v('proj_qpm_cpi_yoy_h8')} y {f.v('proj_bvar_cpi_yoy_h8')} a dos años. ")
    p3 += ("El cobre " + (f"({f.v('copper_yoy', sign=True)} en doce meses) es un apoyo externo; " if V("copper_yoy") > 5 else
                          f"({f.v('copper_yoy', sign=True)} en doce meses) no es un apoyo externo; ")
           + f"el principal riesgo para la actividad es que la caída de la inversión ({f.v('gfcf_qoq', sign=True)} t/t) "
           "persista, y para la inflación, efectos de segunda vuelta vía indexación o salarios. Los datos a seguir son "
           "el IMACEC de los próximos meses, la inflación subyacente y las expectativas de la EEE.")
    return {"id": "conclusion", "title": "Comentario final: el escenario para Chile", "paragraphs": [p1, p2, p3],
            "figures": []}


def build(f: Fmt, meta: dict) -> dict:
    V = f.value
    out = {"lang": "es"}
    out["title"] = "Chile: informe macroeconómico y de política monetaria"
    out["subtitle"] = "Análisis independiente"
    out["date"] = f.date_label(meta["vintage"])
    out["disclaimer"] = ("Informe independiente elaborado con datos públicos. No es una publicación del Banco Central "
                         "de Chile ni representa su opinión. Las proyecciones provienen de modelos propios y están "
                         "sujetas a alta incertidumbre.")
    out["toc_title"] = "Contenido"
    out["labels"] = {"summary": "Resumen", "key_figures": "Cifras clave", "figure": "Gráfico", "source": "Fuente",
                     "indicator": "Indicador", "value": "Valor", "period": "Período", "page": "Página",
                     "annex": "Anexo"}

    # ------------------------------------------------------------------ resumen
    gq = V("gdp_qoq")
    pi, core = V("cpi_yoy"), V("cpi_core_yoy")
    stance = V("policy_stance_exante") if f.has("policy_stance_exante") else None
    m0 = len(f.id_log)
    summary = [
        f"La actividad {_dir(gq, 'creció', 'cayó')} {f.v('gdp_qoq', absolute=True)} t/t desestacionalizado en el "
        f"{f.period('gdp_qoq')}, y la demanda interna {_dir(V('domestic_demand_yoy'), 'creció', 'cayó')} "
        f"{f.v('domestic_demand_yoy', absolute=True)} a/a. El nowcast apunta a "
        + (f"un rebote de {f.v('nowcast_gdp_qoq')}" if V("nowcast_gdp_qoq") > 0.05 else
           f"una variación de {f.v('nowcast_gdp_qoq', sign=True)}")
        + f" t/t en el {f.period('nowcast_gdp_qoq')}"
        + (", apoyado sobre todo en el arrastre estadístico del IMACEC."
           if f.has("imacec_carryover") and abs(V("nowcast_gdp_qoq") - V("imacec_carryover")) < 0.5 else "."),
        f"La inflación anual del IPC llegó a {f.v('cpi_yoy')} en {f.period('cpi_yoy')}"
        + (", sobre el techo del rango de tolerancia" if pi > V("target_band_high") else
           (", bajo el piso del rango de tolerancia" if pi < V("target_band_low") else ", dentro del rango de tolerancia"))
        + (f", empujada por los productos volátiles ({f.v('cpi_volatile_yoy')} a/a)" if V("cpi_volatile_yoy") > pi else "")
        + f". La medida subyacente (IPC sin volátiles) está en {f.v('cpi_core_yoy')}"
        + (", cerca de la meta." if abs(core - V("inflation_target")) <= 0.5 else "."),
        ("Las expectativas a dos años siguen ancladas: " if abs(V("infl_exp_eee_23m") - V("inflation_target")) <= 0.2
         else "Las expectativas a dos años se alejan de la meta: ")
        + f"la EEE espera {f.v('infl_exp_eee_23m')} a 23 meses y {f.v('infl_exp_eee_11m')} a 11 meses.",
        f"Con la TPM en {f.v('tpm')} y una tasa real ex ante de {f.v('real_rate_exante')}, la política monetaria está "
        + ("prácticamente en su nivel neutral" if abs(stance) <= 0.25 else
           ("en terreno contractivo" if stance > 0 else "en terreno expansivo"))
        + f": nuestras cuatro estimaciones de la tasa neutral real van de "
        f"{f.v('r_star_estimate_low')} a {f.v('r_star_estimate_high')} (promedio {f.v('r_star_estimate')}).",
        f"A dos años, los modelos sitúan la inflación entre {f.v('proj_qpm_cpi_yoy_h8')} (QPM) y "
        f"{f.v('proj_bvar_cpi_yoy_h8')} (BVAR), y la brecha de producto ({f.v('output_gap_qpm')} según el QPM) "
        f"se cierra gradualmente. La TPM mediana del QPM "
        + ("baja" if V("proj_qpm_tpm_h4") < V("tpm") - 0.05 else ("sube" if V("proj_qpm_tpm_h4") > V("tpm") + 0.05
                                                                  else "se mantiene"))
        + f" a {f.v('proj_qpm_tpm_h4')} en un año; el BVAR la sitúa en {f.v('proj_bvar_tpm_h4')}.",
    ]
    out["summary"] = summary
    out["summary_fact_ids"] = f.ids_since(m0)

    out["key_figures"] = [
        ("PIB s.a., variación t/t", f.v("gdp_qoq"), f.period("gdp_qoq", short=True)),
        ("PIB, variación a/a (serie original)", f.v("gdp_yoy_nsa"), f.period("gdp_yoy_nsa", short=True)),
        ("Nowcast PIB s.a., t/t", f.v("nowcast_gdp_qoq"), f.period("nowcast_gdp_qoq", short=True)),
        ("Brecha de producto (QPM)", f.v("output_gap_qpm"), f.period("output_gap_qpm", short=True)),
        ("Desempleo (s.a.)", f.v("unemployment"), f.period("unemployment", short=True)),
        ("Inflación IPC, a/a", f.v("cpi_yoy"), f.period("cpi_yoy", short=True)),
        ("Inflación sin volátiles, a/a", f.v("cpi_core_yoy"), f.period("cpi_core_yoy", short=True)),
        ("Expectativa EEE a 23 meses", f.v("infl_exp_eee_23m"), f.period("infl_exp_eee_23m", short=True)),
        ("TPM", f.v("tpm"), f.period("tpm", short=True)),
        ("Tasa neutral real (promedio de estimaciones)", f.v("r_star_estimate"), f.period("r_star_estimate", short=True)),
        ("Tipo de cambio", f.v("usdclp"), f.period("usdclp", short=True)),
    ]

    S = []
    mark = [len(f.id_log)]

    def add(sec: dict) -> None:
        """Registra los ids de cifras que usa la sección (para restringir la tabla del LLM)."""
        sec["fact_ids"] = f.ids_since(mark[0])
        mark[0] = len(f.id_log)
        S.append(sec)
    # ------------------------------------------------------------------ actividad
    contrib = _components(f)
    add({
        "id": "activity", "title": "Actividad y demanda",
        "paragraphs": [
            f"El PIB desestacionalizado {_dir(gq, 'creció', 'cayó')} {f.v('gdp_qoq', absolute=True)} en el "
            f"{f.period('gdp_qoq')} respecto del trimestre anterior. En la comparación anual, la serie original "
            f"—la que usa la convención oficial— {_dir(V('gdp_yoy_nsa'), 'creció', 'cayó')} "
            f"{f.v('gdp_yoy_nsa', absolute=True)}, y la desestacionalizada {f.v('gdp_yoy')}. Por componentes, "
            f"{contrib}. El consumo privado {_dir(V('cons_private_qoq'), 'subió', 'bajó')} "
            f"{f.v('cons_private_qoq', absolute=True)} t/t, y en doce meses acumula {f.v('cons_private_yoy', sign=True)}.",
            f"El IMACEC desestacionalizado de {f.period('imacec_mom')} {_dir(V('imacec_mom'), 'subió', 'bajó')} "
            f"{f.v('imacec_mom', absolute=True)} m/m, lo que deja un arrastre estadístico de "
            f"{f.v('imacec_carryover', sign=True)} para el {f.period('imacec_carryover')} si la actividad se "
            f"mantiene en ese nivel. El modelo de factores dinámicos (DFM), que combina el IMACEC con el mercado "
            f"laboral, el cobre, la bolsa y el tipo de cambio, estima un crecimiento de {f.v('nowcast_gdp_qoq')} t/t "
            f"para ese trimestre, con una banda de 68% entre {f.v('nowcast_gdp_qoq_lo68')} y "
            f"{f.v('nowcast_gdp_qoq_hi68')}. Como aún no hay datos mensuales de actividad del trimestre, la "
            f"estimación descansa en ese arrastre y se irá precisando con cada publicación.",
            f"En los últimos ocho trimestres, con el trimestre completo de datos mensuales, el nowcast del DFM tuvo un "
            f"error cuadrático medio de {f.v('nowcast_rmse_dfm')}, frente a {f.v('nowcast_rmse_ar1')} de un modelo "
            f"autorregresivo simple.",
        ],
        "figures": [
            {"chart": "growth_contributions",
             "caption": "Contribuciones al crecimiento anual del PIB (puntos porcentuales)",
             "source": "BCCh y cálculo propio. Volumen encadenado desestacionalizado; importaciones con signo negativo."},
            {"chart": "imacec", "caption": "IMACEC desestacionalizado",
             "source": "BCCh. Índice 2018=100, serie empalmada."},
            {"chart": "nowcast", "caption": "Nowcast del PIB: evaluación fuera de muestra (% t/t s.a.)",
             "source": "Cálculo propio. Pseudo tiempo real con la vintage actual de datos."},
        ],
    })

    # ------------------------------------------------------------------ mercado laboral
    add({
        "id": "labour", "title": "Mercado laboral",
        "paragraphs": [
            f"La tasa de desempleo desestacionalizada fue {f.v('unemployment')} en {f.period('unemployment')}, "
            f"{_dir(V('unemployment_chg_12m'), 'por encima', 'por debajo', 'igual')} de su nivel de un año antes "
            f"({f.v('unemployment_chg_12m', sign=True)}). Las remuneraciones nominales crecen {f.v('wages_nominal_yoy')} "
            f"a/a y las reales {f.v('wages_real_yoy')}."
            + (" Los salarios reales siguen aumentando aunque el desempleo sube: eso sostiene el ingreso de los "
               "hogares, pero también presiona los costos de los servicios."
               if V("wages_real_yoy") > 1 and V("unemployment_chg_12m") > 0 else ""),
        ],
        "figures": [{"chart": "labour", "caption": "Desempleo y remuneraciones reales",
                     "source": "OCDE (desempleo, s.a.) e INE vía BCCh (índice de remuneraciones)."}],
    })

    # ------------------------------------------------------------------ inflación
    gap_t = V("cpi_yoy_vs_target")
    add({
        "id": "inflation", "title": "Inflación y expectativas",
        "paragraphs": [
            f"La inflación anual del IPC fue {f.v('cpi_yoy')} en {f.period('cpi_yoy')}, "
            f"{f.v('cpi_yoy_vs_target', absolute=True)} {_dir(gap_t, 'por encima', 'por debajo', 'en línea con')} "
            f"de la meta de {f.v('inflation_target')} y fuera del rango de tolerancia de {f.v('target_band_low')} a "
            f"{f.v('target_band_high')}. La diferencia con la inflación subyacente es inusualmente amplia: el IPC sin "
            f"volátiles sube {f.v('cpi_core_yoy')} y el IPC sin alimentos ni energía (SAE) {f.v('cpi_sae_yoy')}, "
            f"mientras los productos volátiles —alimentos frescos, combustibles— suben {f.v('cpi_volatile_yoy')}.",
            f"Dentro de la inflación subyacente, los servicios suben {f.v('cpi_services_core_yoy')} y los bienes "
            f"{f.v('cpi_goods_core_yoy')}."
            + (" Que los servicios estén sobre la meta y los bienes bajo ella es la combinación típica de una "
               "economía con demanda débil y costos laborales al alza."
               if V("cpi_services_core_yoy") > V("inflation_target") > V("cpi_goods_core_yoy") else ""),
            f"Las expectativas se mantienen ancladas en el horizonte de política. La Encuesta de Expectativas "
            f"Económicas (EEE) sitúa la inflación en {f.v('infl_exp_eee_23m')} a 23 meses; a 11 meses espera "
            f"{f.v('infl_exp_eee_11m')}, lo que refleja que el alza de los volátiles se percibe transitoria pero no "
            f"inmediata. La Encuesta de Operadores Financieros (EOF) espera {f.v('infl_exp_eof_12m')} a 12 meses, y la "
            f"compensación inflacionaria a 10 años implícita en los bonos (BCP menos BCU) es {f.v('breakeven_10y')}, "
            f"cifra que incluye premios por plazo y liquidez.",
        ],
        "figures": [
            {"chart": "inflation", "caption": "Inflación del IPC y subyacente (% a/a)",
             "source": "INE vía BCCh. IPC sin volátiles: medida analítica empalmada del BCCh."},
            {"chart": "infl_components", "caption": "Componentes del IPC (% a/a)", "source": "INE vía BCCh."},
            {"chart": "expectations", "caption": "Expectativas de inflación de la EEE (%)", "source": "BCCh, EEE (mediana)."},
        ],
    })

    # ------------------------------------------------------------------ política monetaria
    st_txt = ""
    if stance is not None:
        st_txt = (f"La diferencia con la tasa neutral real estimada es de {f.v('policy_stance_exante', sign=True)}: "
                  f"una orientación {'contractiva' if stance > 0.25 else ('expansiva' if stance < -0.25 else 'neutral')}.")
    add({
        "id": "policy", "title": "Política monetaria y tasa neutral",
        "paragraphs": [
            f"La TPM se ubica en {f.v('tpm')}, {f.v('tpm_chg_12m', absolute=True)} "
            f"{_dir(V('tpm_chg_12m'), 'por encima', 'por debajo', 'igual')} de su nivel de hace un año. Descontada la "
            f"expectativa de inflación a 11 meses, la tasa real ex ante es {f.v('real_rate_exante')}. {st_txt}",
            f"La tasa neutral —la tasa real que no estimula ni frena la economía— no se observa. La estimamos por "
            f"cuatro vías independientes. Un modelo a la Holston-Laubach-Williams adaptado a una economía pequeña y "
            f"abierta da {f.v('r_star_hlw')} (error estándar {f.v('r_star_hlw_se')}). La tendencia de la tasa real "
            f"del modelo semiestructural (QPM) es {f.v('r_star_qpm')}. La que implican las medias de largo plazo del "
            f"BVAR es {f.v('r_star_bvar')}, y la que surge de la EEE (TPM de largo plazo menos inflación de largo "
            f"plazo) es {f.v('r_star_survey')}. Su promedio, {f.v('r_star_estimate')}, implica una tasa neutral "
            f"nominal de {f.v('neutral_nominal')}. La incertidumbre es grande: según los supuestos de señal-ruido, la "
            f"estimación HLW va de {f.v('r_star_hlw_grid_low')} a {f.v('r_star_hlw_grid_high')}.",
            f"Con la tasa neutral estimada, la regla de Taylor clásica sugiere {f.v('taylor_1993')} y su versión "
            f"inercial, que suaviza los cambios de tasa, {f.v('taylor_inertial')}. La función de reacción histórica, "
            f"estimada entre {f.literal('2002')} y {f.literal('2019')}, sugiere {f.v('reaction_implied_tpm')} con la "
            f"inflación total y {f.v('reaction_implied_tpm_core')} con la subyacente. "
            + _rules_verdict(f),
        ],
        "figures": [
            {"chart": "neutral", "caption": "Tasa neutral real: estimaciones y tasa real ex ante (%)",
             "source": "Cálculo propio. HLW con banda de ±1 error estándar de filtrado."},
            {"chart": "gaps", "caption": "Brecha de producto: métodos estadísticos y estructurales (% del PIB potencial)",
             "source": "Cálculo propio. Estadística: promedio de HP bilateral, HP unilateral y Hamilton. El período "
                       "COVID queda fuera de escala."},
            {"chart": "policy", "caption": "TPM y reglas de política (%)", "source": "BCCh y cálculo propio."},
        ],
    })

    # ------------------------------------------------------------------ financiero y externo
    add({
        "id": "financial", "title": "Condiciones financieras y entorno externo",
        "paragraphs": [
            f"La curva nominal tiene pendiente {'positiva' if V('slope_10y_2y') > 0 else 'negativa'}: el bono en pesos "
            f"del BCCh (BCP) a 2 años rinde {f.v('bcp_2y')} y el de 10 años {f.v('bond_10y')}, una diferencia de "
            f"{f.v('slope_10y_2y')}. En UF —la unidad indexada a la inflación—, el BCU a 10 años rinde {f.v('bcu_10y')}"
            + (", una tasa real de largo plazo por encima de nuestra estimación de la tasa neutral, lo que sugiere "
               "premios por plazo positivos." if V("bcu_10y") > V("r_star_estimate_high") else "."),
            f"El peso promedió {f.v('usdclp')} en {f.period('usdclp')} "
            f"({f.v('usdclp_yoy', sign=True)} a/a). El cobre promedió {f.v('copper')} en {f.period('copper')}, "
            f"{_dir(V('copper_yoy'), 'un alza', 'una caída')} de {f.v('copper_yoy', absolute=True)} en doce meses"
            + (", que mejora los términos de intercambio" if V("copper_yoy") > 5 else
               (", que deteriora los términos de intercambio" if V("copper_yoy") < -5 else ""))
            + f". En Estados Unidos, la tasa de fondos federales está en "
            f"{f.v('fed_funds')}.",
        ],
        "figures": [
            {"chart": "curve", "caption": "TPM y tasas de bonos del BCCh (%, promedio mensual)",
             "source": "BCCh, mercado secundario."},
            {"chart": "external", "caption": "Cobre y tipo de cambio", "source": "FMI/FRED (cobre) y BCCh (dólar observado)."},
        ],
    })

    # ------------------------------------------------------------------ proyecciones
    add({
        "id": "outlook", "title": "Proyecciones y balance de riesgos",
        "paragraphs": [
            f"Las proyecciones provienen de dos modelos con lógicas distintas. El modelo semiestructural (QPM) "
            f"impone relaciones económicas —una curva IS, una curva de Phillips, una regla de política y la paridad de "
            f"tasas—, y el BVAR de estado estacionario deja hablar a las correlaciones históricas, anclado a medias "
            f"de largo plazo explícitas. Ambos convergen a la meta, pero discrepan en la velocidad de recuperación.",
            f"Para el {f.period('proj_qpm_gdp_yoy_h4')}, el QPM proyecta un crecimiento anual del PIB de "
            f"{f.v('proj_qpm_gdp_yoy_h4')} (banda de 68%: {f.v('proj_qpm_gdp_yoy_h4_lo68')} a "
            f"{f.v('proj_qpm_gdp_yoy_h4_hi68')}), impulsado por el cierre de la brecha, y el BVAR uno más moderado de "
            f"{f.v('proj_bvar_gdp_yoy_h4')} ({f.v('proj_bvar_gdp_yoy_h4_lo68')} a {f.v('proj_bvar_gdp_yoy_h4_hi68')}). "
            f"La inflación se ubicaría en {f.v('proj_qpm_cpi_yoy_h4')} según el QPM y en {f.v('proj_bvar_cpi_yoy_h4')} "
            f"según el BVAR. A dos años ({f.period('proj_qpm_cpi_yoy_h8')}), el QPM la sitúa en "
            f"{f.v('proj_qpm_cpi_yoy_h8')} y el BVAR en {f.v('proj_bvar_cpi_yoy_h8')}.",
            f"La trayectoria de la TPM consistente con el QPM baja a {f.v('proj_qpm_tpm_h4')} en un año y a "
            f"{f.v('proj_qpm_tpm_h8')} en dos"
            + (", por debajo de la tasa neutral nominal estimada, porque la brecha de producto sigue siendo negativa"
               if V("proj_qpm_tpm_h8") < V("neutral_nominal") and V("output_gap_qpm") < 0 else "")
            + f". El BVAR, que no impone una regla, proyecta {f.v('proj_bvar_tpm_h4')} "
            f"y {f.v('proj_bvar_tpm_h8')}.",
            "Riesgos. Al alza para la inflación: que el alza de los volátiles se propague a la subyacente vía "
            "indexación o salarios, y una depreciación del peso. A la baja para la actividad: que la caída de la "
            f"inversión del {f.period('gfcf_qoq')} no sea transitoria. Las bandas son anchas porque los shocks se "
            f"estiman sobre una muestra que incluye el episodio inflacionario de {f.literal('2021–2023')}, y no "
            "incorporan el límite inferior efectivo de la TPM.",
        ],
        "figures": [{"chart": "fans", "caption": "Proyecciones con bandas de 68% y 90%: QPM y BVAR",
                     "source": "Cálculo propio. Simulación de 2.000–4.000 trayectorias con incertidumbre de "
                               "estado/parámetros y shocks."}],
    })
    add(_conclusion(f))
    out["sections"] = S
    out["llm_note"] = ("Redacción. El texto de las secciones y del resumen fue redactado con asistencia de un modelo "
                       "de lenguaje a partir de un borrador generado por reglas. El modelo no escribe cifras: usa "
                       "marcadores que el sistema reemplaza con los valores verificados, y un segundo paso de revisión "
                       "contrasta el texto con las cifras. Las secciones que no superan ambos controles usan el "
                       "borrador por reglas.")
    out["annex_labels"] = {
        "proj_title": "Proyecciones (mediana y bandas)", "proj_header": ["Modelo / variable", "Período", "Mediana",
                                                                          "68%", "90%"],
        "models": {"qpm": "QPM", "bvar": "BVAR"},
        "vars": {"gdp_yoy": "PIB, % a/a", "cpi_yoy": "IPC, % a/a", "tpm": "TPM, %"},
        "rstar_title": "Tasa neutral real: estimaciones", "rstar_header": ["Método", "Estimación", "Incertidumbre"],
        "rstar_rows": {"r_star_hlw": "HLW adaptado (e.e.)", "r_star_qpm": "QPM (d.e.)", "r_star_bvar": "BVAR (d.e.)",
                       "r_star_survey": "EEE largo plazo", "r_star_estimate": "Promedio (rango)"},
        "quality_title": "Controles de calidad de datos", "quality_header": ["Resultado", "Controles"],
        "quality_rows": {"ok": "Correctos", "warn": "Advertencias", "fail": "Fallas"},
        "to": "a",
    }

    # ------------------------------------------------------------------ anexo metodológico
    out["annex"] = {
        "title": "Anexo metodológico",
        "paragraphs": [
            "Datos. La fuente primaria es la base de datos estadísticos del Banco Central de Chile (API BDE), con "
            "respaldo en BIS, OCDE, FMI, Banco Mundial y FRED. Cada serie se contrasta con una fuente alternativa "
            "cuando existe; los controles de calidad (actualidad, huecos, atípicos, contraste entre fuentes) se "
            "resumen abajo. Todas las cifras del texto provienen de un archivo único de cifras con identificadores "
            "estables y se validan automáticamente.",
            "Tasa neutral (HLW adaptado). Holston, Laubach y Williams (2017) con tres cambios para Chile: tasa real "
            "ex ante con las expectativas de la EEE, traspaso cambiario en la curva de Phillips y el período COVID "
            "excluido. Con datos chilenos la máxima verosimilitud no identifica la tasa neutral (problema documentado "
            "por Buncic, 2022), por lo que se estima la moda posterior con priors explícitos y el componente no "
            "explicado por el crecimiento revierte a su media.",
            "Modelo semiestructural (QPM). Modelo de brechas para economía pequeña y abierta en la línea de Berg, "
            "Karam y Laxton (2006), con expectativas racionales, inflación subyacente y volátil separadas y "
            "tendencias no observadas estimadas con el filtro de Kalman. Elasticidades calibradas; desviaciones de "
            "los shocks, tasa neutral y crecimiento de largo plazo estimados.",
            "BVAR de estado estacionario (Villani, 2009). Seis variables trimestrales, cuatro rezagos, prior "
            "Minnesota y priors explícitos sobre las medias de largo plazo (meta de inflación, crecimiento "
            "tendencial, tasa neutral); muestreo de Gibbs.",
            "Nowcast (DFM). Modelo de factores dinámicos de frecuencia mixta (Bańbura y Modugno, 2014) con un "
            "bloque real (IMACEC, empleo, salarios) y uno financiero (cobre, bolsa, tipo de cambio).",
        ],
    }
    return out
