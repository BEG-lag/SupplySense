"""SEAPAL Vallarta: licitaciones del organismo municipal de agua de Puerto Vallarta.

La página ``/concursos-y-licitaciones`` trae dos tablas en HTML: "Licitaciones Activas" y
"Licitaciones Vencidas" (unas 420, desde 2022). Cada una es un botón con número y objeto y una
tarjeta con nombre, número, categoría, fecha de finalización y las ligas a bases, convocatoria y
actas. No hay fecha de publicación, ganador ni monto. La fecha de finalización se toma como la
presentación de propuestas: el estatus lo estiman las fechas.

Los números dicen el tipo: ``LPL`` local, ``LPM`` municipal, ``LPN`` nacional; ``SC``/``CC`` sin
o con concurrencia del comité.
"""

from __future__ import annotations

import html
import re
from datetime import date
from typing import Any
from urllib.parse import quote

from ..dates import from_dmy
from ..http import PoliteClient
from ..text import clean

BASE = "https://www.seapal.gob.mx"
LIST_URL = BASE + "/concursos-y-licitaciones"
BUYER = "Sistema de los Servicios de Agua Potable, Drenaje y Alcantarillado de Puerto Vallarta"
_ITEM = re.compile(
    r'data-bs-target="#(active|inactive)(\d+)".*?>(.*?)</button>\s*'
    r'<div class="collapse" id="\1\2">(.*?)</div>\s*</div>',
    re.S,
)
_FIELD = re.compile(r"<p>\s*([^:<]+):\s*(.*?)\s*</p>", re.S)
_DOC = re.compile(r'<a href="([^"]+)"[^>]*>(.*?)</a>', re.S)


def _text(fragment: str) -> str:
    return clean(html.unescape(re.sub(r"<[^>]+>", " ", fragment))) or ""


def _absolute(path: str) -> str:
    path = html.unescape(path)
    return path if path.startswith("http") else BASE + quote(path, safe="/")


def _kind(numero: str) -> str | None:
    return "Licitación pública" if re.search(r"\bL?P[LMN](?:SC|CC)\b", numero) else None


def parse_page(page: str, today: date) -> list[dict[str, Any]]:
    records: dict[str, dict[str, Any]] = {}
    for state, n, button, card in _ITEM.findall(page):
        fields = {_text(k).lower(): _text(v) for k, v in _FIELD.findall(card)}
        numero = fields.get("número") or fields.get("numero") or _text(button).split(" ")[0]
        titulo = fields.get("nombre") or re.sub(r"^\S+\s+ADQUISICION DE:\s*", "", _text(button))
        if not numero:
            continue
        cierre = from_dmy(fields.get("fecha de finalizacion"))
        docs = [(_absolute(u), _text(label)) for u, label in _DOC.findall(card)]
        convocatoria = next((u for u, label in docs if "CONVOCATORIA" in label.upper()), None)
        open_now = state == "active" and not (cierre and cierre[:10] < today.isoformat())
        records[f"seapal:{n}"] = {
            "id": f"seapal:{n}",
            "fuente": "seapal",
            "fuente_id": int(n),
            "numero": numero,
            "titulo": titulo or numero,
            "comprador": BUYER,
            "entidad": "Jalisco",
            "orden_gobierno": "Municipal",
            "tipo_procedimiento": _kind(numero),
            "estatus_fuente": "Activa" if state == "active" else "Vencida",
            "estatus": "abierta" if open_now else "en_evaluacion",
            "apertura": cierre,
            "url": convocatoria or (docs[0][0] if docs else LIST_URL),
        }
    return list(records.values())


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    return parse_page(client.get_ok(LIST_URL).text, today)
