"""INE: licitaciones y contrataciones presenciales del Instituto Nacional Electoral.

La página ``/compras-ine/licitaciones-contrataciones-presenciales/`` (WordPress con Elementor)
trae los procedimientos del año en dos bloques: "Oficinas Centrales" (licitaciones
``LP-INE-021-2026``, invitaciones ``IA3-INE-010-2026``, obra ``INE-LPN-OP-004-2026`` y
adjudicaciones directas de obra) y "Órganos Delegacionales" (juntas locales y distritales de cada
estado: ``LP-INE-JLEMX- 03-2026``, ``IA3-N-INE-JAL-005-2026``…). Cada uno trae número, objeto y
la liga a cada documento; los recientes dicen cuándo se publicó cada uno ("Acta de Fallo
publicado 04-12-2026"). El módulo de contrataciones electrónicas (CompraINE) no está en uso: el
aviso del propio INE remite a esta página.

La etapa sale de los documentos: con acta de cancelación, cancelada; con dictamen de
adjudicación directa, adjudicada; con acta de fallo, concluida; con acta de presentación y
apertura, en evaluación; si no, abierta. La fecha de cada acta es la de su publicación en el
portal. Las enajenaciones (venta de vehículos y bienes del INE) no son compras y se descartan.
De lo vigente se lee la convocatoria (Word en Oficinas Centrales, PDF en obra y en los órganos
delegacionales): su "Calendario del procedimiento" da la junta y la apertura, y el texto la fecha
en que se publicó. La entidad de los órganos delegacionales sale del objeto o del número; si no
lo dicen, queda vacía. No hay ganador ni monto fuera de las actas.
"""

from __future__ import annotations

import html
import io
import logging
import re
import zipfile
from datetime import date
from typing import Any
from urllib.parse import quote, urljoin

from ..http import PoliteClient
from ..text import clean, fold

BASE = "https://www.ine.mx"
LIST_URL = BASE + "/compras-ine/licitaciones-contrataciones-presenciales/"
BUYER = "Instituto Nacional Electoral"
FIRST_YEAR = 2025
PDF_PAGES = 12
_WIDGET = 'data-widget_type="text-editor.default"'
_CONTENT = re.compile(r'<div class="elementor-widget-container">(.*?)</div>', re.S)
_DOC = re.compile(
    r'<a href="([^"]+)"[^>]*>.*?<span class="elementor-icon-list-text">(.*?)</span>', re.S
)
_NUMBER = re.compile(r"^[A-Z0-9]+(?:\s*[-/]\s*[A-Z0-9]+)*\s*[-/]\s*((?:19|20)\d{2})$")
_PUBLISHED = re.compile(r"\s*publicado\s+(\d{1,2})-(\d{1,2})-(\d{4})\s*$", re.I)
_QUOTES = " .\"“”″'‘’"
MONTHS = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
    "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
}  # fmt: skip
STATES = (
    "Aguascalientes", "Baja California Sur", "Baja California", "Campeche", "Chiapas",
    "Chihuahua", "Ciudad de México", "Coahuila", "Colima", "Durango", "Estado de México",
    "Guanajuato", "Guerrero", "Hidalgo", "Jalisco", "Michoacán", "Morelos", "Nayarit",
    "Nuevo León", "Oaxaca", "Puebla", "Querétaro", "Quintana Roo", "San Luis Potosí", "Sinaloa",
    "Sonora", "Tabasco", "Tamaulipas", "Tlaxcala", "Veracruz", "Yucatán", "Zacatecas",
)  # fmt: skip
# Claves de estado que usan los números de los órganos delegacionales ("GT00", "JLEMX"…).
STATE_CODES = {
    "AG": "Aguascalientes", "AGS": "Aguascalientes", "BC": "Baja California",
    "BCS": "Baja California Sur", "CAMP": "Campeche", "CHIS": "Chiapas", "CHIH": "Chihuahua",
    "CDMX": "Ciudad de México", "JLEMX": "Ciudad de México", "COAH": "Coahuila", "COL": "Colima",
    "DGO": "Durango", "MEX": "Estado de México", "GT": "Guanajuato", "GTO": "Guanajuato",
    "GRO": "Guerrero", "GR": "Guerrero", "HG": "Hidalgo", "HGO": "Hidalgo", "JAL": "Jalisco",
    "JC": "Jalisco", "MICH": "Michoacán", "MOR": "Morelos", "NAY": "Nayarit", "NL": "Nuevo León",
    "OAX": "Oaxaca", "PUE": "Puebla", "QRO": "Querétaro", "QROO": "Quintana Roo",
    "SLP": "San Luis Potosí", "SIN": "Sinaloa", "SON": "Sonora", "TAB": "Tabasco",
    "TAM": "Tamaulipas", "TAMPS": "Tamaulipas", "TLAX": "Tlaxcala", "VER": "Veracruz",
    "YUC": "Yucatán", "ZAC": "Zacatecas",
}  # fmt: skip
_CALENDAR = re.compile(
    r"ACTO\s+(?:DE\s+)?(JUNTA\s+DE\s+ACLARACIONES|PRESENTACI[OÓ]N\s+Y\s+APERTURA\s+DE\s+"
    r"PROPOSICIONES)\s*:?\s*(?:\([^)]{0,30}\)\s*)?D[IÍ]A\s*:\s*(\d{1,2})\s+MES\s*:\s*"
    r"([A-ZÁÉÍÓÚ]+)\s+A[ÑN]O\s*:\s*(\d{4})(?:\s+HORA\s*:\s*(\d{1,2}):(\d{2}))?",
    re.I,
)
_PUBLISHED_TEXT = re.compile(
    r"el\s+d[ií]a\s+(\d{1,2})\s+de\s+([a-záéíóú]+)\s+de(?:l)?\s+(\d{4}),?\s+se\s+public[oó]\s+"
    r"la\s+presente\s+convocatoria",
    re.I,
)


def _text(fragment: str) -> str:
    return clean(html.unescape(re.sub(r"<[^>]+>", " ", fragment))) or ""


def _lines(fragment: str) -> list[str]:
    raw = re.sub(r"<br\s*/?>|</p>", "\n", fragment, flags=re.I)
    return [t for t in (_text(line) for line in raw.split("\n")) if t]


def _title(lines: list[str]) -> str:
    """El objeto sin las comillas que lo rodean: “Servicio de …”. → Servicio de …"""
    text = clean(" ".join(lines)) or ""
    text = re.sub(r"[”\"″]\s*\(", " (", text.strip(_QUOTES))
    return text.strip(_QUOTES)


def _kind(numero: str) -> str | None:
    key = numero.upper().replace(" ", "")
    if re.match(r"(?:INE-)?LP", key) or "-LPN-" in key:
        return "Licitación pública"
    if re.match(r"(?:INE-)?I(?:A3P?|3P)\b", key):
        return "Invitación a cuando menos tres personas"
    if "-AD-" in key:
        return "Adjudicación directa"
    return None


def _contract(numero: str) -> str | None:
    key = numero.upper().replace(" ", "")
    if "-SROP-" in key:
        return "Servicios relacionados con la obra pública"
    if "-OP-" in key:
        return "Obra pública"
    return None


def _state(numero: str, titulo: str) -> str | None:
    """Del objeto ("… en el estado de Puebla") o, si no, de la clave del número."""
    folded = fold(titulo)
    found = [(folded.find(fold(s)), -len(s), s) for s in STATES if fold(s) in folded]
    if found:
        return min(found)[2]  # el primero; a la par, el más largo ("Baja California Sur")
    for token in re.split(r"[\s/-]+", numero.upper()):
        code = re.sub(r"\d+", "", token)
        if code in STATE_CODES:
            return STATE_CODES[code]
    return None


def _day(m: re.Match[str] | None) -> str | None:
    if not m:
        return None
    try:
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
    except ValueError:
        return None


def _stage(docs: list[tuple[str, str, str | None]]) -> dict[str, Any]:
    """Etapa y fechas según los documentos publicados (nombre en minúsculas sin acentos)."""
    out: dict[str, Any] = {}
    for name, url, day in docs:
        if name.startswith("convocatoria") and "url" not in out:
            out["url"], out["publicado"] = url, day
        elif "cancelacion" in name:
            out["cancelada"] = True
        elif "adjudicacion directa" in name:
            out["adjudicada"] = True
        elif "fallo" in name and not re.search(r"diferimiento|anticipacion", name):
            out.setdefault("fallo", day or "")
            if "presentacion" in name:  # "Acta de Presentación y de Fallo"
                out.setdefault("apertura", day or "")
        elif "apertura" in name:
            out.setdefault("apertura", day or "")
        elif name.startswith("acta de junta de aclaraciones"):
            out.setdefault("aclaraciones", day or "")
    if out.pop("cancelada", False):
        out["estatus"], out["estatus_fuente"] = "cancelada", "Con acta de cancelación"
    elif out.pop("adjudicada", False):
        out["estatus"], out["estatus_fuente"] = "adjudicada", "Dictamen de adjudicación directa"
    elif "fallo" in out:
        out["estatus"], out["estatus_fuente"] = "concluida", "Con acta de fallo"
    elif "apertura" in out:
        out["estatus"], out["estatus_fuente"] = "en_evaluacion", "Con acta de apertura"
    else:
        out["estatus"], out["estatus_fuente"] = "abierta", "Sin acta de apertura"
    return out


def parse_page(page: str) -> list[dict[str, Any]]:
    """Un registro por bloque de texto con número y objeto, con los documentos que lo siguen."""
    split = page.find(">Órganos Delegacionales<")
    starts = [m.start() for m in re.finditer(re.escape(_WIDGET), page)]
    records: dict[str, dict[str, Any]] = {}
    for i, start in enumerate(starts):
        chunk = page[start : starts[i + 1] if i + 1 < len(starts) else len(page)]
        content = _CONTENT.search(chunk)
        lines = _lines(content.group(1)) if content else []
        if not lines:
            continue
        numero = re.sub(r"^No\.\s*", "", lines[0])
        year = _NUMBER.match(numero)
        if not year or "INE" not in numero.upper() or int(year.group(1)) < FIRST_YEAR:
            continue
        titulo = _title(lines[1:]) or numero
        if re.search(r"(?:^|-)E-\d", numero.upper()) or "enajenacion" in fold(titulo):
            continue  # venta de bienes del INE, no es una compra
        docs = []
        for href, label in _DOC.findall(chunk):
            label = _text(label)
            published = _PUBLISHED.search(label)
            name = fold(label[: published.start()] if published else label)
            url = urljoin(BASE, quote(html.unescape(href), safe="/:%?=&#"))
            docs.append((name, url, _day(published)))
        central = split < 0 or start < split
        stage = _stage(docs)
        rec_id = "ine:" + re.sub(r"\s+", "", numero)
        records.setdefault(
            rec_id,
            {
                "id": rec_id,
                "fuente": "ine",
                "fuente_id": numero,
                "numero": numero,
                "titulo": titulo,
                "comprador": BUYER,
                "unidad": "Oficinas Centrales" if central else "Órganos delegacionales",
                "entidad": "Ciudad de México" if central else _state(numero, titulo),
                "orden_gobierno": "Autónomo",
                "tipo_procedimiento": _kind(numero),
                "tipo_contratacion": _contract(numero),
                "estatus_fuente": stage["estatus_fuente"],
                "estatus": stage["estatus"],
                "publicado": stage.get("publicado"),
                "aclaraciones": stage.get("aclaraciones") or None,
                "apertura": stage.get("apertura") or None,
                "fallo": stage.get("fallo") or None,
                "url": stage.get("url") or LIST_URL,
            },
        )
    return list(records.values())


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    """Una sola página con todo el año; no hay histórico que cargar con ``backfill``."""
    return parse_page(client.get_ok(LIST_URL).text)


def _month_day(day: str, month: str, year: str) -> str | None:
    month_n = MONTHS.get(fold(month))
    if not month_n:
        return None
    try:
        return date(int(year), month_n, int(day)).isoformat()
    except ValueError:
        return None


def parse_text(text: str) -> dict[str, Any]:
    """Fecha de publicación y calendario (junta y apertura) de la convocatoria."""
    text = re.sub(r"\s+", " ", text)
    out: dict[str, Any] = {}
    if m := _PUBLISHED_TEXT.search(text):
        out["publicado"] = _month_day(*m.groups())
    for m in _CALENDAR.finditer(text):
        key = "aclaraciones" if fold(m.group(1)).startswith("junta") else "apertura"
        day = _month_day(m.group(2), m.group(3), m.group(4))
        if key in out or not day:
            continue
        hour, minute = m.group(5), m.group(6)
        out[key] = f"{day}T{int(hour):02d}:{minute}:00" if hour and int(hour) < 24 else day
    return {k: v for k, v in out.items() if v}


def docx_text(data: bytes) -> str:
    """Texto de ``word/document.xml``, un párrafo por renglón."""
    with zipfile.ZipFile(io.BytesIO(data)) as docx:
        xml = docx.read("word/document.xml").decode("utf-8", errors="replace")
    paragraphs = re.findall(r"<w:p[ >].*?</w:p>", xml, re.S)
    texts = ("".join(re.findall(r"<w:t(?:\s[^>]*)?>([^<]*)</w:t>", p)) for p in paragraphs)
    return html.unescape("\n".join(texts))


def pdf_text(data: bytes) -> str:
    from pypdf import PdfReader

    logging.getLogger("pypdf").setLevel(logging.ERROR)
    reader = PdfReader(io.BytesIO(data))
    return " ".join((p.extract_text() or "") for p in reader.pages[:PDF_PAGES])


def fetch_detail(client: PoliteClient, rec: dict[str, Any]) -> dict[str, Any]:
    """Solo lo vigente con convocatoria; se devuelve únicamente lo que la lista no trae."""
    missing = [k for k in ("publicado", "aclaraciones", "apertura") if not rec.get(k)]
    if rec.get("estatus") != "abierta" or not missing or rec.get("url") == LIST_URL:
        return {}
    data = client.get_ok(rec["url"]).content
    try:
        if data.startswith(b"%PDF"):
            text = pdf_text(data)
        elif data.startswith(b"PK"):
            text = docx_text(data)
        else:
            raise ValueError("no es PDF ni Word")
        found = parse_text(text)
    except Exception as exc:  # pypdf y zipfile lanzan sus propios errores con archivos dañados
        raise ValueError(f"{rec['numero']}: convocatoria ilegible ({exc})") from exc
    return {k: v for k, v in found.items() if k in missing}
