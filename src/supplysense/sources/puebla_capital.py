"""Puebla capital: convocatorias del Comité Municipal de Adjudicaciones del Ayuntamiento de Puebla
(pueblacapital.gob.mx). No confundir con la fuente ``puebla``, que es el gobierno estatal.

``/convocatorias/adjudicaciones`` es un blog de Joomla con 9 tarjetas por página (``?start=9``,
``?start=18``…; unas 150 desde 2024). Cada tarjeta trae "CONVOCATORIA No. 069/2026" con el objeto
y las ligas a la convocatoria y a las bases en PDF (a veces por el acortador oficial
go.pueblacapital.gob.mx). La fecha de publicación solo está en el RSS del mismo blog
(``?format=feed&type=rss``, mismas páginas y mismo orden): se cruzan por número. Las páginas de
cada artículo redirigen al listado.

Convocatoria y bases son escaneos: no hay fechas de junta ni de apertura, estatus, ganador ni
monto. Todas son licitaciones públicas (las bases se numeran ``CMA-LP-…``). El estatus lo estima
el build con la fecha de publicación.
"""

from __future__ import annotations

import html
import re
from datetime import date
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urljoin

from ..dates import MX
from ..http import PoliteClient
from ..text import clean, fold

BASE = "https://pueblacapital.gob.mx"
LIST_URL = BASE + "/convocatorias/adjudicaciones"
BUYER = "Municipio de Puebla"
PAGE = 9  # tarjetas por página, en el blog y en el RSS
DAILY_PAGES = 2
MAX_PAGES = 18
FIRST_YEAR = 2025
_CARD = re.compile(r'id="modal-ver-mas-(\d+)"(.*?)(?=id="modal-ver-mas-|$)', re.S)
_TITLE = re.compile(r'<p class="[^"]*c_introtext-truncate[^"]*">(.*?)</p>', re.S)
_LINK = re.compile(r'href="([^"]+)"[^>]*>\s*([^<]+?)\s*</a>')
_ITEM = re.compile(r"<item>(.*?)</item>", re.S)
_NUMBER = re.compile(r"convocatoria\s+n[o°º]?\.?\s*(\d{1,3})\s*[/-]\s*(20\d{2})", re.I)
_EDGES = re.compile(r'^[\s"“”\'.,:;-]+|[\s"“”\']+$')
_UNIT = re.compile(
    r"\b(?:para|destinad[oa]s?\s+a|solicitad[oa]s?\s+por)\s+(?:la|el)\s+((?:secretar[ií]a|"
    r"direcci[oó]n|coordinaci[oó]n|tesorer[ií]a|contralor[ií]a|sindicatura|instituto|sistema|"
    r"organismo|gerencia|unidad|consejer[ií]a)\b.+?)\s+del\s+(?:honorable|h\.)\s+ayuntamiento",
    re.I,
)


def _text(fragment: str) -> str:
    return clean(html.unescape(re.sub(r"<[^>]+>", " ", fragment))) or ""


def _split(heading: str) -> tuple[str, int, str] | None:
    """``CONVOCATORIA No. 069/2026 "SERVICIO …"`` → ``("069/2026", 2026, "SERVICIO …")``. A
    veces con guion: ``CONVOCATORIA No. 062-2026, NÚMERO CMA-LP-…``."""
    m = _NUMBER.search(heading)
    if not m:
        return None
    titulo = _EDGES.sub("", heading[m.end() :])
    return f"{m.group(1)}/{m.group(2)}", int(m.group(2)), titulo


def _contract(titulo: str) -> str | None:
    head = fold(titulo)
    if head.startswith(("arrendamiento", "servicio de arrendamiento")):
        return "Arrendamiento"
    if head.startswith(("adquisicion", "suministro", "compra")):
        return "Adquisiciones"
    if head.startswith(("servicio", "contratacion", "prestacion", "mantenimiento")):
        return "Servicios"
    if head.startswith(("obra", "construccion", "rehabilitacion")):
        return "Obra pública"
    return None


def parse_page(page: str) -> list[dict[str, Any]]:
    records = []
    for article, card in _CARD.findall(page):
        heading = _TITLE.search(card)
        parts = _split(_text(heading.group(1))) if heading else None
        if not parts:
            continue
        numero, _, titulo = parts
        links: dict[str, str] = {}
        for href, label in _LINK.findall(card.split("<script", 1)[0]):
            links.setdefault(_text(label).lower(), urljoin(BASE, html.unescape(href)))
        unit = _UNIT.search(titulo)
        records.append(
            {
                "id": f"pbc:{numero}",
                "fuente": "puebla_capital",
                "fuente_id": int(article),
                "numero": numero,
                "titulo": titulo or f"Convocatoria {numero}",
                "comprador": BUYER,
                "unidad": clean(unit.group(1)) if unit else None,
                "entidad": "Puebla",
                "orden_gobierno": "Municipal",
                "tipo_procedimiento": "Licitación pública",
                "tipo_contratacion": _contract(titulo),
                "estatus_fuente": "Convocatoria publicada",
                "estatus": "abierta",
                "url": links.get("convocatoria") or links.get("bases") or LIST_URL,
            }
        )
    return records


def parse_rss(feed: str) -> dict[str, str]:
    """Número → fecha de publicación (hora del centro)."""
    dates = {}
    for item in _ITEM.findall(feed):
        title = re.search(r"<title>(.*?)</title>", item, re.S)
        when = re.search(r"<pubDate>(.*?)</pubDate>", item, re.S)
        parts = _split(html.unescape(title.group(1))) if title else None
        if not parts or not when:
            continue
        try:
            moment = parsedate_to_datetime(when.group(1).strip())
        except (TypeError, ValueError):
            continue
        dates.setdefault(parts[0], moment.astimezone(MX).date().isoformat())
    return dates


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    """Las primeras páginas cada día; en la carga inicial, hasta llegar a lo anterior a 2025."""
    records: dict[str, dict[str, Any]] = {}
    published: dict[str, str] = {}
    for n in range(MAX_PAGES if backfill else DAILY_PAGES):
        params = {"start": str(n * PAGE)} if n else {}
        page = parse_page(client.get_ok(LIST_URL, params=params).text)
        feed = client.get_ok(LIST_URL, params={"format": "feed", "type": "rss", **params}).text
        published.update(parse_rss(feed))
        for rec in page:
            records.setdefault(rec["id"], rec)
        recent = [r for r in page if int(r["numero"][-4:]) >= FIRST_YEAR]
        if len(page) < PAGE or not recent:
            break
    for rec in records.values():
        rec["publicado"] = published.get(rec["numero"])
    return [r for r in records.values() if int(r["numero"][-4:]) >= FIRST_YEAR]
