"""Tijuana: licitaciones públicas de la Oficialía Mayor del Ayuntamiento (tijuana.gob.mx).

``/dependencias/OM/index.aspx`` es una sola página HTML con una tabla por administración ("XXV",
"XXIV") o por año (2021 y anteriores, desde 2011). Cada renglón trae el número
(``ADQ-2026-LP-021-XXV``) con una etiqueta de estatus (activa, concluida, desierta, cancelada),
el objeto, el texto de la fecha, hora y lugar de recepción y apertura de propuestas ("… el día
martes 22 de diciembre del 2026 a las 11:00 hrs") y las ligas a la convocatoria y a las bases en
PDF. No hay fecha de publicación, ganador ni monto.

La convocatoria es un escaneo. Las bases a veces tienen texto: de ellas salen la fecha de
publicación y el calendario (junta, apertura y fallo). Casi todas las bases son escaneos de 1 a
25 MB: antes de bajarlas se pregunta su tamaño y no se leen las grandes.
"""

from __future__ import annotations

import html
import io
import logging
import re
from datetime import date
from typing import Any
from urllib.parse import urljoin

from ..dates import MONTHS, recent_years
from ..http import PoliteClient
from ..text import clean, fold

BASE = "https://www.tijuana.gob.mx/dependencias/OM/"
LIST_URL = BASE + "index.aspx"
BUYER = "Municipio de Tijuana"
FIRST_YEAR = 2025
DETAIL_DAYS = 45
# Las bases con texto pesan menos de 1 MB; las escaneadas, de 1 a 25 MB.
MAX_PDF_BYTES = 3_000_000
STATUS = {
    "activa": "abierta",
    "concluida": "concluida",
    "concuida": "concluida",  # así aparece una vez en el portal
    "desierta": "desierta",
    "cancelada": "cancelada",
}
_COMMENT = re.compile(r"<!--.*?-->", re.S)
_ROW = re.compile(r"<tr>(.*?)</tr>", re.S)
_CELL = re.compile(r"<td>(.*?)</td>", re.S)
_LABEL = re.compile(r'<span class="label[^"]*">\s*([^<]+?)\s*</span>')
_LINK = re.compile(r'<a href="([^"]+)"[^>]*>\s*([^<]+?)\s*</a>')
_NUMBER = re.compile(r"\b(ADQ-(20\d{2})-([A-Z]+)-\d+(?:-[A-Z0-9]+)*)\b")
_DAY = re.compile(r"(\d{1,2})\s+(?:de\s+)?([a-z]+)\s+del?\s+(\d{4})")
_TIME = re.compile(r"(\d{1,2}):(\d{2})")
_OPENING_TIME = re.compile(r"apertura\s+(?:a\s+las\s+)?(\d{1,2}):(\d{2})")
_UNIT = re.compile(
    r"\bpara\s+(?:la|el)\s+((?:Direcci[oó]n|Subdirecci[oó]n|Secretar[ií]a|Oficial[ií]a|"
    r"Tesorer[ií]a|Sindicatura|Instituto|Coordinaci[oó]n|Delegaci[oó]n|Departamento|"
    r"Consejer[ií]a|Unidad|Sistema|Comisi[oó]n|Patronato)\b.+?)\s+del\s+(?:H\.\s*)?"
    r"(?:XXV\s+)?Ayuntamiento",
    re.I,
)
# Bases con texto: "a partir del día de la publicación de la convocatoria (09 de diciembre de
# 2026)" y el "CALENDARIO DE EVENTOS" con fechas 21/12/2026, 11:00 HORAS.
_PUBLISHED = re.compile(r"publicaci[oó]n de la convocatoria\s*\((\d{1,2} de [a-z]+ de \d{4})\)")
_EVENT = r"[^/]{0,120}?(\d{1,2}/\d{1,2}/\d{4}),?\s*(\d{1,2}):(\d{2})"
_JUNTA = re.compile(r"junta de aclaraciones" + _EVENT)
_APERTURA = re.compile(r"apertura de proposiciones" + _EVENT)
_FALLO = re.compile(r"(?:asignacion de contrato\s*/\s*)?fallo" + _EVENT)


def _text(fragment: str) -> str:
    return clean(html.unescape(re.sub(r"<[^>]+>", " ", fragment))) or ""


def _when(value: str) -> str | None:
    """``… el día martes 22 de diciembre del 2026 a las 11:00 hrs`` → ``2026-12-22T11:00:00``;
    con "recepción a partir de las 13:30 hrs, apertura 14:00 hrs" vale la hora de apertura."""
    text = fold(value)
    m = _DAY.search(text)
    if not m or m.group(2) not in MONTHS:
        return None
    try:
        day = date(int(m.group(3)), MONTHS[m.group(2)], int(m.group(1))).isoformat()
    except ValueError:
        return None
    rest = text[m.end() :]
    t = _OPENING_TIME.search(rest) or _TIME.search(rest)
    if t and int(t.group(1)) < 24:
        return f"{day}T{int(t.group(1)):02d}:{t.group(2)}:00"
    return day


def _contract(titulo: str) -> str | None:
    head = fold(titulo)
    if head.startswith("arrendamiento") or (
        head.startswith("contratacion") and "arrendamiento" in head[:60]
    ):
        return "Arrendamiento"
    if head.startswith(("adquisicion", "suministro", "compra")):
        return "Adquisiciones"
    if head.startswith(("servicio", "contratacion", "prestacion", "mantenimiento")):
        return "Servicios"
    return None


def parse_page(page: str, min_year: int = FIRST_YEAR) -> list[dict[str, Any]]:
    """Un registro por renglón con número ``ADQ-AAAA-…`` de ``min_year`` en adelante."""
    page = _COMMENT.sub("", page)  # cada renglón trae una etiqueta "activa" comentada
    records: dict[str, dict[str, Any]] = {}
    for row in _ROW.findall(page):
        cells = _CELL.findall(row)
        if len(cells) < 4:
            continue
        m = _NUMBER.search(_text(cells[0]))
        if not m or int(m.group(2)) < min_year:
            continue
        numero, kind = m.group(1), m.group(3)
        label = _LABEL.search(cells[0])
        estatus_fuente = label.group(1).strip().lower() if label else ""
        titulo = _text(cells[1]) or numero
        links = {}
        for href, name in _LINK.findall(cells[3]):
            links.setdefault(_text(name).upper(), urljoin(BASE, html.unescape(href)))
        unit = _UNIT.search(titulo)
        records[f"tij:{numero}"] = {
            "id": f"tij:{numero}",
            "fuente": "tijuana",
            "fuente_id": numero,
            "numero": numero,
            "titulo": titulo,
            "comprador": BUYER,
            "unidad": clean(unit.group(1)) if unit else None,
            "entidad": "Baja California",
            "orden_gobierno": "Municipal",
            "tipo_procedimiento": "Licitación pública" if kind == "LP" else None,
            "tipo_contratacion": _contract(titulo),
            "estatus_fuente": estatus_fuente.capitalize() or None,
            "estatus": STATUS.get(estatus_fuente, "abierta"),
            "apertura": _when(_text(cells[2])),
            "url": links.get("CONVOCATORIA") or links.get("BASES") or LIST_URL,
        }
    return list(records.values())


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    min_year = FIRST_YEAR if backfill else recent_years(today)[0]
    return parse_page(client.get_ok(LIST_URL).text, min_year)


def _dmy(m: re.Match[str] | None) -> str | None:
    if not m:
        return None
    day, month, year = (int(x) for x in m.group(1).split("/"))
    try:
        return f"{date(year, month, day).isoformat()}T{int(m.group(2)):02d}:{m.group(3)}:00"
    except ValueError:
        return None


def parse_bases(text: str) -> dict[str, Any]:
    """Fecha de publicación y calendario de eventos de las bases (si tienen texto)."""
    text = fold(re.sub(r"\s+", " ", text))
    out: dict[str, Any] = {}
    if m := _PUBLISHED.search(text):
        day, _, month, _, year = m.group(1).split()
        if month in MONTHS:
            out["publicado"] = date(int(year), MONTHS[month], int(day)).isoformat()
    calendar = text[text.find("calendario de eventos") :] if "calendario de eventos" in text else ""
    out["aclaraciones"] = _dmy(_JUNTA.search(calendar))
    out["apertura"] = _dmy(_APERTURA.search(calendar))
    out["fallo"] = _dmy(_FALLO.search(calendar))
    return {k: v for k, v in out.items() if v}


def pdf_text(data: bytes, pages: int = 5) -> str:
    from pypdf import PdfReader

    logging.getLogger("pypdf").setLevel(logging.ERROR)
    reader = PdfReader(io.BytesIO(data))
    return " ".join((p.extract_text() or "") for p in reader.pages[:pages])


def fetch_detail(client: PoliteClient, rec: dict[str, Any]) -> dict[str, Any]:
    """Las bases están junto a la convocatoria, en ``bases/`` en vez de ``convocatorias/``."""
    if "/convocatorias/" not in rec["url"]:
        return {}
    url = rec["url"].replace("/convocatorias/", "/bases/")
    head = client.request("HEAD", url)
    size = head.headers.get("Content-Length", "")
    if head.status_code != 200 or (size.isdigit() and int(size) > MAX_PDF_BYTES):
        return {}  # no existe o es un escaneo grande: no tiene texto que leer
    data = client.get_ok(url).content
    if not data.startswith(b"%PDF"):
        raise ValueError(f"{rec['numero']}: las bases no son un PDF")
    try:
        return parse_bases(pdf_text(data))
    except Exception as exc:  # pypdf lanza sus propios errores con un PDF dañado
        raise ValueError(f"{rec['numero']}: PDF ilegible ({exc})") from exc
