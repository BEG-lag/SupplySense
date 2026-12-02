"""Puebla: licitaciones del gobierno estatal (licitaciones.puebla.gob.mx, Joomla).

* Adquisiciones: la página de convocatorias trae la sección "Convocatorias y Bases Vigentes", un
  bloque por licitación con número, dependencia, fecha de publicación, objeto y liga a las bases
  en PDF. La página 2 de las bases ("CALENDARIO") trae compra de bases, junta, apertura técnica,
  apertura económica y fallo.
* Obra pública: acordeón año > mes > "Pública Estatal" o "Pública Federal", con número y liga a la
  convocatoria en PDF, que trae el objeto y la tabla de fechas (visita, junta, apertura técnica,
  apertura económica, fallo). Lo federal se deja: está en ComprasMX.

Los PDF tienen texto. Los nombres de archivo traen espacios y acentos: se codifican.
"""

from __future__ import annotations

import html
import io
import logging
import re
from typing import Any
from urllib.parse import quote

from pypdf import PdfReader

from ..dates import MONTHS, from_dmy, from_loose
from ..http import PoliteClient
from ..text import clean

BASE = "https://licitaciones.puebla.gob.mx"
ADQ_URL = (
    BASE
    + "/index.php/aquisiciones-bienes-y-servicios/convocatorias-aquisiciones-bienes-y-servicios"
)
OBRA_URL = BASE + "/index.php/obra-publica-1/convocatorias-obra-publica"
LAW_ADQ = "Ley de Adquisiciones, Arrendamientos y Servicios del Sector Público Estatal y Municipal"
LAW_OBRA = "Ley de Obra Pública y Servicios Relacionados con la Misma para el Estado de Puebla"
_P = re.compile(r"<p[^>]*>(.*?)</p>", re.S)
_HREF = re.compile(r'href="([^"]+\.pdf)"', re.I)
_TOKEN = re.compile(
    r'uk-accordion-title[^>]*>\s*([^<]+?)\s*</a>|fw-semibold">\s*([^<]+?)\s*</p>|href="([^"]+\.pdf)"',
    re.I,
)


def _text(fragment: str) -> str:
    return clean(html.unescape(re.sub(r"<[^>]+>", " ", fragment))) or ""


def _url(href: str) -> str:
    path = href if href.startswith("/") else "/" + href.split(BASE, 1)[-1].lstrip("/")
    return BASE + quote(html.unescape(path), safe="/%")


def _key(numero: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "-", numero.upper()).strip("-")


def parse_adquisiciones(page: str) -> list[dict[str, Any]]:
    start = page.find("Convocatorias y Bases Vigentes")
    end = page.find("Histórico de", start)
    section = page[start : end if end > 0 else None] if start >= 0 else ""
    records = []
    for block in re.findall(r"<div>\s*(<p.*?)<hr", section, re.S):
        cells = [_text(p) for p in _P.findall(block)]
        if len(cells) < 4 or not re.search(r"\d", cells[0]):
            continue
        numero, dependencia, fecha, objeto = cells[:4]
        pdf = _HREF.search(block)
        records.append(
            {
                "id": f"pue:{_key(numero)}",
                "fuente": "puebla",
                "fuente_id": numero,
                "numero": numero,
                "titulo": objeto or numero,
                "comprador": dependencia,
                "entidad": "Puebla",
                "orden_gobierno": "GEM",
                "tipo_procedimiento": "Licitación pública",
                "tipo_contratacion": "Adquisiciones",
                "estatus": "abierta",
                "publicado": from_dmy(fecha),
                "ley": LAW_ADQ,
                "url": _url(pdf.group(1)) if pdf else ADQ_URL,
            }
        )
    return records


def parse_obra(page: str, years: set[int]) -> list[dict[str, Any]]:
    """Licitaciones de obra estatales de los años pedidos, en el orden del acordeón."""
    records = []
    year = month = kind = None
    current: dict[str, Any] | None = None
    for title, numero, pdf in _TOKEN.findall(page):
        if title:
            t = title.strip()
            if re.fullmatch(r"20\d{2}", t):
                year = int(t)
            elif t.lower() in MONTHS:
                month = MONTHS[t.lower()]
            elif t.lower().startswith("pública"):
                kind = t
            continue
        if numero and year in years and kind and "estatal" in kind.lower():
            current = {
                "id": f"pue:{_key(numero)}",
                "fuente": "puebla",
                "fuente_id": numero,
                "numero": numero,
                "titulo": f"Obra pública {numero}",
                "comprador": "Secretaría de Planeación, Finanzas y Administración",
                "unidad": "Dirección de Licitaciones y Contratación de Obra Pública",
                "entidad": "Puebla",
                "orden_gobierno": "GEM",
                "tipo_procedimiento": "Licitación pública estatal",
                "tipo_contratacion": "Obra pública",
                "estatus": "abierta",
                "publicado": f"{year}-{month:02d}-01" if month else None,
                "ley": LAW_OBRA,
                "url": OBRA_URL,
            }
            records.append(current)
        elif numero:
            current = None
        elif pdf and current is not None and current["url"] == OBRA_URL:
            current["url"] = _url(pdf)
    return records


# ── PDF ──────────────────────────────────────────────────────────────────────

_CAL = {
    "registro": r"COMPRA DE BASES.{0,120}?HASTA EL (.{10,45}?HORAS)",
    "aclaraciones": r"JUNTA DE ACLARACIONES EL (.{10,45}?HORAS)",
    "apertura": r"APERTURA DE PROPUESTAS T[ÉE]CNICAS EL (.{10,45}?HORAS)",
    "apertura_economica": r"APERTURA DE PROPUESTAS ECON[ÓO]MICAS EL (.{10,45}?HORAS)",
    "fallo": r"FALLO.{0,80}?HORAS DEL (\d{1,2} DE [A-ZÁÉÍÓÚ]+ DE \d{4})",
}
_DMY_TIME = re.compile(r"(\d{1,2}/\d{1,2}/\d{4})\s+(\d{1,2}:\d{2})")
_OBRA_KEYS = ("visita", "aclaraciones", "apertura", "apertura_economica", "fallo")


def pdf_text(data: bytes, pages: int = 3) -> str:
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    reader = PdfReader(io.BytesIO(data))
    return re.sub(r"\s+", " ", " ".join((p.extract_text() or "") for p in reader.pages[:pages]))


def parse_bases(text: str) -> dict[str, str]:
    """Calendario de las bases de adquisiciones."""
    out = {}
    upper = text.upper()
    for key, pattern in _CAL.items():
        m = re.search(pattern, upper)
        if m and (when := from_loose(m.group(1))):
            out[key] = when
    return out


def parse_obra_pdf(text: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    m = re.search(
        r"Descripci[óo]n General de la Obra P[úu]blica:\s*(.{10,1500}?)\s*Fechas y horarios", text
    )
    if m:
        out["titulo"] = clean(m.group(1).rstrip(" ."))
    m = re.search(r"Fecha y Hora del Acto de Fallo(.{0,600})", text)
    if m:
        for key, (day, hour) in zip(_OBRA_KEYS, _DMY_TIME.findall(m.group(1)), strict=False):
            if when := from_dmy(f"{day} {hour}"):
                out[key] = when
    out.pop("visita", None)
    return out


def fetch(client: PoliteClient, years: set[int]) -> list[dict[str, Any]]:
    records = parse_adquisiciones(client.get_ok(ADQ_URL).text)
    records += parse_obra(client.get_ok(OBRA_URL).text, years)
    return records
