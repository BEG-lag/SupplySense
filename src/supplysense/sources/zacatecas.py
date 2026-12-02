"""Zacatecas: licitaciones en el portal de la Secretaría de la Función Pública
(funcionpublica.zacatecas.gob.mx).

* ``/licitaciones``: tarjetas de las convocatorias activas (objeto, convocante, número, tipo,
  publicación, inicio y límite para adquirir las bases). El portal las pasa a "Convocatoria
  cerrada" cuando vence el límite de bases, así que "Convocatoria abierta" es confiable.
* ``/licitaciones/historial?page=N``: las cerradas, 10 por página, de la más reciente a 2020.
* ``/licitacion/{id}``: el detalle con junta, presentación y apertura de proposiciones y fallo,
  escritos en palabras ("viernes, 4 de diciembre de 2026, 11:00 am").

Hay fechas basura (01/01/2000): se ignoran las anteriores a 2010. Los números con prefijo
federal (``LA-``, ``IA-``…) se descartan porque ya vienen de ComprasMX.
"""

from __future__ import annotations

import html
import re
from datetime import date
from typing import Any

from ..dates import MONTHS, from_dmy
from ..http import PoliteClient
from ..text import clean, fold

BASE = "https://funcionpublica.zacatecas.gob.mx"
ACTIVE_URL = BASE + "/licitaciones"
HISTORY_URL = BASE + "/licitaciones/historial"
DETAIL_DAYS = 45
DETAIL_FIELDS = ("titulo", "registro", "aclaraciones", "apertura", "fallo")
DAILY_PAGES = 3  # del historial, para ver qué se cerró
MAX_PAGES = 80  # carga inicial: 2025 termina hacia la página 62
MIN_YEAR = 2010
OPEN = "convocatoria abierta"
_CARD = re.compile(
    r'<div class="card-header[^"]*">(.*?)<a href="(?:https://funcionpublica\.zacatecas\.gob\.mx)?'
    r'/licitacion/(\d+)"',
    re.S,
)
_STATUS = re.compile(r'<div class="text-white pl-2 bg-\w+ py-1">(.*?)</div>', re.S)
_PAIR = re.compile(r'<p class="font-weight-bold mb-0">(.*?)</p>\s*<p>(.*?)</p>', re.S)
_SHORT = re.compile(r"(\d{1,2})\s+([a-z]{3})[a-z]*\.?\s+(\d{4})")
_LONG = re.compile(
    r"(\d{1,2})\s+de\s+([a-z]+)\s+de\s+(\d{4})(?:,?\s*(\d{1,2}):(\d{2})\s*([ap])\.?\s*m)?"
)
_DETAIL = re.compile(r'<h6 class="text-muted[^"]*">(.*?)</h6>(.*?)</span>', re.S)
_FEDERAL = re.compile(r"^(LA|LO|IA|IO|AA|AO)-", re.I)
_INVITATION = re.compile(r"^(IE|IR|IA|IO|INV)-", re.I)
_SHORT_MONTHS = {name[:3]: n for name, n in MONTHS.items()}
_SHORT_MONTHS["set"] = 9


def _text(fragment: str) -> str:
    return clean(html.unescape(re.sub(r"<[^>]+>", " ", fragment))) or ""


def _number(value: str) -> str:
    """Número sin los espacios del portal: "SAD- 932079957-35-2026" → "SAD-932079957-35-2026"."""
    return re.sub(r"\s*-\s*", "-", value).strip(" .,;")


def _check(day: str | None) -> str | None:
    return day if day and int(day[:4]) >= MIN_YEAR else None


def short_date(value: str | None) -> str | None:
    """Fecha corta de las tarjetas: "7 dic. 2026" → "2026-12-07"."""
    m = _SHORT.search(fold(value))
    if not m or m.group(2) not in _SHORT_MONTHS:
        return None
    try:
        return _check(date(int(m.group(3)), _SHORT_MONTHS[m.group(2)], int(m.group(1))).isoformat())
    except ValueError:
        return None


def long_date(value: str | None) -> str | None:
    """Fecha del detalle: "viernes, 4 de diciembre de 2026, 01:00 pm" → "2026-12-04T13:00:00"."""
    m = _LONG.search(fold(value))
    if not m or m.group(2) not in MONTHS:
        return None
    day, month, year, hour, minute, half = m.groups()
    try:
        base = date(int(year), MONTHS[month], int(day)).isoformat()
    except ValueError:
        return None
    if not _check(base):
        return None
    if hour is None:
        return base
    h = int(hour) % 12 + (12 if half == "p" else 0)
    return f"{base}T{h:02d}:{minute}:00"


def parse_list(page: str) -> list[dict[str, Any]]:
    """Tarjetas de la página de activas o de una página del historial."""
    records = []
    for body, sid in _CARD.findall(page):
        fields = {_text(k).lower(): _text(v) for k, v in _PAIR.findall(body)}
        numero = _number(fields.get("número de licitación", ""))
        if not numero or _FEDERAL.match(numero):
            continue
        status = _STATUS.search(body)
        raw = _text(status.group(1)) if status else ""
        tipo = fields.get("tipo", "")
        is_open = raw.lower() == OPEN
        rec = {
            "id": f"zac:{sid}",
            "fuente": "zacatecas",
            "fuente_id": int(sid),
            "numero": numero,
            "titulo": _text(body.split("</div>", 1)[0]) or numero,
            "comprador": fields.get("entidad convocante") or None,
            "entidad": "Zacatecas",
            "orden_gobierno": "GEM",
            "tipo_procedimiento": "Invitación restringida"
            if _INVITATION.match(numero)
            else "Licitación pública",
            "tipo_contratacion": "Obra pública" if tipo.lower() == "obra" else "Adquisiciones",
            "estatus_fuente": raw or None,
            # Cerrada solo dice que venció el límite de bases: lo demás sale de las fechas.
            "estatus": "abierta",
            "publicado": _check(from_dmy(fields.get("fecha de publicación")))
            or short_date(fields.get("apertura de la convocatoria")),
            "registro": short_date(fields.get("límite para adquirir las bases")),
            "url": f"{BASE}/licitacion/{sid}",
        }
        if is_open:
            rec["estatus_oficial"] = True
        records.append({k: v for k, v in rec.items() if v is not None})
    return records


_DETAIL_KEYS = {
    "descripción": "titulo",
    "fecha limite de las bases": "registro",
    "junta de aclaraciones": "aclaraciones",
    "presentación de proposiciones, apertura técnica y económica": "apertura",
    "fecha de fallo": "fallo",
}


def parse_detail(page: str) -> dict[str, Any]:
    """Objeto completo, límite de bases y fechas de junta, apertura y fallo."""
    out: dict[str, Any] = {}
    for label, value in _DETAIL.findall(page):
        key = _DETAIL_KEYS.get(_text(label).rstrip(":").lower())
        if key == "titulo":
            out[key] = _text(value)
        elif key:
            out[key] = long_date(_text(value))
    return {k: v for k, v in out.items() if v}


def _year(rec: dict[str, Any]) -> int:
    if rec.get("publicado"):
        return int(rec["publicado"][:4])
    m = re.search(r"(20\d{2})$", rec["numero"])
    return int(m.group(1)) if m else 0


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    """Activas y las primeras páginas del historial (diario: 4 peticiones); en la carga inicial,
    el historial hasta llegar a 2024."""
    records = {r["id"]: r for r in parse_list(client.get_ok(ACTIVE_URL).text)}
    older = 0  # páginas seguidas solo con años anteriores (el orden no es estricto)
    for page in range(1, (MAX_PAGES if backfill else DAILY_PAGES) + 1):
        text = client.get_ok(HISTORY_URL, params={"page": page}).text
        if not _CARD.search(text):
            break  # se acabó el historial
        found = parse_list(text)
        for rec in found:
            records.setdefault(rec["id"], rec)  # la activa manda
        older = older + 1 if found and all(_year(r) < 2025 for r in found) else 0
        if backfill and older >= 2:
            break
    if backfill:
        return [r for r in records.values() if _year(r) >= 2025]
    return list(records.values())


def fetch_detail(client: PoliteClient, rec: dict[str, Any]) -> dict[str, Any]:
    return parse_detail(client.get_ok(rec["url"]).text)
