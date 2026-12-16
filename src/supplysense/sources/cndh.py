"""CNDH: licitaciones e invitaciones de la Comisión Nacional de los Derechos Humanos.

El portal de contrataciones (appweb.cndh.org.mx/contrataciones, ASP clásico en cp1252) tiene una
tabla por tipo de procedimiento, 25 renglones por página (``?offset=25``), del más reciente al
más viejo: ``act_adqLicitacion.asp`` (licitaciones públicas, unas 340 desde 2010) y
``act_adqInvitacion.asp`` (invitaciones a cuando menos tres personas). Cada renglón trae
ejercicio, número (``LPN-CNDH-11-27``, ``IN3P-CNDH-01-26``), descripción y los PDF de cada etapa:
convocatoria, resumen del DOF, junta de aclaraciones, recepción de ofertas, fallo y documentos
relacionados. Las tablas de obra pública no se leen: no tienen nada desde 2021.

La lista no tiene fechas. La etapa sale de las actas publicadas: con fallo, concluida; con acta
de recepción de ofertas, en evaluación; si no, abierta. De lo que no tiene fallo se lee la
convocatoria (PDF con texto, más de 100 páginas): fechas de la junta, de la presentación y
apertura y del fallo programado. La convocatoria no dice cuándo se publicó y no hay ganador ni
monto fuera del acta de fallo.
"""

from __future__ import annotations

import html
import io
import logging
import re
from datetime import date
from typing import Any
from urllib.parse import quote

from ..http import PoliteClient
from ..text import clean, decode_mixed, fold

BASE = "https://appweb.cndh.org.mx/contrataciones/"
LISTS = {
    "act_adqLicitacion.asp": "Licitación pública",
    "act_adqInvitacion.asp": "Invitación a cuando menos tres personas",
}
BUYER = "Comisión Nacional de los Derechos Humanos"
PAGE_SIZE = 25
FIRST_YEAR = 2025
# Páginas por tabla en la lectura diaria (licitaciones, invitaciones) y en la carga inicial.
DAILY_PAGES = (2, 1)
BACKFILL_PAGES = 15
# La lista no trae fechas: el detalle se lee una vez por registro aunque no tenga fecha.
DETAIL_UNDATED = True
PDF_PAGES = 30
_ROW = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.S | re.I)
_CELL = re.compile(r"<td\b[^>]*>(.*?)</td>", re.S | re.I)
_DOC = re.compile(r"<img\b[^>]*MM_openBrWindow\('([^']+)'[^>]*>", re.S | re.I)
_DOC_TITLE = re.compile(r'title="([^"]*)"', re.I)
_DONE = ("concluida", "desierta", "cancelada")
MONTHS = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
    "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
}  # fmt: skip
# Los textos de pypdf parten palabras ("e l día"): se toleran en "el" y en "día".
_WHEN = (
    r"(?<!tardar )\be\s?l\s+(?:d\s?[ií]\s?a\s+)?"
    r"(?:(?:lunes|martes|mi[eé]rcoles|jueves|viernes|s[aá]bado|domingo)\s+)?"
    r"(\d{1,2})\s+de\s+([a-záéíóú]+)\s+del?\s+(\d{4})"
    r"(?:,?\s*(?:a\s+las|en\s+punto\s+de\s+las)\s+(\d{1,2})\s?:\s?(\d{2}))?"
)
# Hasta 450 caracteres entre el nombre del acto y su fecha, sin cruzar un fin de oración.
_GAP = r"(?:(?!\.\s+(?-i:[A-ZÁÉÍÓÚÑ])).){0,450}?"
_EVENTS = {
    "aclaraciones": r"junta\s+de\s+aclaraci[oó]n(?:es)?|la\s+junta\s+se\s+llevar[aá]",
    "apertura": r"apertura\s+de\s+(?:las\s+)?proposiciones|recepci[oó]n\s+de\s+(?:las\s+)?ofertas",
    "fallo": r"acto\s+de\s+fallo|emisi[oó]n\s+del\s+fallo",
}
_EVENT_RE = {key: re.compile(f"(?:{kw}){_GAP}{_WHEN}", re.I) for key, kw in _EVENTS.items()}


def _text(fragment: str) -> str:
    return clean(html.unescape(re.sub(r"<[^>]+>", " ", fragment))) or ""


def _docs(cells: list[str]) -> list[tuple[str, str]]:
    """(tipo, liga) de cada documento: el tipo sale del ``title`` del ícono ("FALLO",
    "RECEPCIÓN DE OFERTAS"…), que el portal escribe con acentos dañados."""
    docs = []
    for cell in cells:
        for m in _DOC.finditer(cell):
            title = _DOC_TITLE.search(m.group(0))
            kind = fold(html.unescape(title.group(1))) if title else ""
            docs.append((kind, BASE + quote(html.unescape(m.group(1)), safe="/")))
    return docs


def _status(docs: list[tuple[str, str]]) -> tuple[str, str]:
    files = " ".join(fold(url) for _, url in docs)
    kinds = [kind for kind, _ in docs]
    fallos = [fold(url) for kind, url in docs if kind.startswith("fallo")]
    if "cancela" in files:
        return "cancelada", "Con acta de cancelación"
    if fallos:
        if any("desiert" in url for url in fallos):
            return "desierta", "Con acta de fallo (desierta)"
        return "concluida", "Con acta de fallo"
    if any(k.startswith(("recepci", "presentaci")) for k in kinds):
        return "en_evaluacion", "Con acta de recepción de ofertas"
    return "abierta", "Sin acta de recepción de ofertas"


def parse_list(page: str, path: str) -> list[dict[str, Any]]:
    """Un registro por renglón de la tabla ``path``, con ejercicio, número y descripción."""
    records = []
    for row in _ROW.findall(page):
        cells = _CELL.findall(row)
        if len(cells) < 5:
            continue
        texts = [_text(c) for c in cells[:4]]
        if not (texts[0].isdigit() and re.fullmatch(r"(?:19|20)\d{2}", texts[1])):
            continue
        numero = texts[2]
        if not numero:
            continue
        docs = _docs(cells[4:])
        estatus, fuente = _status(docs)
        convocatoria = next((url for kind, url in docs if kind.startswith("convocatoria")), None)
        titulo = texts[3].strip(' "“”') or numero
        records.append(
            {
                "id": f"cndh:{numero}",
                "fuente": "cndh",
                "fuente_id": numero,
                "numero": numero,
                "titulo": titulo,
                "comprador": BUYER,
                "entidad": "Ciudad de México",
                "orden_gobierno": "Autónomo",
                "tipo_procedimiento": LISTS[path],
                "estatus_fuente": fuente,
                "estatus": estatus,
                "ejercicio": int(texts[1]),
                "url": convocatoria or BASE + path,
            }
        )
    return records


def _has_next(page: str, offset: int) -> bool:
    return f'offset={offset + PAGE_SIZE}"' in page


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    """Las primeras páginas de cada tabla; en la carga inicial, hasta llegar a 2024."""
    records: dict[str, dict[str, Any]] = {}
    for path, daily in zip(LISTS, DAILY_PAGES, strict=True):
        for n in range(BACKFILL_PAGES if backfill else daily):
            params = {"offset": n * PAGE_SIZE} if n else None
            page = decode_mixed(client.get_ok(BASE + path, params=params).content)
            rows = parse_list(page, path)
            for rec in rows:
                if rec["ejercicio"] >= FIRST_YEAR:
                    records.setdefault(rec["id"], rec)
            if not rows or min(r["ejercicio"] for r in rows) < FIRST_YEAR:
                break
            if not _has_next(page, n * PAGE_SIZE):
                break
    for rec in records.values():
        del rec["ejercicio"]
    return list(records.values())


def _when(m: re.Match[str]) -> str | None:
    day, month, year, hour, minute = m.groups()
    month_n = MONTHS.get(fold(month))
    if not month_n:
        return None
    try:
        base = date(int(year), month_n, int(day)).isoformat()
    except ValueError:
        return None
    if hour is None or int(hour) > 23:
        return base
    return f"{base}T{int(hour):02d}:{minute}:00"


def parse_text(text: str) -> dict[str, Any]:
    """Junta de aclaraciones, presentación y apertura y fallo programado de la convocatoria."""
    text = re.sub(r"\s+", " ", text)
    out = {}
    for key, pattern in _EVENT_RE.items():
        if m := pattern.search(text):
            out[key] = _when(m)
    return {k: v for k, v in out.items() if v}


def pdf_text(data: bytes) -> str:
    from pypdf import PdfReader

    logging.getLogger("pypdf").setLevel(logging.ERROR)
    reader = PdfReader(io.BytesIO(data))
    return " ".join((p.extract_text() or "") for p in reader.pages[:PDF_PAGES])


def fetch_detail(client: PoliteClient, rec: dict[str, Any]) -> dict[str, Any]:
    """Solo de lo que no tiene fallo y sí tiene convocatoria; lo demás no se descarga."""
    if rec.get("estatus") in _DONE or not rec.get("url", "").lower().endswith(".pdf"):
        return {}
    data = client.get_ok(rec["url"]).content
    if not data.startswith(b"%PDF"):
        raise ValueError(f"{rec['numero']}: la convocatoria no es un PDF")
    try:
        return parse_text(pdf_text(data))
    except Exception as exc:  # pypdf lanza sus propios errores con un PDF dañado
        raise ValueError(f"{rec['numero']}: PDF ilegible ({exc})") from exc
