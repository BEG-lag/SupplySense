"""Colima: Sistema Electrónico de Compras Públicas (SECOP, secop.col.gob.mx) del gobierno estatal.

La página de inicio trae la tabla de licitaciones "En proceso". El formulario de búsqueda,
enviado por POST a ``/index.php/Secop/ajax_licitaciones`` con ``LstStatus`` (1 en proceso,
2 concluida, 3 desierta, 4 cancelado), devuelve JSON con las mismas filas en HTML, desde 2017:
número, fecha de presentación de propuestas, comité, descripción y estatus oficial. Se usa el
POST para los cuatro estatus. El detalle
(``/secop/detalle_licitacion/{id en base64}``) agrega límite de bases, junta y fallo.

No hay fecha de publicación ni ganadores. El comité que convoca se traduce a la dependencia o
entidad. Los números ``LO-``/``LA-`` (obra y adquisiciones con recursos federales, sobre todo del
INCOIFED) se descartan porque ya vienen de ComprasMX.
"""

from __future__ import annotations

import base64
import html
import re
from datetime import date, timedelta
from typing import Any

from ..dates import from_dmy, from_local
from ..http import PoliteClient
from ..text import clean, fold

BASE = "https://secop.col.gob.mx"
AJAX_URL = BASE + "/index.php/Secop/ajax_licitaciones"
# No hay fecha de publicación: la antigüedad se cuenta desde la presentación de propuestas.
DETAIL_DAYS = 30
DETAIL_FIELDS = ("titulo", "registro", "aclaraciones", "apertura", "fallo")
STATUS_CODES = (1, 2, 3, 4)
STATUS = {
    "en proceso": "abierta",
    "concluida": "concluida",
    "desierta": "desierta",
    "cancelado": "cancelada",
    "cancelada": "cancelada",
}
# Comité que convoca → (dependencia o entidad, orden de gobierno).
COMMITTEES = {
    "comité central (ssa)": ("Secretaría de Planeación, Finanzas y Administración", "GEM"),
    "subcomité de la secretaría de salud": ("Secretaría de Salud y Bienestar Social", "GEM"),
    "comité de ciapacov": (
        "Comisión Intermunicipal de Agua Potable y Alcantarillado de Colima y Villa de Álvarez",
        "Municipal",
    ),
    "comité del instituto colimense de la infraestructura física educativa (incoifed)": (
        "Instituto Colimense de la Infraestructura Física Educativa",
        "GEM",
    ),
    "comité unidad estatal de licitación de obra pública": (
        "Secretaría de Infraestructura, Desarrollo Urbano y Movilidad",
        "GEM",
    ),
    "comité de la coordinación de los servicios educativos del estado de colima": (
        "Coordinación de los Servicios Educativos del Estado de Colima",
        "GEM",
    ),
    "comité del dif": (
        "Sistema para el Desarrollo Integral de la Familia del Estado de Colima",
        "GEM",
    ),
    "subcomité del secretariado ejecutivo del sistema estatal de seguridad pública": (
        "Secretariado Ejecutivo del Sistema Estatal de Seguridad Pública",
        "GEM",
    ),
    "comité del ipecol": (
        "Instituto de Pensiones de los Servidores Públicos del Estado de Colima",
        "GEM",
    ),
    "comité del conalep": ("Colegio de Educación Profesional Técnica del Estado de Colima", "GEM"),
}
OBRA = "comité unidad estatal de licitación de obra pública"
_ROW = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S)
_CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.S)
_HREF = re.compile(r'href="([^"]*/detalle_licitacion/([A-Za-z0-9+/=_-]+))"')
_INPUT = re.compile(r'<input[^>]*value="([^"]*)"[^>]*id="(\w+)"')
_TEXTAREA = re.compile(r"<textarea[^>]*>(.*?)</textarea>", re.S)
_FEDERAL = re.compile(r"^(LA|LO|IA|IO|AA|AO)-", re.I)
_COMMITTEE_PREFIX = re.compile(r"^(?:sub)?comit[ée]\s+(?:del?|de la)?\s*", re.I)
_SOLICITA = re.compile(r",?\s*SOLICITAD[OA]S? POR (?:LA |EL |LOS |LAS )?(.+?)\.?\s*$", re.I | re.S)


def _text(fragment: str) -> str:
    return clean(html.unescape(re.sub(r"<[^>]+>", " ", fragment))) or ""


def _number(value: str) -> str:
    """Quita "No." y puntuación al inicio ("No. 06007-010-25", ". LA-906025990-E4-2022")."""
    return re.sub(r"^[\s.]*(?:No\.?\s*)?", "", value, flags=re.I).strip()


def _when(value: str | None) -> str | None:
    """Fecha con hora; una hora 00:00 quiere decir que solo se publicó el día."""
    when = from_local(value) or from_dmy(value)
    return when[:10] if when and when.endswith("T00:00:00") else when


def decode_id(token: str) -> int | None:
    try:
        raw = base64.b64decode(token + "=" * (-len(token) % 4)).decode()
    except ValueError:
        return None
    return int(raw) if raw.isdigit() else None


def buyer(committee: str) -> tuple[str, str]:
    known = COMMITTEES.get(committee.lower())
    if known:
        return known
    return _COMMITTEE_PREFIX.sub("", committee).strip() or committee, "GEM"


def parse_rows(fragment: str) -> list[dict[str, Any]]:
    """Filas de la tabla de la página de inicio o del campo ``html`` del JSON."""
    records = []
    for row in _ROW.findall(fragment):
        cells = _CELL.findall(row)
        link = _HREF.search(row)
        if len(cells) < 5 or not link:
            continue
        numero = _number(_text(cells[0]))
        n = decode_id(link.group(2))
        if not numero or n is None or _FEDERAL.match(numero):
            continue
        committee = _text(cells[2])
        comprador, orden = buyer(committee)
        titulo = _text(cells[3])
        solicita = _SOLICITA.search(titulo)
        unidad = clean(solicita.group(1)) if solicita else None
        if unidad and fold(unidad) == fold(comprador):
            unidad = None
        raw = _text(cells[4])
        records.append(
            {
                "id": f"col:{n}",
                "fuente": "colima",
                "fuente_id": n,
                "numero": numero,
                "titulo": titulo or numero,
                "comprador": comprador,
                "unidad": unidad,
                "entidad": "Colima",
                "orden_gobierno": orden,
                "tipo_procedimiento": "Licitación pública",
                "tipo_contratacion": "Obra pública" if committee.lower() == OBRA else None,
                "estatus_fuente": raw or None,
                # "En proceso" abarca hasta el fallo: si está abierta lo deciden las fechas.
                "estatus": STATUS.get(raw.lower(), "abierta"),
                "apertura": _when(_text(cells[1])),
                "url": link.group(1),
            }
        )
    return records


def parse_detail(page: str) -> dict[str, Any]:
    """Límite de bases, junta, presentación de propuestas y fallo del formulario del detalle."""
    fields = {k: html.unescape(v).strip() for v, k in _INPUT.findall(page)}
    out: dict[str, Any] = {
        "registro": _when(fields.get("fecha_limite")),
        "aclaraciones": _when(fields.get("junta")),
        "apertura": _when(fields.get("fpresentacion")),
        "fallo": _when(fields.get("fallo")),
    }
    # A veces el fallo trae un mes equivocado y queda antes de la apertura: no se usa.
    if out["fallo"] and out["apertura"] and out["fallo"][:10] < out["apertura"][:10]:
        out["fallo"] = None
    m = _TEXTAREA.search(page)
    if m:
        out["titulo"] = _text(m.group(1))
    return {k: v for k, v in out.items() if v}


def fetch_status(client: PoliteClient, code: int) -> list[dict[str, Any]]:
    data = {"LstComite": "0", "datepicker": "", "datepicker2": "", "LstStatus": str(code)}
    payload = client.post_ok(AJAX_URL, data=data).json()
    return parse_rows(payload.get("html") or "")


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    """Cuatro peticiones (una por estatus). Diario: lo que se presentó en los últimos 180 días o
    después; carga inicial: desde 2025."""
    since = "2025-01-01" if backfill else (today - timedelta(days=180)).isoformat()
    records: dict[str, dict[str, Any]] = {}
    for code in STATUS_CODES:
        for rec in fetch_status(client, code):
            if (rec.get("apertura") or "9999") >= since:
                records[rec["id"]] = rec
    return list(records.values())


def fetch_detail(client: PoliteClient, rec: dict[str, Any]) -> dict[str, Any]:
    return parse_detail(client.get_ok(rec["url"]).text)
