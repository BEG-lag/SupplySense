"""Tlajomulco de Zúñiga: convocatorias y resoluciones de adquisiciones del municipio.

``transparencia.tlajomulco.gob.mx/transparencia/articulo-8/convocatorias-y-resoluciones`` es una
página de Drupal (unos 2 MB) con todas las convocatorias desde 2010. Las de 2026 vienen en
tarjetas, en dos secciones: "mediante Comité" (``LPL-``, ``LPN-``, ``LPM-``) y "sin concurrencia
de Comité" (``SC-``, ``SC/``); las de los organismos descentralizados empiezan con ``OPD/``. Cada
tarjeta trae número, objeto y sus documentos con fecha y PDF: convocatoria, junta aclaratoria,
acta de apertura (solo las ``SC``), fallo de adjudicación o desierto, acuerdo de cancelación,
avisos de diferimiento y fe de erratas. Los años anteriores son renglones sueltos con otro
formato y no se leen.

El estatus sale de los documentos: con acuerdo de cancelación, cancelada; con fallo de
adjudicación, adjudicada (sin ganador ni monto, que solo están en el PDF); con fallo desierto,
desierta; con otro fallo, concluida; con acta de apertura, en evaluación; si no, abierta. Las
convocatorias son escaneos y no traen la fecha de apertura en texto: no hay detalle.
"""

from __future__ import annotations

import html
import re
from datetime import date
from typing import Any

from ..dates import MONTHS, recent_years
from ..http import PoliteClient
from ..text import clean, fold

LIST_URL = (
    "https://transparencia.tlajomulco.gob.mx/transparencia/articulo-8/convocatorias-y-resoluciones"
)
BUYER = "Municipio de Tlajomulco de Zúñiga"
FIRST_YEAR = 2025
# Organismos públicos descentralizados ("OPD/IAJ/SC/004/2026", "OPD/INDAJO/CC-INDAJO-001/2026").
BUYERS = {
    "iaj": "Instituto de Alternativas para los Jóvenes del Municipio de Tlajomulco de Zúñiga",
    "indajo": "Instituto de Alternativas para los Jóvenes del Municipio de Tlajomulco de Zúñiga",
}
_CARD = 'class="togglefaqe"'
_HEAD = re.compile(r">\s*<b>(.*?)</b>(.*?)<span class=\"icon\">", re.S)
_DOC = re.compile(r"<li>\s*<b>(.*?)</b>(.*?)</li>", re.S)
_HREF = re.compile(r'href="([^"]+)"')
# "10 de Diciembre 2026", "07 Diciembre de 2026", "18 de diciembre de 2025".
_DATE = re.compile(r"(\d{1,2})\s+(?:de\s+)?([a-záéíóú]+)\s+(?:del?\s+)?(\d{4})", re.I)
_YEAR = re.compile(r"(20\d{2})\D*$")
# Comillas que envuelven el objeto ("“Servicio de Camiòn Volteo”", "Posada Municipal 2026.”").
_QUOTES = re.compile(r"^[\s\"“”]+|[\s\"“”]+(?=\.?$)")


def _text(fragment: str) -> str:
    return clean(html.unescape(re.sub(r"<[^>]+>", " ", fragment))) or ""


def _day(value: str) -> str | None:
    """``10 de Diciembre 2026`` → ``2026-12-10``; ``07 Diciembre de 2026`` también."""
    m = _DATE.search(value or "")
    month = MONTHS.get(fold(m.group(2))) if m else None
    if not m or not month:
        return None
    try:
        return date(int(m.group(3)), month, int(m.group(1))).isoformat()
    except ValueError:
        return None


def buyer(numero: str) -> str:
    parts = fold(numero).split("/")
    if parts[0] == "opd" and len(parts) > 1:
        return BUYERS.get(parts[1], BUYER)
    return BUYER


def kind(label: str) -> str | None:
    """Clase de documento a partir de su etiqueta ("Fallo de Adjuducación", "Acta de Aprtura")."""
    f = fold(label)
    if "cancelaci" in f:
        return "cancelacion"
    if "fallo" in f:
        if "desiert" in f:
            return "desierto"
        return "adjudicacion" if re.search(r"adj|adqui", f) else "fallo"
    if re.search(r"ap\w*rtura", f):
        return "apertura"
    if f.startswith("junta"):
        return "junta"
    if f.startswith("convocatoria"):
        return "convocatoria"
    return None  # fe de erratas, notas aclaratorias, diferimientos, modificaciones


def status(docs: dict[str, tuple[str, str | None, str | None]]) -> tuple[str, str]:
    for key, estatus in (
        ("cancelacion", "cancelada"),
        ("adjudicacion", "adjudicada"),
        ("desierto", "desierta"),
        ("fallo", "concluida"),
        ("apertura", "en_evaluacion"),
    ):
        if key in docs:
            return estatus, docs[key][0]
    return "abierta", "Sin acta de apertura"


def parse_card(card: str) -> dict[str, Any] | None:
    head = _HEAD.search(card)
    if not head:
        return None
    numero = _text(head.group(1))
    if not numero:
        return None
    titulo = _QUOTES.sub("", _text(head.group(2)))
    body = card[head.end() :]
    body = body[: body.find("</ul>")] if "</ul>" in body else body  # solo su lista
    docs: dict[str, tuple[str, str | None, str | None]] = {}
    for label, rest in _DOC.findall(body):
        key = kind(_text(label))
        link = _HREF.search(rest)
        if key and key not in docs:
            docs[key] = (
                _text(label),
                _day(_text(rest)),
                html.unescape(link.group(1)) if link else None,
            )
    estatus, fuente = status(docs)
    fallo = next((docs[k][1] for k in ("adjudicacion", "desierto", "fallo") if k in docs), None)
    convocatoria = docs.get("convocatoria", ("", None, None))
    return {
        "id": f"tlaj:{numero}",
        "fuente": "tlajomulco",
        "fuente_id": numero,
        "numero": numero,
        "titulo": titulo or numero,
        "comprador": buyer(numero),
        "entidad": "Jalisco",
        "orden_gobierno": "Municipal",
        "tipo_procedimiento": "Licitación pública",
        "estatus": estatus,
        "estatus_fuente": fuente,
        "publicado": convocatoria[1],
        "aclaraciones": docs.get("junta", ("", None, None))[1],
        "apertura": docs.get("apertura", ("", None, None))[1],
        "fallo": fallo,
        "url": convocatoria[2] or LIST_URL,
    }


def parse_page(page: str) -> list[dict[str, Any]]:
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    records: dict[str, dict[str, Any]] = {}
    for card in page.split(_CARD)[1:]:
        rec = parse_card(card)
        if rec:
            records.setdefault(rec["id"], rec)
    return list(records.values())


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    """Una sola petición; en la lectura diaria basta lo de ``recent_years``."""
    years = range(FIRST_YEAR, today.year + 1) if backfill else recent_years(today)
    records = []
    for rec in parse_page(client.get_ok(LIST_URL).text):
        year = _YEAR.search(rec["numero"])
        if year and int(year.group(1)) in years:
            records.append(rec)
    return sorted(records, key=lambda r: r["publicado"] or "", reverse=True)
