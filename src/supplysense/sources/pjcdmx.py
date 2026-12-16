"""Poder Judicial de la Ciudad de México: licitaciones del portal poderjudicialcdmx.gob.mx.

La página ``/licitaciones/`` (WordPress con Elementor) muestra solo la ronda vigente: cada
procedimiento es una tarjeta con el número (``PJCDMX/LPN-001/2027``) en un encabezado, el
objeto, una fecha, el costo de las bases y la liga a la convocatoria en PDF. Las rondas
anteriores desaparecen de la página. No hay actas, estatus, ganador ni monto.

La fecha de la tarjeta se guarda como publicación. En la ronda 2027 era el último día de venta
de bases (la página se actualizó dos días antes), así que la publicación real pudo ser un poco
anterior. La convocatoria es una sola para toda la ronda ("convocatoria múltiple") y es un
escaneo sin texto: la junta, la apertura y el fallo no se pueden leer. El estatus lo estima el
build con los días de vigencia de la fuente.
"""

from __future__ import annotations

import html
import re
from datetime import date
from typing import Any
from urllib.parse import urljoin

from ..dates import from_dmy
from ..http import PoliteClient
from ..text import clean

BASE = "https://poderjudicialcdmx.gob.mx"
LIST_URL = BASE + "/licitaciones/"
BUYER = "Poder Judicial de la Ciudad de México"
_TITLE = re.compile(r'<h2 class="title\s*">\s*(.*?)\s*<span class="stroke_text">', re.S)
_ITEM = re.compile(r'<span class="elementor-icon-list-text">(.*?)</span>', re.S)
_PDF = re.compile(r'<a class="elementor-icon" href="([^"]+)"')
# "PJCDMX/LPN-001/2027"; se aceptan otras claves con el mismo corte (IR, AD…).
_NUMBER = re.compile(r"^[A-Z0-9]+(?:[/-][A-Z0-9]+)*[/-](?:19|20)\d{2}$")
_DATE = re.compile(r"^\d{1,2}/\d{1,2}/\d{4}$")
_TYPES = (
    (re.compile(r"\bLP[NI]?\b"), "Licitación pública"),
    (re.compile(r"\b(?:IR|ITP|I3P|IA3)\b"), "Invitación a cuando menos tres personas"),
    (re.compile(r"\bAD\b"), "Adjudicación directa"),
)


def _text(fragment: str) -> str:
    return clean(html.unescape(re.sub(r"<[^>]+>", " ", fragment))) or ""


def _kind(numero: str) -> str | None:
    return next((name for pattern, name in _TYPES if pattern.search(numero)), None)


def parse_page(page: str) -> list[dict[str, Any]]:
    """Una tarjeta por procedimiento: lo que sigue a cada encabezado hasta el siguiente."""
    heads = list(_TITLE.finditer(page))
    records: dict[str, dict[str, Any]] = {}
    for i, head in enumerate(heads):
        numero = _text(head.group(1))
        if not _NUMBER.match(numero):
            continue  # el encabezado "Licitaciones" de la página
        end = heads[i + 1].start() if i + 1 < len(heads) else len(page)
        card = page[head.end() : end]
        items = [_text(t) for t in _ITEM.findall(card)]
        fecha = next((t for t in items if _DATE.match(t)), None)
        titulo = next((t for t in items if t and t != fecha), None)
        pdf = _PDF.search(card)
        adjudicacion = _kind(numero) == "Adjudicación directa"
        records[numero] = {
            "id": f"pjcdmx:{numero}",
            "fuente": "pjcdmx",
            "fuente_id": numero,
            "numero": numero,
            "titulo": titulo or numero,
            "comprador": BUYER,
            "entidad": "Ciudad de México",
            "orden_gobierno": "Autónomo",
            "tipo_procedimiento": _kind(numero),
            "estatus_fuente": "Publicada en el portal, sin actas",
            "estatus": "adjudicada" if adjudicacion else "abierta",
            "publicado": from_dmy(fecha),
            "url": urljoin(BASE, html.unescape(pdf.group(1))) if pdf else LIST_URL,
        }
    return list(records.values())


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    """La página solo tiene la ronda vigente: no hay histórico que cargar con ``backfill``."""
    return parse_page(client.get_ok(LIST_URL).text)
