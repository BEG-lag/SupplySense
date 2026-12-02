"""Baja California Sur: licitaciones públicas estatales de la Secretaría de Finanzas y
Administración (finanzas.bcs.gob.mx, WordPress).

El tipo de contenido ``licitacion`` sale por la API de WordPress
(``/wp-json/wp/v2/licitacion``, 100 por página, total en el encabezado ``X-WP-Total``) con fecha,
título y liga; solo hay publicaciones desde octubre de 2026. Casi siempre el título trae el número
(``LPA-000000014-279-2026``); si no, la página de la licitación lo dice ("No. de Licitación:") y
liga el PDF de la convocatoria (``/wp-content/uploads/licitaciones/AAAA/<número>.pdf``). El PDF
tiene texto y es el detalle: objeto, área usuaria, publicación, periodo de bases, junta,
apertura técnica y económica y fecha límite del fallo.

El servidor no envía el certificado intermedio (RapidSSL): el cliente lo trae y verifica completo.
La convocatoria trae el nombre del subsecretario, un correo y una cuenta bancaria: no se guardan.
"""

from __future__ import annotations

import html
import io
import logging
import re
from datetime import date, timedelta
from typing import Any

from pypdf import PdfReader

from ..dates import from_loose
from ..http import FetchError, PoliteClient
from ..text import clean

BASE = "https://finanzas.bcs.gob.mx"
API_URL = BASE + "/wp-json/wp/v2/licitacion"
PORTAL = BASE + "/licitaciones-finanzas/"
PDF_URL = BASE + "/wp-content/uploads/licitaciones/{year}/{numero}.pdf"
CONVOCANTE = "Secretaría de Finanzas y Administración"
LAW = "Ley de Adquisiciones, Arrendamientos y Servicios del Estado de Baja California Sur"
DETAIL_DAYS = 60
DETAIL_FIELDS = (
    "numero",
    "titulo",
    "unidad",
    "registro",
    "aclaraciones",
    "apertura",
    "apertura_economica",
    "fallo",
    "ley",
)
PER_PAGE = 100
MAX_PAGES = 5
_NUMBER = re.compile(r"\b(L[A-Z]{1,3}-\d{6,}-\d{1,4}-(20\d{2}))\b")
_PAGE_NUMBER = re.compile(r"No\. de Licitaci[óo]n:\s*</strong>\s*([^<\s]+)")
_PAGE_PDF = re.compile(r'href="([^"]*/wp-content/uploads/licitaciones/[^"]+\.pdf)"')
_OBJECT = re.compile(r"tiene por objeto la contrataci[óo]n (?:para|de) la\s*[“\"](.+?)\s*[”\"]")
_DATE = r"(\d{1,2})\s+(?:de\s+)?([a-záéíóú]+)\s+del?\s+(20\d{2})"
_PUBLISHED = re.compile(r"\$[\d,.]+\s+" + _DATE, re.I)
_BASES = re.compile(r"Del\s+" + _DATE + r"\s+al\s+" + _DATE, re.I)
_TIMED = re.compile(_DATE + r"\s+A las\s+(\d{1,2}:\d{2})", re.I)
_FALLO = re.compile(r"no exceder[áa] del?\s+" + _DATE, re.I)
_AREA = re.compile(r"[ÁA]reas? Usuarias?\.?\s*[-–]+\s*(.+?)\.?\s+Fuente de Financiamiento", re.I)
_TIMED_KEYS = ("aclaraciones", "apertura", "apertura_economica", "fallo")


def _text(fragment: str) -> str:
    return clean(html.unescape(re.sub(r"<[^>]+>", " ", fragment))) or ""


def _day(day: str, month: str, year: str, hour: str | None = None) -> str | None:
    return from_loose(f"{day} de {month} de {year} {hour or ''}")


def pdf_url(numero: str) -> str:
    return PDF_URL.format(year=numero[-4:], numero=numero)


def parse_posts(posts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    records = []
    for post in posts:
        rendered = (post.get("title") or {}).get("rendered") or ""
        titulo = _text(re.split(r"<br\s*/?>", rendered, maxsplit=1)[0])
        m = _NUMBER.search(_text(rendered))
        records.append(
            {
                "id": f"bcs:{post['id']}",
                "fuente": "bcs",
                "fuente_id": post["id"],
                "numero": m.group(1) if m else None,
                "titulo": titulo or (m.group(1) if m else None),
                "comprador": CONVOCANTE,
                "entidad": "Baja California Sur",
                "orden_gobierno": "GEM",
                "tipo_procedimiento": "Licitación pública estatal",
                "estatus": "abierta",  # el sitio decide con las fechas
                "publicado": (post.get("date") or "")[:10] or None,
                "url": post.get("link") or PORTAL,
            }
        )
    return records


def parse_page(page: str) -> dict[str, str]:
    """Número y liga al PDF de la página de una licitación."""
    out = {}
    if m := _PAGE_NUMBER.search(page):
        out["numero"] = clean(html.unescape(m.group(1))) or ""
    if m := _PAGE_PDF.search(page):
        out["pdf"] = m.group(1) if m.group(1).startswith("http") else BASE + m.group(1)
    return out


def pdf_text(data: bytes) -> str:
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    reader = PdfReader(io.BytesIO(data))
    return re.sub(r"\s+", " ", " ".join((p.extract_text() or "") for p in reader.pages[:3]))


def parse_text(text: str) -> dict[str, Any]:
    """Objeto, área usuaria y calendario de la convocatoria."""
    text = re.sub(r"\s+", " ", text)
    out: dict[str, Any] = {}
    if m := _NUMBER.search(text):
        out["numero"] = m.group(1)
    if m := _OBJECT.search(text):
        out["titulo"] = clean(m.group(1))
    if m := _AREA.search(text):
        out["unidad"] = clean(m.group(1))
    if m := _PUBLISHED.search(text):
        out["publicado"] = _day(*m.groups())
    start = 0
    if m := _BASES.search(text):
        out["registro"] = _day(*m.groups()[3:])
        start = m.end()
    # Junta, apertura técnica y apertura económica, en ese orden y con hora.
    for key, m in zip(_TIMED_KEYS, _TIMED.finditer(text, start), strict=False):
        out[key] = _day(*m.groups())
    if m := _FALLO.search(text, start):
        out["fallo"] = _day(*m.groups())
    if "Ley Adquisiciones, Arrendamientos y Servicios del Estad" in text or LAW in text:
        out["ley"] = LAW
    return {k: v for k, v in out.items() if v}


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    """Diario: una petición (las 100 más recientes); carga inicial: todas las páginas."""
    records: list[dict[str, Any]] = []
    params = {"per_page": PER_PAGE, "_fields": "id,date,modified,title,link"}
    for page in range(1, (MAX_PAGES if backfill else 1) + 1):
        response = client.get_ok(API_URL, params={**params, "page": page})
        records += parse_posts(response.json())
        total = int(response.headers.get("X-WP-Total") or 0)
        if page * PER_PAGE >= total:
            break
    if not backfill:
        since = (today - timedelta(days=120)).isoformat()
        records = [r for r in records if (r["publicado"] or "") >= since]
    return records


def fetch_detail(client: PoliteClient, rec: dict[str, Any]) -> dict[str, Any]:
    """La convocatoria en PDF. Si el título no trae el número, o el PDF no está donde suele,
    antes se lee la página de la licitación, que liga el PDF."""
    numero = rec.get("numero")
    data = None
    if numero:
        try:
            data = client.get_ok(pdf_url(numero)).content
        except FetchError:
            data = None
    if data is None:
        found = parse_page(client.get_ok(rec["url"]).text)
        numero = numero or found.get("numero")
        url = found.get("pdf") or (pdf_url(numero) if numero else None)
        if not url:
            return {"numero": numero} if numero else {}
        data = client.get_ok(url).content
    out = parse_text(pdf_text(data))
    if numero:
        out.setdefault("numero", numero)
    out.pop("publicado", None)  # la del portal manda
    return out
