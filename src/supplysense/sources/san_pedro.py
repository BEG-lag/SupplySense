"""San Pedro Garza García: licitaciones de la Dirección de Adquisiciones del municipio.

Sitio: licitaciones.sanpedro.gob.mx. ``Default.aspx?Year=AAAA&T=1&Pro=1`` es una página ASP.NET
(unos 550 KB) con un acordeón por licitación pública nacional del año (unas 70 en 2026): objeto y
número ("… N° SAIA-DA-CL-70/2026"), tipo de procedimiento, área solicitante y las etapas que ya
ocurrieron, cada una con su fecha y su PDF: aprobación de las bases, convocatoria, bases, juntas
de aclaraciones, apertura de propuesta técnica y económica, comité y fallo. Al final viene el
estatus del portal: "En Proceso", "Finalizada", "Declarada Desierta" o "Cancelada". ``T=2``
(internacionales) y ``T=3`` (invitaciones) se leen igual; en 2025 y 2026 vienen vacías. El
parámetro ``Pro`` (concurso, adjudicación directa, subasta) no cambia el listado.

El estatus es el del portal; "En Proceso" se precisa con las etapas: con fallo, concluida; con
apertura, en evaluación; si no, abierta. Como las etapas solo aparecen cuando ocurren, de lo
abierto el detalle lee las bases (PDF con texto; la convocatoria es un escaneo) para las fechas
programadas de junta y apertura. No se leen contratos, ganador ni monto.
"""

from __future__ import annotations

import html
import io
import logging
import re
from datetime import date
from typing import Any

from ..dates import from_spanish, recent_years
from ..http import PoliteClient
from ..text import clean, fold

BASE = "https://licitaciones.sanpedro.gob.mx"
LIST_URL = BASE + "/Default.aspx"
BUYER = "Municipio de San Pedro Garza García"
FIRST_YEAR = 2025
DETAIL_DAYS = 45
# T del portal: 1 nacionales, 2 internacionales, 3 invitación a cuando menos tres personas.
TYPES = {
    1: "Licitación pública",
    2: "Licitación pública",
    3: "Invitación a cuando menos tres personas",
}
MONTHS = {
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
    "jul": 7, "ago": 8, "sep": 9, "oct": 10, "nov": 11, "dic": 12,
}  # fmt: skip
STATUS = {
    "finalizada": "concluida",
    "declarada desierta": "desierta",
    "desierta": "desierta",
    "cancelada": "cancelada",
}
_ITEM = "<div class='accordion-container'>"
_TITLE = re.compile(r"class='accordion-titulo'>\s*<p>(.*?)<span", re.S)
_NUMBER = re.compile(r"^(.*?)\s*N\s*[°º]\s*(\S.*)$", re.S)
_KIND = re.compile(r"TIPO DE PROCEDIMIENTO:\s*([^<]*)</p>")
_SOLICITA = re.compile(r"Solicitante\s*</th>\s*<td>(.*?)</th>", re.S)
_STAGE = re.compile(r"</i>&nbsp;([^<]*)</td>\s*<td[^>]*>([^<]*)</td>\s*<td[^>]*>(.*?)</td>", re.S)
_DOC = re.compile(r"href='(?:\.\./)*(Doc/[^']+)'")
_STATUS = re.compile(r"color:#2268AE;'[^>]*>\s*<tbody>\s*<tr>\s*<td>([^<]*)</td>")
_DAY = re.compile(r"(\d{1,2})\s+([A-Za-zÁÉÍÓÚáéíóú]{3})[a-záéíóú.]*\s+(\d{4})")
# Tabla de actos de las bases: "JUNTA DE ACLARACIONES 17 de diciembre de 2026 12:30 hrs."
_WHEN = r"(\d{1,2}\s+de\s+[a-záéíóú]+\s+de(?:l)?\s+\d{4})\s+(\d{1,2}):(\d{2})"
_JUNTA = re.compile(r"JUNTA\s+DE\s+ACLARACIONES\s+" + _WHEN, re.I)
_APERTURA = re.compile(r"APERTURA\s+DE\s+PROPUESTA\s+T[ÉE]CNICA\s+" + _WHEN, re.I)


def _text(fragment: str) -> str:
    return clean(html.unescape(re.sub(r"<[^>]+>", " ", fragment))) or ""


def _day(value: str) -> str | None:
    """``09 Dic 2026`` → ``2026-12-09``."""
    m = _DAY.search(value or "")
    if not m or fold(m.group(2)) not in MONTHS:
        return None
    try:
        return date(int(m.group(3)), MONTHS[fold(m.group(2))], int(m.group(1))).isoformat()
    except ValueError:
        return None


def _kind(text: str, tipo: int) -> str:
    return TYPES[3] if "invitacion" in fold(text) else TYPES.get(tipo, TYPES[1])


def stage(stages: dict[str, str]) -> tuple[str, str]:
    """Estatus y su explicación cuando el portal solo dice "En Proceso"."""
    if "fallo" in stages:
        return "concluida", "En Proceso, con acta de fallo"
    if "apertura" in stages:
        return "en_evaluacion", "En Proceso, con acta de apertura"
    return "abierta", "En Proceso, sin acta de apertura"


def parse_item(chunk: str, year: int, tipo: int = 1) -> dict[str, Any] | None:
    head = _TITLE.search(chunk)
    m = _NUMBER.match(_text(head.group(1))) if head else None
    if not m:
        return None
    titulo, numero = clean(m.group(1)) or "", clean(m.group(2)) or ""
    dates: dict[str, str] = {}
    docs: dict[str, str] = {}
    for label, when, cell in _STAGE.findall(chunk):
        key = fold(_text(label))
        if key.startswith("convocatoria"):
            key = "publicado"
        elif key.startswith("bases"):
            key = "bases"
        elif key.startswith("junta"):
            key = "aclaraciones"
        elif key.startswith("apertura"):  # la técnica va primero; a veces solo la económica
            key = "apertura"
        elif key != "fallo":  # "Fallo Diferido" solo avisa que se pospone
            continue
        day = _day(when)
        if day and key not in dates:
            dates[key] = day
        doc = _DOC.search(cell)
        if doc and key not in docs:
            docs[key] = f"{BASE}/{doc.group(1)}"
    portal = _STATUS.findall(chunk)
    estatus_portal = _text(portal[-1]) if portal else ""
    if fold(estatus_portal) in STATUS:
        estatus, fuente = STATUS[fold(estatus_portal)], estatus_portal
    else:
        estatus, fuente = stage(dates)
    kind = _KIND.search(chunk)
    solicita = _SOLICITA.search(chunk)
    return {
        "id": f"spgg:{numero}",
        "fuente": "san_pedro",
        "fuente_id": numero,
        "numero": numero,
        "titulo": titulo or numero,
        "comprador": BUYER,
        "unidad": (_text(solicita.group(1)) or None) if solicita else None,
        "entidad": "Nuevo León",
        "orden_gobierno": "Municipal",
        "tipo_procedimiento": _kind(kind.group(1) if kind else "", tipo),
        "estatus": estatus,
        "estatus_fuente": fuente,
        "publicado": dates.get("publicado") or dates.get("bases"),
        "aclaraciones": dates.get("aclaraciones"),
        "apertura": dates.get("apertura"),
        "fallo": dates.get("fallo"),
        "url": docs.get("bases")
        or docs.get("publicado")
        or f"{LIST_URL}?Year={year}&T={tipo}&Pro=1",
    }


def parse_page(page: str, year: int, tipo: int = 1) -> list[dict[str, Any]]:
    records = (parse_item(chunk, year, tipo) for chunk in page.split(_ITEM)[1:])
    return [r for r in records if r]


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    years = range(FIRST_YEAR, today.year + 1) if backfill else recent_years(today)
    records: dict[str, dict[str, Any]] = {}
    for year in years:
        for tipo in TYPES:
            page = client.get_ok(LIST_URL, params={"Year": year, "T": tipo, "Pro": 1}).text
            for rec in parse_page(page, year, tipo):
                records.setdefault(rec["id"], rec)
    return sorted(records.values(), key=lambda r: r["publicado"] or "", reverse=True)


def _when(m: re.Match[str] | None) -> str | None:
    if not m:
        return None
    day = from_spanish(m.group(1))
    return f"{day}T{int(m.group(2)):02d}:{m.group(3)}:00" if day else None


def parse_bases(text: str) -> dict[str, Any]:
    """Fechas programadas de junta de aclaraciones y apertura técnica en la tabla de actos."""
    text = re.sub(r"\s+", " ", text)
    out = {
        "aclaraciones": _when(_JUNTA.search(text)),
        "apertura": _when(_APERTURA.search(text)),
    }
    return {k: v for k, v in out.items() if v}


def pdf_text(data: bytes) -> str:
    from pypdf import PdfReader

    logging.getLogger("pypdf").setLevel(logging.ERROR)
    reader = PdfReader(io.BytesIO(data))
    return " ".join((p.extract_text() or "") for p in reader.pages[:4])


def fetch_detail(client: PoliteClient, rec: dict[str, Any]) -> dict[str, Any]:
    """Solo lo abierto, y solo las fechas que el listado todavía no trae (las de las actas
    mandan)."""
    if rec.get("estatus") != "abierta" or not (rec.get("url") or "").endswith(".pdf"):
        return {}
    data = client.get_ok(rec["url"]).content
    if not data.startswith(b"%PDF"):
        raise ValueError(f"{rec['numero']}: las bases no son un PDF")
    try:
        found = parse_bases(pdf_text(data))
    except Exception as exc:  # pypdf lanza sus propios errores con un PDF dañado
        raise ValueError(f"{rec['numero']}: PDF ilegible ({exc})") from exc
    return {k: v for k, v in found.items() if not rec.get(k)}
