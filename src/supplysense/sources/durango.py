"""Durango: CompraNet Estatal de la Secretaría de Contraloría (comprasestatal.durango.gob.mx).

``/consulta/ProcedimientosDeContratacion`` es una sola página pública (unos 10 MB) con todos los
procedimientos desde 2017, del más reciente al más antiguo: número de expediente, dependencia,
tipo, categoría, objeto, fecha de publicación y liga al detalle. El número dice el tipo y el orden
de gobierno: ``LP`` licitación pública, ``IR`` invitación restringida, ``AD`` adjudicación
directa; ``/E/`` estatal, ``/M/`` municipal y ``/A/`` autónomo (el instituto electoral).

El detalle (``/consulta/ProcedimientosDeContratacion/{id}``) trae unidad compradora, tipo de
contratación, carácter y las fechas de junta, apertura y fallo (``AAAA-MM-DD HH:MM``).

El portal no publica estatus: las adjudicaciones directas se dan por concluidas y lo demás se
estima con las fechas. Hay fechas basura (``2000-03-19``, junta en 2000): se ignoran las anteriores
a 2010. Lo que trae número de control federal (``LA-``, ``IA-``…, fondos federales como el FAM)
se descarta porque ya viene de ComprasMX.
"""

from __future__ import annotations

import html
import re
from datetime import date, timedelta
from typing import Any

from ..dates import from_local
from ..http import PoliteClient
from ..text import clean

BASE = "https://comprasestatal.durango.gob.mx"
LIST_URL = BASE + "/consulta/ProcedimientosDeContratacion"
# Días de antigüedad (por publicación) en que vale la pena leer el detalle para tener fechas.
DETAIL_DAYS = 45
# Campos que llena el detalle: si la lista no los trae, conviene conservarlos.
DETAIL_FIELDS = ("unidad", "tipo_contratacion", "caracter", "aclaraciones", "apertura", "fallo")
TYPES = {
    "LP": "Licitación pública",
    "LPN": "Licitación pública",
    "IR": "Invitación restringida",
    "AD": "Adjudicación directa",
}
MIN_YEAR = 2010  # antes de esto, la fecha es basura
_ITEM = re.compile(r'<li class="mt-list-item">(.*?)</li>', re.S)
_LINK = re.compile(
    r'<a href="(/consulta/ProcedimientosDeContratacion/(\d+))">\s*(.*?)\s*</a>', re.S
)
_PUBLISHED = re.compile(r"Publicaci[óo]n:\s*<b>(\d{4}-\d{2}-\d{2})</b>")
_TYPE = re.compile(r"Tipo de Procedimiento:\s*<b>(.*?)</b>", re.S)
_P = re.compile(r"<p>(.*?)</p>", re.S)
_CONTROL = re.compile(r"control interno:\s*(.*)$", re.I | re.S)
_FIELD = re.compile(
    r'<label class="control-label[^"]*">(.*?)</label>\s*<div[^>]*>\s*<p[^>]*>(.*?)</p>', re.S
)
_FEDERAL = re.compile(r"^\s*(LA|LO|IA|IO|AA|AO)-", re.I)
_YEAR = re.compile(r"(20\d{2})\s*$")


def _text(fragment: str) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", fragment)).replace('""', '"')
    return clean(text) or ""


def _day(value: str | None) -> str | None:
    """Fecha ``AAAA-MM-DD`` (con hora opcional) → ISO; vacía o anterior a 2010 → None."""
    when = from_local(clean(value))
    return when if when and int(when[:4]) >= MIN_YEAR else None


def is_federal(numero: str | None, control: str | None = None) -> bool:
    return bool(_FEDERAL.match(numero or "") or _FEDERAL.match(control or ""))


def parse_list(page: str) -> list[dict[str, Any]]:
    records = []
    for item in _ITEM.findall(page):
        link = _LINK.search(item)
        if not link:
            continue
        numero, _, dependencia = _text(link.group(3)).partition(" - ")
        numero = numero.strip()
        paragraphs = [_text(p) for p in _P.findall(item)]
        objeto = next((p for p in paragraphs if not p.lower().startswith("número de control")), "")
        control = next((m.group(1).strip() for p in paragraphs if (m := _CONTROL.search(p))), None)
        if not numero or is_federal(numero, control):
            continue
        published = _PUBLISHED.search(item)
        prefix = numero.split("/", 1)[0].upper()
        kind = _TYPE.search(item)
        tipo = TYPES.get(prefix) or (
            _text(kind.group(1)).replace(" adquisiciones/Obra pública", "") if kind else None
        )
        records.append(
            {
                "id": f"dgo:{link.group(2)}",
                "fuente": "durango",
                "fuente_id": int(link.group(2)),
                "numero": numero,
                "titulo": objeto or numero,
                "comprador": dependencia.strip() or None,
                "entidad": "Durango",
                "orden_gobierno": "Municipal" if "/M/" in numero.upper() else "GEM",
                "tipo_procedimiento": tipo,
                # Sin estatus en el portal: la adjudicación directa ya está hecha al publicarse.
                "estatus": "concluida" if prefix == "AD" else "abierta",
                "publicado": _day(published.group(1)) if published else None,
                "url": BASE + link.group(1),
            }
        )
    return records


def parse_detail(page: str) -> dict[str, Any]:
    """Unidad compradora, tipo de contratación, carácter y fechas de los actos."""
    fields = {_text(k).rstrip(":").lower(): _text(v) for k, v in _FIELD.findall(page)}
    out: dict[str, Any] = {}
    unidad = fields.get("unidad compradora") or ""
    # "SFyA/E/014 - DIR. DE REC. MAT. ...": la clave de la unidad no se guarda.
    out["unidad"] = clean(unidad.split(" - ", 1)[-1]) if unidad else None
    out["tipo_contratacion"] = fields.get("tipo de contratación") or None
    caracter = fields.get("carácter de la licitación")
    out["caracter"] = caracter.capitalize() if caracter else None
    for key, label in (
        ("aclaraciones", "fecha y hora de junta de aclaraciones"),
        ("apertura", "fecha y hora de apertura de proposiciones"),
        ("fallo", "fecha y hora de evento de fallo"),
    ):
        out[key] = _day(fields.get(label))
    return {k: v for k, v in out.items() if v}


def _year(rec: dict[str, Any]) -> int | None:
    if rec.get("publicado"):
        return int(rec["publicado"][:4])
    m = _YEAR.search(rec["numero"])
    return int(m.group(1)) if m else None


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    """Una sola petición. Diario: lo publicado en los últimos 90 días; carga inicial: desde 2025."""
    records = parse_list(client.get_ok(LIST_URL).text)
    if backfill:
        return [r for r in records if (_year(r) or 0) >= 2025]
    since = (today - timedelta(days=90)).isoformat()
    return [r for r in records if (r.get("publicado") or "") >= since]


def fetch_detail(client: PoliteClient, rec: dict[str, Any]) -> dict[str, Any]:
    return parse_detail(client.get_ok(rec["url"]).text)
