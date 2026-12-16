"""Coahuila: convocatorias de licitación en el Periódico Oficial del Estado.

La Secretaría de Finanzas protege su portal con una verificación anti-robots que no se salta.
El Periódico Oficial (periodico.segobcoahuila.gob.mx) publica un índice por mes
(``ConsultaIndices.asp?Ano=AAAA&Mes=M``): una tabla con fecha, tomo, número de ejemplar, tipo y
sumario, donde cada publicación es un párrafo ("LICITACIÓN Pública Nacional número
CEAS-LPN-CO-E001-2026, emitida por …"), con la liga al PDF del ejemplar
(``/ArchivosPO/X.pdf``). De ahí salen número, convocante y fecha.

Los PDF son escaneos (el objeto y las fechas solo saldrían con OCR) y el Periódico trae solo
una parte de las licitaciones (obra de SIDUM, agua, Instituto Electoral y municipios). Las
compras de Finanzas no se publican ahí. El estatus lo estima la fecha de publicación.
"""

from __future__ import annotations

import html
import re
from datetime import date, timedelta
from typing import Any

from ..http import PoliteClient
from ..text import clean

BASE = "https://periodico.segobcoahuila.gob.mx/"
FIRST_YEAR = 2025
MONTHS = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
    "agosto": 8, "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
}  # fmt: skip
_ROW = re.compile(
    r"<tr>\s*<td>(.*?)</td>\s*<td>([^<]*)</td>\s*<td>([^<]*)</td>\s*<td>([^<]*)</td>\s*"
    r"<td>([^<]*)</td>\s*<td[^>]*>(.*?)</td>\s*</tr>",
    re.S,
)
_NUM = re.compile(r"\b((?:[A-Z]+-)*(?:LPN|LPE|LP|LO|LA)[-A-Z0-9/]*?\d{3}[-/]\d{4})\b")
_DATE = re.compile(r"(\d{1,2})\s+de\s+([a-záéíóú]+)\s+de\s+(\d{4})", re.I)
_BY = re.compile(
    r"(?:emitida|convocada|que emite|publicada)\s+por\s+(?:el|la|los|las)?\s*(.+?)\.?$", re.I
)
# Prefijo del número → convocante, cuando el sumario no dice "emitida por".
PREFIXES = {
    "SIDUM": "Secretaría de Infraestructura, Desarrollo Urbano y Movilidad",
    "CEAS": "Comisión Estatal de Aguas y Saneamiento de Coahuila",
    "IEC": "Instituto Electoral de Coahuila",
}
_MUNICIPAL = re.compile(r"municipi|ayuntamiento|SIMAS|Aguas de", re.I)
_FEDERAL = re.compile(r"^(LA|LO|IA|IO|AA|AO)-", re.I)


def _day(value: str) -> str | None:
    m = _DATE.search(value)
    month = MONTHS.get(m.group(2).lower()) if m else None
    if not m or not month:
        return None
    try:
        return date(int(m.group(3)), month, int(m.group(1))).isoformat()
    except ValueError:
        return None


def parse_index(page: str) -> list[dict[str, Any]]:
    records: dict[str, dict[str, Any]] = {}
    for links, fecha, _tomo, _num, _tipo, sumario in _ROW.findall(page):
        pdf = re.search(r"verPDFpc\.asp\?file=([^'\"&]+)", links)
        url = BASE + "ArchivosPO/" + pdf.group(1) if pdf else BASE
        published = _day(html.unescape(fecha))
        for paragraph in re.split(r"</?p[^>]*>", sumario):
            text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", paragraph))).strip()
            if not re.search(r"licitaci", text, re.I) or re.search(r"fe de erratas", text, re.I):
                continue
            by = _BY.search(text)
            buyer = clean(by.group(1)) if by else None
            for numero in dict.fromkeys(_NUM.findall(text)):
                if _FEDERAL.match(numero):
                    continue  # federales: ya vienen de ComprasMX
                records.setdefault(
                    numero,
                    {
                        "id": f"coah:{numero}",
                        "fuente": "coahuila",
                        "fuente_id": numero,
                        "numero": numero,
                        "titulo": text[:300],
                        "comprador": buyer
                        or next((v for k, v in PREFIXES.items() if k in numero), None)
                        or "Gobierno del Estado de Coahuila",
                        "entidad": "Coahuila",
                        "orden_gobierno": "Municipal" if _MUNICIPAL.search(text) else "GEM",
                        "tipo_procedimiento": "Licitación pública",
                        "estatus_fuente": "Convocatoria publicada",
                        "estatus": "abierta",
                        "publicado": published,
                        "url": url,
                    },
                )
    return list(records.values())


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    months: list[tuple[int, int]] = []
    if backfill:
        months = [
            (y, m)
            for y in range(FIRST_YEAR, today.year + 1)
            for m in range(1, 13)
            if (y, m) <= (today.year, today.month)
        ]
    else:
        previous = today.replace(day=1) - timedelta(days=1)
        months = [(previous.year, previous.month), (today.year, today.month)]
    records: dict[str, dict[str, Any]] = {}
    for year, month in months:
        page = client.get_ok(BASE + "ConsultaIndices.asp", params={"Ano": year, "Mes": month}).text
        for rec in parse_index(page):
            records.setdefault(rec["id"], rec)
    return list(records.values())
