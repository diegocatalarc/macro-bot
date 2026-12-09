"""English narrative generated from facts.json (style guide: report/style/en.md).

Written independently of the Spanish text: same numbers, its own editorial choices (shorter sentences,
result first, Chile-specific institutions explained for an international reader).
Every number goes through `Fmt`; the validator rejects digits from any other source.
"""

from __future__ import annotations

from .fmt import Fmt

COMP_EN = {"cons_private": "private consumption", "cons_government": "government consumption",
           "gfcf": "investment", "exports": "exports", "imports": "imports"}


def _verb(x: float, up: str, down: str, flat: str = "was flat") -> str:
    return up if x > 0.05 else (down if x < -0.05 else flat)


def _drivers(f: Fmt) -> str:
    comps = [k for k in COMP_EN if f.has(f"{k}_qoq") and k != "imports"]
    vals = {k: f.value(f"{k}_qoq") for k in comps}
    falls = sorted([k for k in comps if vals[k] < -0.05], key=lambda k: vals[k])[:2]
    rises = sorted([k for k in comps if vals[k] > 0.05], key=lambda k: -vals[k])[:2]
    out = []
    if falls:
        out.append(" and ".join(f"{COMP_EN[k]} ({f.v(f'{k}_qoq', sign=True)} q/q)" for k in falls)
                   + (" led the decline" if f.value("gdp_qoq") < 0 else " fell"))
    if rises:
        out.append(" and ".join(f"{COMP_EN[k]} ({f.v(f'{k}_qoq', sign=True)})" for k in rises) + " grew")
    return "; ".join(out).capitalize() + "." if out else "Expenditure components moved little."


def _rules(f: Fmt) -> str:
    tpm = f.value("tpm")
    rules = [f.value(k) for k in ("taylor_1993", "taylor_inertial", "reaction_implied_tpm", "reaction_implied_tpm_core")
             if f.has(k)]
    below = sum(r < tpm - 0.25 for r in rules)
    above = sum(r > tpm + 0.25 for r in rules)
    if below == len(rules):
        return "Every rule sits below the current policy rate, which points to room for cuts."
    if above == len(rules):
        return "Every rule sits above the current policy rate, which points to pressure to hike."
    if below > above:
        return "Most rules sit below the current policy rate; the inertial rule, which moves slowly, is close to it."
    if above > below:
        return "Most rules sit above the current policy rate."
    return "The rules give no clear signal relative to the current policy rate."


def _stance_call(f: Fmt) -> str:
    """Policy call from explicit rules (never fixed): core vs. target, anchoring and slack."""
    V = f.value
    tgt = V("inflation_target")
    anchored = abs(V("infl_exp_eee_23m") - tgt) <= 0.2
    core_gap = V("cpi_core_yoy") - tgt
    if anchored and abs(core_gap) <= 0.5 and V("output_gap_qpm") < -0.5:
        return "ease"
    if core_gap > 0.5 or not anchored:
        return "caution"
    return "hold"


def _final_assessment(f: Fmt) -> dict:
    V = f.value
    call = _stance_call(f)
    p1 = (f"Chile is in a cyclical soft patch. GDP {_verb(V('gdp_qoq'), 'grew', 'fell')} "
          f"{f.v('gdp_qoq', absolute=True)} q/q in {f.period('gdp_qoq')}, the QPM puts the output gap at "
          f"{f.v('output_gap_qpm')}, and unemployment is {f.v('unemployment_chg_12m', absolute=True)} "
          f"{'higher' if V('unemployment_chg_12m') > 0 else 'lower'} than a year ago. ")
    if V("cpi_yoy") > V("target_band_high") and V("cpi_volatile_yoy") > V("cpi_yoy"):
        p1 += (f"Headline inflation ({f.v('cpi_yoy')}) is above the tolerance range, but volatile items "
               f"({f.v('cpi_volatile_yoy')}) account for the overshoot: core inflation ({f.v('cpi_core_yoy')}) and "
               f"two-year expectations ({f.v('infl_exp_eee_23m')}) remain close to target. For now this is a supply "
               "shock hitting an economy with weak demand, not a case of overheating.")
    else:
        p1 += (f"Headline inflation is {f.v('cpi_yoy')}, core {f.v('cpi_core_yoy')} and two-year expectations "
               f"{f.v('infl_exp_eee_23m')}, against a {f.v('inflation_target')} target.")
    p2 = (f"At {f.v('tpm')}, with an ex-ante real rate of {f.v('real_rate_exante')} close to our neutral estimate "
          f"({f.v('r_star_estimate')}), monetary policy is pushing the economy in neither direction. ")
    if call == "ease":
        p2 += (f"Our view is that there is room for gradual cuts towards the nominal neutral rate "
               f"({f.v('neutral_nominal')}); the QPM has the policy rate at {f.v('proj_qpm_tpm_h8')} in two years and "
               f"the BVAR at {f.v('proj_bvar_tpm_h8')}. That room depends on the volatile-item spike not spilling over "
               "into core inflation or expectations.")
    elif call == "caution":
        p2 += (f"With core inflation or expectations away from target, our view is that caution is warranted: "
               f"cutting before convergence is clear would risk the anchor, even though the models put the policy "
               f"rate at {f.v('proj_qpm_tpm_h8')} (QPM) and {f.v('proj_bvar_tpm_h8')} (BVAR) in two years.")
    else:
        p2 += (f"Our view is that holding while the inflation path is confirmed is appropriate; the models put the "
               f"policy rate at {f.v('proj_qpm_tpm_h8')} (QPM) and {f.v('proj_bvar_tpm_h8')} (BVAR) in two years.")
    p3 = (f"In the central scenario, activity rebounds in {f.period('nowcast_gdp_qoq')} (nowcast "
          f"{f.v('nowcast_gdp_qoq', sign=True)} q/q), annual growth reaches {f.v('proj_bvar_gdp_yoy_h4')} (BVAR) to "
          f"{f.v('proj_qpm_gdp_yoy_h4')} (QPM) a year out, and inflation heads back towards target "
          f"({f.v('proj_qpm_cpi_yoy_h8')} to {f.v('proj_bvar_cpi_yoy_h8')} in two years). ")
    p3 += (("Copper " + f"({f.v('copper_yoy', sign=True)} y/y) " + ("is an external tailwind. " if V("copper_yoy") > 5
                                                                    else "offers no external support. "))
           + f"The main risk to activity is a lasting investment slump ({f.v('gfcf_qoq', sign=True)} q/q); for "
           "inflation, second-round effects through indexation or wages. Watch the next IMACEC releases, core "
           "inflation and EEE expectations.")
    return {"id": "conclusion", "title": "Final assessment: Chile's outlook", "paragraphs": [p1, p2, p3], "figures": []}


def build(f: Fmt, meta: dict) -> dict:
    V = f.value
    out = {"lang": "en"}
    out["title"] = "Chile: Macroeconomic and Monetary Policy Report"
    out["subtitle"] = "Independent analysis"
    out["date"] = f.date_label(meta["vintage"])
    out["disclaimer"] = ("Independent report based on public data. It is not a publication of the Central Bank of "
                         "Chile and does not represent its views. Projections come from our own models and are "
                         "highly uncertain.")
    out["toc_title"] = "Contents"
    out["labels"] = {"summary": "Key messages", "key_figures": "Key figures", "figure": "Chart", "source": "Source",
                     "indicator": "Indicator", "value": "Value", "period": "Period", "page": "Page", "annex": "Annex"}

    pi, core, tgt = V("cpi_yoy"), V("cpi_core_yoy"), V("inflation_target")
    stance = V("policy_stance_exante")
    band = ("above the top of the tolerance range" if pi > V("target_band_high") else
            ("below the bottom of the tolerance range" if pi < V("target_band_low") else "inside the tolerance range"))
    m0 = len(f.id_log)
    out["summary"] = [
        f"Output {_verb(V('gdp_qoq'), 'grew', 'contracted')} {f.v('gdp_qoq', absolute=True)} q/q (seasonally "
        f"adjusted) in {f.period('gdp_qoq')} and domestic demand was {f.v('domestic_demand_yoy', absolute=True)} "
        f"{'lower' if V('domestic_demand_yoy') < 0 else 'higher'} than a year earlier. Our nowcast for "
        f"{f.period('nowcast_gdp_qoq')} is {f.v('nowcast_gdp_qoq', sign=True)} q/q"
        + (", mostly statistical carry-over from a strong September." if f.has("imacec_carryover")
           and abs(V("nowcast_gdp_qoq") - V("imacec_carryover")) < 0.5 else "."),
        f"Headline CPI inflation reached {f.v('cpi_yoy')} in {f.period('cpi_yoy')}, {band}"
        + (f", driven by volatile items ({f.v('cpi_volatile_yoy')} y/y)" if V("cpi_volatile_yoy") > pi else "")
        + f". Core inflation (CPI excluding volatiles) is {f.v('cpi_core_yoy')}"
        + (", close to the target." if abs(core - tgt) <= 0.5 else "."),
        ("Two-year inflation expectations remain anchored" if abs(V("infl_exp_eee_23m") - tgt) <= 0.2
         else "Two-year inflation expectations have drifted from the target")
        + f" at {f.v('infl_exp_eee_23m')}; one-year expectations are {f.v('infl_exp_eee_11m')}.",
        f"At {f.v('tpm')}, the policy rate is "
        + ("roughly neutral" if abs(stance) <= 0.25 else ("restrictive" if stance > 0 else "accommodative"))
        + f": the ex-ante real rate is {f.v('real_rate_exante')} against a neutral real rate we estimate between "
        f"{f.v('r_star_estimate_low')} and {f.v('r_star_estimate_high')}.",
        f"Two years out, our models put inflation between {f.v('proj_qpm_cpi_yoy_h8')} (QPM) and "
        f"{f.v('proj_bvar_cpi_yoy_h8')} (BVAR). The semi-structural model sees the policy rate at "
        f"{f.v('proj_qpm_tpm_h4')} in a year; the BVAR, at {f.v('proj_bvar_tpm_h4')}.",
    ]
    out["summary_fact_ids"] = f.ids_since(m0)
    out["key_figures"] = [
        ("GDP s.a., q/q", f.v("gdp_qoq"), f.period("gdp_qoq", short=True)),
        ("GDP, y/y (unadjusted)", f.v("gdp_yoy_nsa"), f.period("gdp_yoy_nsa", short=True)),
        ("GDP nowcast, q/q s.a.", f.v("nowcast_gdp_qoq"), f.period("nowcast_gdp_qoq", short=True)),
        ("Output gap (QPM)", f.v("output_gap_qpm"), f.period("output_gap_qpm", short=True)),
        ("Unemployment rate (s.a.)", f.v("unemployment"), f.period("unemployment", short=True)),
        ("CPI inflation, y/y", f.v("cpi_yoy"), f.period("cpi_yoy", short=True)),
        ("Core inflation (ex volatiles), y/y", f.v("cpi_core_yoy"), f.period("cpi_core_yoy", short=True)),
        ("EEE inflation expectations, 23 months", f.v("infl_exp_eee_23m"), f.period("infl_exp_eee_23m", short=True)),
        ("Policy rate", f.v("tpm"), f.period("tpm", short=True)),
        ("Neutral real rate (average of estimates)", f.v("r_star_estimate"), f.period("r_star_estimate", short=True)),
        ("Exchange rate", f.v("usdclp"), f.period("usdclp", short=True)),
    ]

    S = []
    mark = [len(f.id_log)]

    def add(sec: dict) -> None:
        """Registra los ids de cifras que usa la sección (para restringir la tabla del LLM)."""
        sec["fact_ids"] = f.ids_since(mark[0])
        mark[0] = len(f.id_log)
        S.append(sec)
    add({
        "id": "activity", "title": "Activity and demand",
        "paragraphs": [
            f"Seasonally adjusted GDP {_verb(V('gdp_qoq'), 'grew', 'fell')} {f.v('gdp_qoq', absolute=True)} q/q in "
            f"{f.period('gdp_qoq')}. On the unadjusted series used for official year-on-year comparisons, output was "
            f"{f.v('gdp_yoy_nsa', absolute=True)} {'lower' if V('gdp_yoy_nsa') < 0 else 'higher'} than a year earlier. "
            + _drivers(f)
            + f" Imports changed {f.v('imports_qoq', sign=True)}. Private consumption is up "
            f"{f.v('cons_private_yoy')} over twelve months.",
            f"The monthly activity index (IMACEC) rose {f.v('imacec_mom')} m/m in {f.period('imacec_mom')}. If activity "
            f"simply holds that level, the quarter inherits {f.v('imacec_carryover', sign=True)} of growth. Our "
            f"mixed-frequency dynamic factor model (DFM), which reads the IMACEC alongside labour, copper, equity and "
            f"currency data, nowcasts {f.v('nowcast_gdp_qoq', sign=True)} q/q for {f.period('nowcast_gdp_qoq')} "
            f"(68% band: {f.v('nowcast_gdp_qoq_lo68')} to {f.v('nowcast_gdp_qoq_hi68')}). No monthly activity data for "
            f"the quarter are out yet, so the estimate will move as releases arrive.",
            f"Track record: over the last eight quarters, with a full quarter of monthly data, the DFM's root mean "
            f"squared error was {f.v('nowcast_rmse_dfm')}, against {f.v('nowcast_rmse_ar1')} for a simple "
            f"autoregressive benchmark.",
        ],
        "figures": [
            {"chart": "growth_contributions", "caption": "Contributions to annual GDP growth (percentage points)",
             "source": "Central Bank of Chile (BCCh) and own calculations. Chained volumes, s.a.; imports enter negatively."},
            {"chart": "imacec", "caption": "IMACEC, seasonally adjusted", "source": "BCCh. Index 2018=100, spliced."},
            {"chart": "nowcast", "caption": "GDP nowcast: out-of-sample track record (% q/q s.a.)",
             "source": "Own calculations. Pseudo real time using the current data vintage."},
        ],
    })
    add({
        "id": "labour", "title": "Labour market",
        "paragraphs": [
            f"Unemployment stood at {f.v('unemployment')} (s.a.) in {f.period('unemployment')}, "
            f"{f.v('unemployment_chg_12m', absolute=True)} {'higher' if V('unemployment_chg_12m') > 0 else 'lower'} "
            f"than a year earlier. Wages are up {f.v('wages_nominal_yoy')} y/y in nominal terms and "
            f"{f.v('wages_real_yoy')} in real terms."
            + (" Real wage gains despite rising unemployment support household income but keep services costs high."
               if V("wages_real_yoy") > 1 and V("unemployment_chg_12m") > 0 else ""),
        ],
        "figures": [{"chart": "labour", "caption": "Unemployment and real wages",
                     "source": "OECD (unemployment, s.a.); INE via BCCh (wage index)."}],
    })
    add({
        "id": "inflation", "title": "Inflation and expectations",
        "paragraphs": [
            f"Chile targets {f.v('inflation_target')} CPI inflation over a two-year horizon, with a tolerance range of "
            f"{f.v('target_band_low')} to {f.v('target_band_high')}. Headline inflation was {f.v('cpi_yoy')} in "
            f"{f.period('cpi_yoy')}, {band}. The gap with underlying inflation is unusually wide: CPI excluding "
            f"volatiles is up {f.v('cpi_core_yoy')}, CPI excluding food and energy {f.v('cpi_sae_yoy')}, while volatile "
            f"items (fresh food, fuel) are up {f.v('cpi_volatile_yoy')}.",
            f"Within core, services run at {f.v('cpi_services_core_yoy')} and goods at {f.v('cpi_goods_core_yoy')}."
            + (" Services above target and goods below it is the usual mix when demand is soft but labour costs rise."
               if V("cpi_services_core_yoy") > tgt > V("cpi_goods_core_yoy") else ""),
            f"Expectations are anchored at the policy horizon. The central bank's monthly survey of economists (EEE) "
            f"puts inflation at {f.v('infl_exp_eee_23m')} 23 months ahead and {f.v('infl_exp_eee_11m')} 11 months "
            f"ahead: the volatile-item spike is seen as temporary, but not immediately so. Traders in the fortnightly "
            f"financial survey (EOF) expect {f.v('infl_exp_eof_12m')} over 12 months. The 10-year breakeven from "
            f"nominal (BCP) versus inflation-indexed (BCU) bonds is {f.v('breakeven_10y')}, which also carries term "
            f"and liquidity premia.",
        ],
        "figures": [
            {"chart": "inflation", "caption": "Headline and core CPI inflation (% y/y)",
             "source": "INE via BCCh. Core = CPI excluding volatiles (BCCh analytical measure, spliced)."},
            {"chart": "infl_components", "caption": "CPI components (% y/y)", "source": "INE via BCCh."},
            {"chart": "expectations", "caption": "EEE inflation expectations (%)", "source": "BCCh, EEE (median)."},
        ],
    })
    add({
        "id": "policy", "title": "Monetary policy and the neutral rate",
        "paragraphs": [
            f"The policy rate is {f.v('tpm')}, {f.v('tpm_chg_12m', absolute=True)} "
            f"{'below' if V('tpm_chg_12m') < 0 else 'above'} its level a year ago. Net of one-year inflation "
            f"expectations, the ex-ante real rate is {f.v('real_rate_exante')}, "
            f"{f.v('policy_stance_exante', sign=True)} relative to our neutral estimate.",
            f"The neutral rate cannot be observed, so we triangulate. An adapted Holston-Laubach-Williams model for a "
            f"small open economy gives {f.v('r_star_hlw')} (standard error {f.v('r_star_hlw_se')}). The real-rate trend "
            f"in our semi-structural model (QPM) is {f.v('r_star_qpm')}; the long-run means of the BVAR imply "
            f"{f.v('r_star_bvar')}; survey long-run expectations for the policy rate and inflation imply "
            f"{f.v('r_star_survey')}. The average, {f.v('r_star_estimate')}, means a nominal neutral rate of "
            f"{f.v('neutral_nominal')}. Uncertainty is large: under alternative signal-to-noise assumptions the HLW "
            f"estimate ranges from {f.v('r_star_hlw_grid_low')} to {f.v('r_star_hlw_grid_high')}.",
            f"Using that neutral rate, a classic Taylor rule prescribes {f.v('taylor_1993')} and an inertial version "
            f"{f.v('taylor_inertial')}. The central bank's historical reaction function, estimated over "
            f"{f.literal('2002–2019')}, implies {f.v('reaction_implied_tpm')} on headline inflation and "
            f"{f.v('reaction_implied_tpm_core')} on core. " + _rules(f),
        ],
        "figures": [
            {"chart": "neutral", "caption": "Neutral real rate: estimates and the ex-ante real rate (%)",
             "source": "Own calculations. HLW shown with ±1 filtering standard error."},
            {"chart": "gaps", "caption": "Output gap: statistical and structural estimates (% of potential GDP)",
             "source": "Own calculations. Statistical = average of two-sided HP, one-sided HP and Hamilton. "
                       "The pandemic period is off scale."},
            {"chart": "policy", "caption": "Policy rate and policy rules (%)", "source": "BCCh; own calculations."},
        ],
    })
    add({
        "id": "financial", "title": "Financial conditions and the external environment",
        "paragraphs": [
            f"The peso curve is {'upward' if V('slope_10y_2y') > 0 else 'downward'}-sloping: central bank peso bonds "
            f"(BCP) yield {f.v('bcp_2y')} at two years and {f.v('bond_10y')} at ten, a spread of "
            f"{f.v('slope_10y_2y')}. Ten-year BCU bonds, denominated in the inflation-indexed unit of account (UF), "
            f"yield {f.v('bcu_10y')} in real terms"
            + (", above our neutral range, consistent with positive term premia." if V("bcu_10y") > V("r_star_estimate_high")
               else "."),
            f"The peso averaged {f.v('usdclp')} in {f.period('usdclp')} ({f.v('usdclp_yoy', sign=True)} y/y). Copper "
            f"averaged {f.v('copper')} in {f.period('copper')}, {f.v('copper_yoy', sign=True)} on a year earlier"
            + (", a terms-of-trade tailwind." if V("copper_yoy") > 5 else
               (", a terms-of-trade headwind." if V("copper_yoy") < -5 else "."))
            + f" The US federal funds rate is {f.v('fed_funds')}.",
        ],
        "figures": [
            {"chart": "curve", "caption": "Policy rate and central bank bond yields (%, monthly average)",
             "source": "BCCh, secondary market."},
            {"chart": "external", "caption": "Copper and the exchange rate", "source": "IMF/FRED (copper); BCCh (observed dollar)."},
        ],
    })
    add({
        "id": "outlook", "title": "Outlook and risks",
        "paragraphs": [
            "We project with two models built on different logic. The semi-structural QPM imposes economic "
            "relationships (an IS curve, a Phillips curve, a policy rule and interest parity). The steady-state BVAR "
            "lets historical correlations speak, anchored to explicit long-run means. Both bring inflation back "
            "towards target; they disagree on how fast activity recovers.",
            f"By {f.period('proj_qpm_gdp_yoy_h4')}, the QPM projects annual GDP growth of {f.v('proj_qpm_gdp_yoy_h4')} "
            f"(68% band {f.v('proj_qpm_gdp_yoy_h4_lo68')} to {f.v('proj_qpm_gdp_yoy_h4_hi68')}) as the output gap "
            f"closes; the BVAR is more cautious at {f.v('proj_bvar_gdp_yoy_h4')} ({f.v('proj_bvar_gdp_yoy_h4_lo68')} to "
            f"{f.v('proj_bvar_gdp_yoy_h4_hi68')}). Inflation would be {f.v('proj_qpm_cpi_yoy_h4')} (QPM) or "
            f"{f.v('proj_bvar_cpi_yoy_h4')} (BVAR), and {f.v('proj_qpm_cpi_yoy_h8')} or {f.v('proj_bvar_cpi_yoy_h8')} "
            f"by {f.period('proj_qpm_cpi_yoy_h8')}.",
            f"The QPM-consistent policy rate path "
            + ("falls" if V("proj_qpm_tpm_h4") < V("tpm") - 0.05 else "rises" if V("proj_qpm_tpm_h4") > V("tpm") + 0.05
               else "holds")
            + f" to {f.v('proj_qpm_tpm_h4')} in a year and {f.v('proj_qpm_tpm_h8')} in two"
            + (", below the nominal neutral rate because the output gap stays negative" if V("proj_qpm_tpm_h8") <
               V("neutral_nominal") and V("output_gap_qpm") < 0 else "")
            + f". The BVAR, which imposes no rule, has {f.v('proj_bvar_tpm_h4')} and {f.v('proj_bvar_tpm_h8')}.",
            "Risks. Upside for inflation: second-round effects from volatile items through indexation or wages, and "
            f"a weaker peso. Downside for activity: the investment slump of {f.period('gfcf_qoq')} proving persistent. "
            f"Bands are wide because shocks are estimated on a sample that includes the {f.literal('2021–2023')} "
            "inflation surge, and they ignore the effective lower bound on the policy rate.",
        ],
        "figures": [{"chart": "fans", "caption": "Projections with 68% and 90% bands: QPM and BVAR",
                     "source": "Own calculations. Simulated paths with state/parameter and shock uncertainty."}],
    })
    add(_final_assessment(f))
    out["sections"] = S
    out["llm_note"] = ("Drafting. Section text and key messages were written with the help of a language model, "
                       "starting from a rule-based draft. The model never writes numbers: it uses placeholders that the "
                       "system fills with verified values, and a separate review step checks the text against the "
                       "figures. Sections that fail either check fall back to the rule-based draft.")
    out["annex_labels"] = {
        "proj_title": "Projections (median and bands)", "proj_header": ["Model / variable", "Period", "Median",
                                                                         "68%", "90%"],
        "models": {"qpm": "QPM", "bvar": "BVAR"},
        "vars": {"gdp_yoy": "GDP, % y/y", "cpi_yoy": "CPI, % y/y", "tpm": "Policy rate, %"},
        "rstar_title": "Neutral real rate: estimates", "rstar_header": ["Method", "Estimate", "Uncertainty"],
        "rstar_rows": {"r_star_hlw": "Adapted HLW (s.e.)", "r_star_qpm": "QPM (s.d.)", "r_star_bvar": "BVAR (s.d.)",
                       "r_star_survey": "EEE long run", "r_star_estimate": "Average (range)"},
        "quality_title": "Data quality checks", "quality_header": ["Outcome", "Checks"],
        "quality_rows": {"ok": "Passed", "warn": "Warnings", "fail": "Failures"},
        "to": "to",
    }
    out["annex"] = {
        "title": "Methodological annex",
        "paragraphs": [
            "Data. The primary source is the Central Bank of Chile's statistical database (BDE API), backed up by "
            "the BIS, OECD, IMF, World Bank and FRED. Series are cross-checked against an alternative source where one "
            "exists; quality checks (timeliness, gaps, outliers, cross-source agreement) are summarised below. Every "
            "number in this report comes from a single facts file with stable identifiers and is validated "
            "automatically.",
            "Neutral rate (adapted HLW). Holston, Laubach and Williams (2017) with three changes for Chile: an ex-ante "
            "real rate built from survey expectations, exchange-rate pass-through in the Phillips curve, and the "
            "pandemic period excluded. On Chilean data maximum likelihood does not identify the neutral rate (the "
            "problem documented by Buncic, 2022), so we report the posterior mode under explicit priors, with the "
            "non-growth component mean-reverting.",
            "Semi-structural model (QPM). A gap model for a small open economy in the tradition of Berg, Karam and "
            "Laxton (2006): rational expectations, separate core and volatile inflation, and unobserved trends "
            "estimated with the Kalman filter. Elasticities are calibrated; shock volatilities, the steady-state real "
            "rate and trend growth are estimated.",
            "Steady-state BVAR (Villani, 2009). Six quarterly variables, four lags, a Minnesota prior and explicit "
            "priors on long-run means (inflation target, trend growth, neutral rate); Gibbs sampling.",
            "Nowcast (DFM). Mixed-frequency dynamic factor model (Bańbura and Modugno, 2014) with a real block "
            "(IMACEC, labour market) and a financial block (copper, equities, exchange rate).",
        ],
    }
    return out
