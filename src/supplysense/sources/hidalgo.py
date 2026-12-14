"""Hidalgo: obra pública de la Secretaría de Infraestructura Pública y Desarrollo Urbano
Sostenible (SIPDUS), s-infraestructura.hidalgo.gob.mx.

El sitio es una aplicación React que trae sus datos dentro del JavaScript
(``static/js/main.<hash>.js``, unos 2.5 MB): un arreglo por año desde 2018 con número
("Licitación Pública No. EO-SIPDUS-N159-2024."), vigencia de venta de bases en texto
("del 14 al 28 de octubre de 2024"), objeto con su localidad, liga a las bases (RAR) y las
actas publicadas (aclaraciones, apertura, fallo). Lo vigente trae además ``start`` y ``end``
en ISO. Las ligas se arman con variables del propio JavaScript
(``"".concat(md,"66/N248/N248.rar")``), que se resuelven aquí.

La etapa sale de las actas: con fallo, concluida; con apertura, en evaluación; si no, abierta
mientras dure la venta de bases. No hay ganador ni monto fuera de los PDF escaneados. Las
compras de la Oficialía Mayor (sistema SIOM) traen el objeto solo en PDF: no se leen todavía.
Se rompe si cambia la forma del JavaScript; entonces el listado viene vacío y el pipeline lo
reporta.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from ..http import FetchError, PoliteClient
from ..text import clean

BASE = "https://s-infraestructura.hidalgo.gob.mx/"
MONTHS = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
    "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11,
    "diciembre": 12,
}  # fmt: skip
BUYERS = {
    "SIPDUS": "Secretaría de Infraestructura Pública y Desarrollo Urbano Sostenible (Hidalgo)",
    "SOPOT": "Secretaría de Obras Públicas y Ordenamiento Territorial (Hidalgo)",
}
_BUNDLE = re.compile(r"static/js/main\.[0-9a-f]+\.js")
_STR = r'"((?:[^"\\]|\\.)*)"'
_FIELD = re.compile(r"(\w+):" + _STR)
_URL = re.compile(r'urlAnexos:(?:""\.concat\((\w+),' + _STR + r"\)|" + _STR + ")")
_DEF = re.compile(r"\b(\w{1,3})=" + _STR)
_DEF_PLUS = re.compile(r"\b(\w{1,3})=(\w{1,3})\+" + _STR)
_NUMBER = re.compile(r"\b([A-Z]{2}-[A-Z]+-[A-Z]?\d+-\d{4})")
_RANGE = re.compile(
    r"(\d{1,2})(?:\s+de\s+([a-záéíóú]+)(?:\s+de\s+(\d{4}))?)?\s+al?\s+(\d{1,2})\s+de\s+"
    r"([a-záéíóú]+)(?:\s+de\s+(\d{4}))?",
    re.I,
)


def _month(word: str | None) -> int | None:
    """Mes en español; tolera una letra de más al inicio ("aoctubre")."""
    word = (word or "").lower()
    return MONTHS.get(word) or MONTHS.get(word[1:])


def unescape(value: str) -> str:
    """Escapes de JavaScript (``\\xf3``, ``\\u00e1``, ``\\"``) a texto."""
    value = re.sub(r"\\x([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), value)
    value = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), value)
    return value.replace('\\"', '"').replace("\\n", " ").replace("\\\\", "\\")


def sale_period(text: str | None, year: int | None = None) -> tuple[str | None, str | None]:
    """ "del 30 de noviembre al 7 de diciembre de 2020" → ("2020-11-30", "2020-12-07"). Sin
    año en el texto, ``year`` (el del número del procedimiento)."""
    m = _RANGE.search(text or "")
    if not m:
        return None, None
    d1, m1, y1, d2, m2, y2 = m.groups()
    end_month = _month(m2)
    start_month = _month(m1 or m2)
    if not end_month or not start_month or not (y2 or year):
        return None, None
    end_year = int(y2) if y2 else int(year or 0)
    if year and abs(end_year - year) > 1:  # "de 2015 de 2025": manda el año del número
        end_year, y1 = year, None
    start_year = int(y1) if y1 else (end_year - 1 if start_month > end_month else end_year)
    try:
        start = date(start_year, start_month, int(d1)).isoformat()
        end = date(end_year, end_month, int(d2)).isoformat()
    except ValueError:
        return None, None
    return start, end


def variables(js: str) -> dict[str, str]:
    """Variables de texto del JavaScript, resolviendo ``a=b+"…"`` en cadena."""
    out = {name: unescape(value) for name, value in _DEF.findall(js)}
    for _ in range(3):
        for name, other, suffix in _DEF_PLUS.findall(js):
            if other in out:
                out[name] = out[other] + unescape(suffix)
    return out


def _objects(js: str) -> list[str]:
    """Cada objeto con ``numProcedimiento``, incluidas sus actas (``resultados:[…]``)."""
    found = []
    for m in re.finditer(r"\{numProcedimiento:", js):
        end = js.find("}", m.start())
        nested = js.find("resultados:[", m.start(), end)
        if nested != -1:
            end = js.find("]}", nested) + 1
        found.append(js[m.start() : end + 1])
    return found


def parse_bundle(js: str, today: date) -> list[dict[str, Any]]:
    names = variables(js)
    records: dict[str, dict[str, Any]] = {}
    for obj in _objects(js):
        fields = {k: unescape(v) for k, v in _FIELD.findall(obj)}
        label = fields.get("numProcedimiento", "")
        number = _NUMBER.search(label)
        if not number:
            continue
        numero = number.group(1)
        if numero.startswith(("LO-", "IO-", "AO-")):
            continue  # federales: ya vienen de ComprasMX
        start, end = fields.get("start"), fields.get("end")
        if not (start and end):
            start, end = sale_period(fields.get("vigencia"), int(numero[-4:]))
        url_match = _URL.search(obj)
        url = None
        if url_match:
            var, suffix, plain = url_match.groups()
            if plain:
                url = unescape(plain)
            elif var in names:
                url = names[var] + unescape(suffix)
        actas = (
            " ".join(fields.get(k, "") for k in fields if k.startswith("resultado"))
            + " "
            + " ".join(re.findall(r'resultado:"([^"]*)"', obj))
        )
        actas = actas.lower()
        if "fallo" in actas:
            estatus = "concluida"
        elif "apertura" in actas:
            estatus = "en_evaluacion"
        elif end and end >= today.isoformat():
            estatus = "abierta"
        else:
            estatus = "en_evaluacion"
        kind = (fields.get("procedimiento") or label).lower()
        dependencia = numero.split("-")[1]
        records[numero] = {
            "id": f"hgo:{numero}",
            "fuente": "hidalgo",
            "fuente_id": numero,
            "numero": numero,
            "titulo": clean(fields.get("descripcionProcedimiento")) or numero,
            "comprador": BUYERS.get(dependencia, dependencia),
            "entidad": "Hidalgo",
            "orden_gobierno": "GEM",
            "tipo_procedimiento": "Invitación a cuando menos tres personas"
            if "invitaci" in kind
            else "Licitación pública",
            "tipo_contratacion": "Obra pública",
            "estatus_fuente": clean(fields.get("vigencia")),
            "estatus": estatus,
            "publicado": start,
            "registro": end,
            "url": url or BASE,
        }
    return list(records.values())


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    index = client.get_ok(BASE).text
    bundle = _BUNDLE.search(index)
    if not bundle:
        raise FetchError("Hidalgo SIPDUS: no se encontró el JavaScript con los datos")
    return parse_bundle(client.get_ok(BASE + bundle.group(0)).text, today)
