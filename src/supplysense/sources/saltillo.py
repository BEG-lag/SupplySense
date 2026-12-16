"""Saltillo: licitaciones públicas del municipio (saltillo.gob.mx/licitaciones).

``/licitaciones/`` es una página de WordPress con las licitaciones del año en curso (unas 40 en
2026): número, objeto y fecha de publicación, cada una con liga a su página
(``/licitaciones/msc-tm-033-2026/``), que solo trae la convocatoria en PDF. Los años anteriores
quedan en ``/licitaciones-AAAA/`` (``/licitaciones-2025/``). Convocan la Tesorería Municipal
(``MSC-TM-``), la Dirección de Infraestructura y Obra Pública (``EO-``, obra), el Instituto
Municipal de Movilidad (``IMMUS-``) y el DIF (``SDIFSC/``). Las fe de erratas y modificaciones
aparecen como entradas aparte ("MSC-TM-014-2026 – FE DE ERRATAS") y no se cuentan como
procedimientos.

El portal no publica actas ni estatus: todo entra como abierta y el build lo pasa a evaluación o
a concluida por fechas. El detalle lee la convocatoria (PDF con texto) para las fechas de junta
de aclaraciones, presentación y apertura de propuestas y fallo. Sin ganador ni monto.
"""

from __future__ import annotations

import html
import io
import logging
import re
from datetime import date
from typing import Any

from ..dates import MONTHS, recent_years
from ..http import FetchError, PoliteClient
from ..text import clean, fold

BASE = "https://saltillo.gob.mx"
LIST_URL = BASE + "/licitaciones/"
YEAR_URL = BASE + "/licitaciones-{year}/"
FIRST_YEAR = 2025
DETAIL_DAYS = 45
BUYER = "Municipio de Saltillo"
# Prefijo del número → quién convoca (lo demás es del municipio: Tesorería u Obra Pública).
BUYERS = {
    "immus": "Instituto Municipal de Movilidad Urbana Sostenible de Saltillo",
    "sdifsc": "Sistema para el Desarrollo Integral de la Familia del Municipio de Saltillo",
    "difsc": "Sistema para el Desarrollo Integral de la Familia del Municipio de Saltillo",
}
_HEADING = '<h2 class="stk-block-heading__text">'
_ITEM = re.compile(
    re.escape(_HEADING)
    + r"(.*?)</h2>(.*?)(?="
    + re.escape(_HEADING)
    + r"|stk-button__inner-text|$)",
    re.S,
)
_LINK = re.compile(r'href="([^"]+)"')
_PARAGRAPH = re.compile(r'<p class="stk-block-text__text">(.*?)</p>', re.S)
# "MSC-TM-014-2026 – FE DE ERRATAS": aviso sobre otra licitación, no un procedimiento. Un aviso
# de cancelación cancela la licitación a la que se refiere.
_NOTICE = re.compile(r"fe de erratas|modificaci|aviso|diferimiento|aclaraci|cancelaci", re.I)
_SUFFIX = re.compile(r"\s+[–-]\s+.*$")
_PUBLISHED = re.compile(r"(\d{1,2})\s+([A-Za-zÁÉÍÓÚáéíóú]+),?\s+(\d{4})")
_PAGE = re.compile(re.escape(BASE) + r"/licitaciones/[^/?#]+/?$")
_PDF = re.compile(r'href="(https?://[^"]+/wp-content/uploads/[^"]+\.pdf)"', re.I)
# Fechas de la convocatoria: "10 de diciembre 2026", "14 de diciembre de 2026",
# "31/MARZO/2026" o "11/08/2026", seguidas de la hora ("14:00 horas").
_DATE = (
    r"(\d{1,2})\s*(?:/\s*|\s+de\s+)([a-záéíóú]+)\s*(?:/\s*|,\s*|\s+del?\s+|\s+)(\d{4})"
    r"|(\d{1,2})/(\d{1,2})/+(\d{4})"
)
_TIMED = re.compile(r"(?:" + _DATE + r")[\s,.]*(?:a\s+las\s+)?(\d{1,2}):(\d{2})", re.I)
_JUNTA = re.compile(r"junta\s+de\s+aclaraci", re.I)
# Actos en el orden de la convocatoria y la palabra que debe aparecer antes de su fecha.
_ACTS = (("aclaraciones", ""), ("apertura", "apertura"), ("fallo", "fallo"))


def _text(fragment: str) -> str:
    return clean(html.unescape(re.sub(r"<[^>]+>", " ", fragment))) or ""


def _published(value: str) -> str | None:
    """``08 DICIEMBRE, 2026`` → ``2026-12-08``."""
    m = _PUBLISHED.search(value or "")
    month = MONTHS.get(fold(m.group(2))) if m else None
    if not m or not month:
        return None
    try:
        return date(int(m.group(3)), month, int(m.group(1))).isoformat()
    except ValueError:
        return None


def buyer(numero: str) -> str:
    key = re.split(r"[-/]", fold(numero), maxsplit=1)[0]
    return BUYERS.get(key, BUYER)


def parse_page(page: str) -> list[dict[str, Any]]:
    records: dict[str, dict[str, Any]] = {}
    cancelled = set()
    for heading, body in _ITEM.findall(page):
        numero = _text(heading)
        if not numero:
            continue
        if _NOTICE.search(numero):
            if "cancelaci" in fold(numero):
                cancelled.add(_SUFFIX.sub("", numero))
            continue
        paragraphs = [_text(p) for p in _PARAGRAPH.findall(body)]
        titulo = next((p for p in paragraphs if not _published(p)), None)
        publicado = next((d for d in map(_published, paragraphs) if d), None)
        link = _LINK.search(heading)
        records.setdefault(
            f"salt:{numero}",
            {
                "id": f"salt:{numero}",
                "fuente": "saltillo",
                "fuente_id": numero,
                "numero": numero,
                "titulo": titulo or numero,
                "comprador": buyer(numero),
                "entidad": "Coahuila",
                "orden_gobierno": "Municipal",
                "tipo_procedimiento": "Licitación pública",
                "tipo_contratacion": "Obra pública" if fold(numero).startswith("eo-") else None,
                "estatus": "abierta",
                "estatus_fuente": "Sin actas publicadas",
                "publicado": publicado,
                "url": html.unescape(link.group(1)) if link else LIST_URL,
            },
        )
    for numero in cancelled:
        if rec := records.get(f"salt:{numero}"):
            rec.update(estatus="cancelada", estatus_fuente="Aviso de cancelación")
    return list(records.values())


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    """La página del año en curso y, en enero y febrero (o en la carga inicial), la de los
    años anteriores, que puede no existir todavía."""
    records = {r["id"]: r for r in parse_page(client.get_ok(LIST_URL).text)}
    years = range(FIRST_YEAR, today.year) if backfill else recent_years(today)[:-1]
    for year in years:
        try:
            page = client.get_ok(YEAR_URL.format(year=year)).text
        except FetchError:
            continue
        for rec in parse_page(page):
            records.setdefault(rec["id"], rec)
    return sorted(records.values(), key=lambda r: r["publicado"] or "", reverse=True)


def _iso(m: re.Match[str]) -> str | None:
    """Fecha y hora de un ``_TIMED``: con el mes en palabras (grupos 1 a 3) o en número (4 a
    6); la hora en los grupos 7 y 8."""
    if m.group(1):
        day, month, year = m.group(1), MONTHS.get(fold(m.group(2))) or 0, m.group(3)
    else:
        day, month, year = m.group(4), int(m.group(5)), m.group(6)
    try:
        moment = date(int(year), month, int(day))
    except ValueError:
        return None
    if int(m.group(7)) > 23:
        return moment.isoformat()
    return f"{moment.isoformat()}T{int(m.group(7)):02d}:{m.group(8)}:00"


def parse_convocatoria(text: str) -> dict[str, Any]:
    """Fechas con hora tras "Junta de aclaraciones", en el orden de la convocatoria: junta,
    apertura y fallo. Sirve para la tabla (encabezados y luego fechas) y para la lista
    ("Junta de aclaraciones 11/08/2026 12:00 horas. Presentación y apertura …")."""
    text = re.sub(r"\s+", " ", text)
    junta = _JUNTA.search(text)
    if not junta:
        return {}
    out: dict[str, Any] = {}
    for (key, word), m in zip(_ACTS, _TIMED.finditer(text, junta.start()), strict=False):
        if word not in fold(text[junta.start() : m.start()]):
            break  # p. ej. una fecha posterior que no es de apertura ni de fallo
        out[key] = _iso(m)
    return {k: v for k, v in out.items() if v}


def pdf_text(data: bytes) -> str:
    from pypdf import PdfReader

    logging.getLogger("pypdf").setLevel(logging.ERROR)
    reader = PdfReader(io.BytesIO(data))
    return " ".join((p.extract_text() or "") for p in reader.pages[:4])


def fetch_detail(client: PoliteClient, rec: dict[str, Any]) -> dict[str, Any]:
    """La página de la licitación liga la convocatoria en PDF; de ahí salen las fechas."""
    if not _PAGE.match(rec.get("url") or ""):  # sin página propia: no hay convocatoria
        return {}
    link = _PDF.search(client.get_ok(rec["url"]).text)
    if not link:
        return {}
    data = client.get_ok(html.unescape(link.group(1))).content
    if not data.startswith(b"%PDF"):
        raise ValueError(f"{rec['numero']}: la convocatoria no es un PDF")
    try:
        return parse_convocatoria(pdf_text(data))
    except Exception as exc:  # pypdf lanza sus propios errores con un PDF dañado
        raise ValueError(f"{rec['numero']}: PDF ilegible ({exc})") from exc
