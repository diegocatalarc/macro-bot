"""Formato de cifras por idioma y trazabilidad: toda cifra del texto pasa por aquí.

`Fmt` lee `facts.json`, formatea según la guía de estilo del idioma (coma decimal en ES, punto en EN) y
registra cada cadena emitida. `validate_text` comprueba que el texto final no contenga dígitos que no
hayan sido emitidos por `Fmt` (regla: ninguna cifra inventada).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

MONTHS = {
    "es": ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
           "noviembre", "diciembre"],
    "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
           "November", "December"],
}
QUARTERS = {"es": ["primer", "segundo", "tercer", "cuarto"], "en": ["first", "second", "third", "fourth"]}
UNIT = {
    "es": {"%": "%", "pp": " pp", "pb": " pb", "CLP/USD": " pesos por dólar", "USD/t": " USD/t",
           "USD/barril": " USD/barril", "% del PIB potencial": "% del PIB potencial", "% del PIB": "% del PIB",
           "pp del PIB": " pp del PIB", "índice": ""},
    "en": {"%": "%", "pp": " pp", "pb": " bp", "CLP/USD": " pesos per dollar", "USD/t": " USD/t",
           "USD/barril": " USD/bbl", "% del PIB potencial": "% of potential GDP", "% del PIB": "% of GDP",
           "pp del PIB": " pp of GDP", "índice": ""},
}


class UnknownFact(KeyError):
    pass


@dataclass
class Fmt:
    facts: dict
    lang: str
    emitted: set[str] = field(default_factory=set)
    used_ids: set[str] = field(default_factory=set)
    id_log: list[str] = field(default_factory=list)   # orden de uso: permite atribuir ids a cada sección

    # ------------------------------------------------------------------ números
    def _num(self, x: float, decimals: int, sign: bool = False) -> str:
        s = f"{abs(x):,.{decimals}f}"
        if self.lang == "es":   # 1,234.5 → 1.234,5
            s = s.replace(",", "\u0001").replace(".", ",").replace("\u0001", ".")
        neg = x < 0 and round(abs(x), decimals) != 0
        prefix = "−" if neg else ("+" if sign and round(x, decimals) != 0 else "")
        return prefix + s

    def _emit(self, s: str) -> str:
        self.emitted.add(s)
        return s

    def get(self, fid: str) -> dict:
        if fid not in self.facts:
            raise UnknownFact(fid)
        self.used_ids.add(fid)
        self.id_log.append(fid)
        return self.facts[fid]

    def ids_since(self, mark: int) -> list[str]:
        return sorted(set(self.id_log[mark:]))

    def has(self, *fids: str) -> bool:
        return all(f in self.facts for f in fids)

    def value(self, fid: str) -> float:
        return float(self.get(fid)["value"])

    def v(self, fid: str, decimals: int | None = None, sign: bool = False, unit: bool = True,
          absolute: bool = False) -> str:
        """Cifra con su unidad: v("cpi_yoy") → "4,5%" / "4.5%"."""
        f = self.get(fid)
        d = f["decimals"] if decimals is None else decimals
        if decimals is None and f["unit"] in ("%", "pp", "% del PIB potencial", "% del PIB"):
            d = min(d, 1)   # guía de estilo: un decimal en el texto para tasas y porcentajes
        x = abs(f["value"]) if absolute else f["value"]
        u = UNIT[self.lang].get(f["unit"], f" {f['unit']}") if unit else ""
        return self._emit(self._num(x, d, sign) + u)

    def num(self, x: float, decimals: int = 1, sign: bool = False, unit: str = "") -> str:
        """Cifra DERIVADA de facts (p. ej. una diferencia entre dos ids). Úsese solo con valores de `value()`."""
        return self._emit(self._num(x, decimals, sign) + unit)

    # ------------------------------------------------------------------ períodos
    def period(self, fid_or_period: str, short: bool = False) -> str:
        p = self.facts[fid_or_period]["period"] if fid_or_period in self.facts else fid_or_period
        if fid_or_period in self.facts:
            self.used_ids.add(fid_or_period)
            self.id_log.append(fid_or_period)
        return self._emit(self.period_label(str(p), short))

    def period_label(self, p: str, short: bool = False) -> str:
        m = re.fullmatch(r"(\d{4})Q([1-4])", p.replace("-", ""))
        if m:
            y, q = m.group(1), int(m.group(2))
            if short:
                return f"{y}-T{q}" if self.lang == "es" else f"{y}-Q{q}"
            return (f"{QUARTERS['es'][q - 1]} trimestre de {y}" if self.lang == "es"
                    else f"the {QUARTERS['en'][q - 1]} quarter of {y}")   # EN: el artículo va con el período
        n = re.fullmatch(r"(\d+)q", p)   # código neutro: "8q" = últimos 8 trimestres
        if n:
            return f"últimos {n.group(1)} trimestres" if self.lang == "es" else f"the last {n.group(1)} quarters"
        if p in ("est", "assumption"):
            return {("es", "est"): "estimación", ("en", "est"): "estimate",
                    ("es", "assumption"): "supuesto", ("en", "assumption"): "assumption"}[(self.lang, p)]
        m = re.fullmatch(r"(\d{4})-(\d{2})", p)
        if m:
            y, mo = m.group(1), int(m.group(2))
            name = MONTHS[self.lang][mo - 1]
            return f"{name} de {y}" if self.lang == "es" else f"{name} {y}"
        return p

    def date_label(self, iso: str) -> str:
        y, m, d = iso.split("-")
        mo = MONTHS[self.lang][int(m) - 1]
        return self._emit(f"{int(d)} de {mo} de {y}" if self.lang == "es" else f"{mo} {int(d)}, {y}")

    def literal(self, s: str) -> str:
        """Número que no es una cifra económica (p. ej. un horizonte "8 trimestres", un año en un título)."""
        return self._emit(s)


# Números DEFINICIONALES permitidos sin pasar por facts: horizontes que forman parte del nombre de un
# indicador ("a 23 meses", "10 años"), niveles de bandas ("68%"), años de citas bibliográficas y
# conteos pequeños de modelos. Cualquier otra cifra debe venir de `Fmt`.
DEFINITIONAL = [
    re.compile(r"\b\d{1,2}(?=[ -](meses|años|trimestres|months?|years?|quarters?|month|year)\b)"),
    re.compile(r"\b(68|90)%"),
    re.compile(r"(?<=\()(19|20)\d{2}(?=\))|(?<=, )(19|20)\d{2}(?=\))|(?<=y )(19|20)\d{2}(?=\))|(?<=and )(19|20)\d{2}(?=\))"),
]


def validate_text(text: str, fmt: Fmt) -> list[str]:
    """Devuelve los fragmentos con dígitos que no vienen de `fmt` (vacío = texto válido)."""
    rest = text
    for s in sorted(fmt.emitted, key=len, reverse=True):
        # solo coincidencias completas: no borrar el "2" dentro de "2017" ni el "1,1" dentro de "1,15"
        rest = re.sub(rf"(?<![\d.,]){re.escape(s)}(?![\d]|[.,]\d)", " ", rest)
    for rx in DEFINITIONAL:
        rest = rx.sub(" ", rest)
    bad = []
    for m in re.finditer(r"\S*\d\S*", rest):
        bad.append(m.group(0))
    return bad
