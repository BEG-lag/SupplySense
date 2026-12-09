"""Puebla: licitaciones del gobierno estatal (licitaciones.puebla.gob.mx, Joomla, rediseñado en
diciembre de 2026).

* Adquisiciones: ``/datos-abiertos`` trae en una sola página la tabla "Procedimientos estatales" del
  año, con dependencia, objeto y el calendario completo (bases, junta, aperturas y fallo).
* Obra pública: ``/obra-publica?obr_tipo=estatal`` da fichas (10 por página) con número,
  dependencia, calendario y la convocatoria en PDF. El objeto solo está en el PDF, que tiene texto.

Los dos filtran lo estatal; lo federal está en ComprasMX. La liga de cada registro es el buscador
del portal con su número: los archivos cambian de ruta (las del portal anterior dan 404).
"""

from __future__ import annotations

import html
import io
import logging
import re
from datetime import date, timedelta
from typing import Any
from urllib.parse import quote, urlencode

from pypdf import PdfReader

from ..dates import from_dmy, from_loose
from ..http import PoliteClient
from ..text import clean

BASE = "https://licitaciones.puebla.gob.mx"
DATA_URL = BASE + "/datos-abiertos"
ADQ_URL = BASE + "/adquisiciones-bienes-y-servicios"
OBRA_URL = BASE + "/obra-publica"
LAW_ADQ = "Ley de Adquisiciones, Arrendamientos y Servicios del Sector Público Estatal y Municipal"
LAW_OBRA = "Ley de Obra Pública y Servicios Relacionados con la Misma para el Estado de Puebla"
DATE_KEYS = ("registro", "aclaraciones", "apertura", "apertura_economica", "fallo")
MAX_PAGES = 30
_ROW = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S)
_CELL = re.compile(r"<t[hd][^>]*>(.*?)</t[hd]>", re.S)
_CARD = re.compile(r'<article[^>]*class="[^"]*obr-card.*?</article>', re.S)
_PDF = re.compile(r'href="([^"]+\.pdf)"', re.I)


def _text(fragment: str) -> str:
    return clean(html.unescape(re.sub(r"<[^>]+>", " ", fragment))) or ""


def _key(numero: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "-", numero.upper()).strip("-")


def _when(value: str) -> str | None:
    """Fecha del portal, sin los segundos al azar que le agrega ("2026-12-10 16:00:26")."""
    m = re.match(r"(\d{4}-\d\d-\d\d)(?:[ T](\d\d:\d\d))?", value)
    if m:
        return f"{m.group(1)}T{m.group(2)}:00" if m.group(2) else m.group(1)
    return from_dmy(value) or from_loose(value)


def _date_key(label: str) -> str | None:
    """Campo de calendario que corresponde a un encabezado o renglón del portal."""
    label = label.lower()
    if "bases" in label:
        return "registro" if "inicial" not in label else None
    if "inscripci" in label:
        return "registro"
    if "junta" in label:
        return "aclaraciones"
    if "apertura" in label:  # "técnicas y económicas" en un solo acto es la apertura
        only_economic = re.search(r"econ[óo]mic", label) and "presentaci" not in label
        return "apertura_economica" if only_economic else "apertura"
    if "fallo" in label:
        return "fallo"
    return None


def _record(numero: str, kind: str) -> dict[str, Any]:
    obra = kind == "obra"
    query = {"obr_q" if obra else "adq_q": numero}
    return {
        "id": f"pue:{_key(numero)}",
        "fuente": "puebla",
        "fuente_id": numero,
        "numero": numero,
        "entidad": "Puebla",
        "orden_gobierno": "GEM",
        "tipo_procedimiento": "Licitación pública estatal" if obra else "Licitación pública",
        "tipo_contratacion": "Obra pública" if obra else "Adquisiciones",
        "estatus": "abierta",
        "ley": LAW_OBRA if obra else LAW_ADQ,
        "url": f"{OBRA_URL if obra else ADQ_URL}?{urlencode(query)}",
    }


def parse_adquisiciones(page: str) -> list[dict[str, Any]]:
    """Tabla de procedimientos estatales de la página de datos abiertos."""
    m = re.search(r'<table[^>]*id="[^"]*-estatal"[^>]*>(.*?)</table>', page, re.S)
    rows = [[_text(c) for c in _CELL.findall(r)] for r in _ROW.findall(m.group(1))] if m else []
    if not rows:
        return []
    header = rows[0]
    dates = {i: key for i, label in enumerate(header) if (key := _date_key(label))}
    published = next((i for i, h in enumerate(header) if "PUBLICACI" in h.upper()), None)
    records = []
    for cells in rows[1:]:
        if len(cells) < len(header) or not re.search(r"\d", cells[0]):
            continue
        rec = _record(cells[0], "adq")
        rec["comprador"] = cells[1]
        rec["titulo"] = cells[2] or cells[0]
        if published is not None:
            rec["publicado"] = _when(cells[published])
        for i, key in dates.items():
            if when := _when(cells[i]):
                rec[key] = when
        records.append(rec)
    return records


def parse_obra(page: str) -> list[dict[str, Any]]:
    """Fichas de obra pública. El objeto queda pendiente: viene en el PDF de la convocatoria."""
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)  # el portal deja duplicados comentados
    records = []
    for card in _CARD.findall(page):
        title = re.search(r'obr-card__title[^"]*">(.*?)</h3>', card, re.S)
        numero = _text(title.group(1)) if title else ""
        if not numero:
            continue
        rec = _record(numero, "obra")
        rec["titulo"] = f"Obra pública {numero}"
        dep = re.search(r'obr-card__dep[^"]*">(.*?)</p>', card, re.S)
        rec["comprador"] = _text(dep.group(1)) if dep else None
        day = re.search(r'<time datetime="(\d{4}-\d\d-\d\d)"', card)
        rec["publicado"] = day.group(1) if day else None
        pdf = _PDF.search(card)
        if pdf:
            rec["convocatoria_archivo"] = quote(html.unescape(pdf.group(1)), safe=":/%")
        for label, value in re.findall(r'<th scope="row">(.*?)</th>\s*<td>(.*?)</td>', card, re.S):
            key = _date_key(_text(label))
            if key and (when := _when(_text(value))):
                rec[key] = when
        records.append(rec)
    return records


# ── PDF de obra ──────────────────────────────────────────────────────────────

_DMY_TIME = re.compile(r"(\d{1,2}/\d{1,2}/\d{4})\s+(\d{1,2}:\d{2})")
_OBRA_KEYS = ("visita", "aclaraciones", "apertura", "apertura_economica", "fallo")


def pdf_text(data: bytes, pages: int = 3) -> str:
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    reader = PdfReader(io.BytesIO(data))
    return re.sub(r"\s+", " ", " ".join((p.extract_text() or "") for p in reader.pages[:pages]))


def parse_obra_pdf(text: str, numero: str | None = None) -> dict[str, Any]:
    """Objeto y fechas con hora. Si la convocatoria agrupa varias licitaciones, las de
    ``numero``."""
    if numero and (i := text.find(f"No. de Licitación {numero}")) >= 0:
        text = text[i:]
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


def with_hours(rec: dict[str, Any], known: dict[str, Any]) -> None:
    """Las fechas del portal mandan (se reprograman), pero suelen venir sin hora: si el PDF o una
    lectura anterior dan el mismo día con hora, se conserva esa."""
    for key in DATE_KEYS:
        new, old = rec.get(key), known.get(key)
        if old and (not new or (len(new) == 10 and len(old) > 10 and old[:10] == new)):
            rec[key] = old


# ── lectura ──────────────────────────────────────────────────────────────────


def fetch(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    """Adquisiciones del año y obra de los últimos 75 días (todo el año en la carga inicial)."""
    records = parse_adquisiciones(client.get_ok(DATA_URL).text)
    since = "" if backfill else (today - timedelta(days=75)).isoformat()
    for page in range(1, MAX_PAGES + 1):
        params = {"obr_tipo": "estatal", "obr_desde": since, "obr_pag": page}
        found = parse_obra(client.get_ok(OBRA_URL, params=params).text)
        seen = {r["id"] for r in records}
        records += [r for r in found if r["id"] not in seen]
        if len(found) < 10 or all(r["id"] in seen for r in found):
            break
    return records
