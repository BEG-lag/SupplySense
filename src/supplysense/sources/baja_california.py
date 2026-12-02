"""Baja California: Plataforma Integral de Adquisiciones de la Oficialía Mayor de Gobierno
(tramites.ebajacalifornia.gob.mx/Compras).

``/Compras/Licitaciones/BusquedaLicitaciones`` es la fuente de la tabla Kendo del portal y
responde JSON sin sesión: ``anio`` y ``tipoId=1`` (estatal) dan todas las licitaciones estatales
del año en una petición (``Datos.Data``) con número, carácter, ramo, descripción recortada,
estatus y fecha de publicación. El ``EstatusNombre`` (CONVOCATORIA, FALLO) no se actualiza a
tiempo y no se usa. El detalle (``VerDetalle?folio=<número>``) trae la descripción completa,
la dependencia solicitante y las fechas de junta, recepción y apertura técnica, fallo técnico y
apertura económica, y fallo.

El detalle muestra nombre y correo de un servidor público como contacto: no se leen.
"""

from __future__ import annotations

import html
import re
from datetime import date, timedelta
from typing import Any
from urllib.parse import quote

from ..dates import from_dmy
from ..http import FetchError, PoliteClient
from ..text import clean

BASE = "https://tramites.ebajacalifornia.gob.mx/Compras/Licitaciones"
LIST_URL = BASE + "/BusquedaLicitaciones"
DETAIL_URL = BASE + "/VerDetalle?folio={folio}"
STATE_TYPE = 1  # tipoId: 1 estatal
PAGE = 500
DETAIL_DAYS = 45
DETAIL_FIELDS = ("titulo", "unidad", "aclaraciones", "apertura", "apertura_economica", "fallo")
_FIELD = re.compile(r'<label class="control-label">(.*?)</label>\s*<div>(.*?)</div>', re.S)
_DETAIL_KEYS = {
    "descripción": "titulo",
    "dependencia solicitante": "unidad",
    "nombre de la convocante": "convocante",
    "junta de aclaraciones": "aclaraciones",
    "recepción de propuesta y apertura técnica": "apertura",
    "fallo técnico y apertura económica": "apertura_economica",
    "fecha fallo estatal": "fallo",
}
_DATES = {"aclaraciones", "apertura", "apertura_economica", "fallo"}
_FEDERAL = re.compile(r"^(LA|LO|IA|IO|AA|AO)-", re.I)


def _text(fragment: str) -> str:
    return clean(html.unescape(re.sub(r"<[^>]+>", " ", fragment))) or ""


def parse_list(payload: dict[str, Any]) -> list[dict[str, Any]]:
    data = (payload.get("Datos") or {}).get("Data") or []
    records = []
    for row in data:
        numero = clean(row.get("NumeroLicitacion"))
        if not numero or row.get("TipoProcedimientoId") != STATE_TYPE or _FEDERAL.match(numero):
            continue  # lo federal ya viene de ComprasMX
        descripcion = clean(row.get("Descripcion")) or numero
        caracter = clean(row.get("CaracterProcedimiento"))
        records.append(
            {
                "id": f"bc:{row['Id']}",
                "fuente": "baja_california",
                "fuente_id": str(row["Id"]),
                "numero": numero,
                "titulo": descripcion.removesuffix("...").strip(),
                "comprador": clean(row.get("Dependencia")) or clean(row.get("Ramo")),
                "entidad": "Baja California",
                "orden_gobierno": "GEM",
                "tipo_procedimiento": "Licitación pública estatal",
                "caracter": caracter.capitalize() if caracter else None,
                "estatus_fuente": clean(row.get("EstatusNombre")),
                "estatus": "abierta",  # el estatus del portal no es confiable: deciden las fechas
                "publicado": (row.get("FechaPublicacion") or "")[:10] or None,
                "url": DETAIL_URL.format(folio=quote(numero)),
            }
        )
    return records


def parse_detail(page: str) -> dict[str, Any]:
    """Descripción completa, dependencia solicitante y fechas. El contacto no se lee."""
    page = page.split("<h4>Contacto</h4>", 1)[0]
    out: dict[str, Any] = {}
    for label, value in _FIELD.findall(page):
        key = _DETAIL_KEYS.get(_text(label).rstrip(":").lower())
        if not key:
            continue
        text = _text(value)
        out[key] = from_dmy(text) if key in _DATES else text
    convocante = out.pop("convocante", None)
    if out.get("unidad") and out["unidad"] == convocante:
        out.pop("unidad")  # la propia Oficialía Mayor: no es otra unidad
    return {k: v for k, v in out.items() if v}


def fetch_year(client: PoliteClient, year: int) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for page in range(1, 11):
        params = {
            "take": PAGE,
            "skip": (page - 1) * PAGE,
            "page": page,
            "pageSize": PAGE,
            "anio": year,
            "tipoId": STATE_TYPE,
        }
        payload = client.get_ok(LIST_URL, params=params).json()
        if not payload.get("Exito", True):
            raise FetchError(f"Baja California: {payload.get('Mensaje') or 'búsqueda fallida'}")
        records += parse_list(payload)
        if page * PAGE >= int((payload.get("Datos") or {}).get("Total") or 0):
            break
    return records


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    """Diario: el año en curso (y el anterior en enero), una petición por año; carga inicial:
    desde 2025."""
    first = 2025 if backfill else (today - timedelta(days=31)).year
    records: list[dict[str, Any]] = []
    for year in range(first, today.year + 1):
        records += fetch_year(client, year)
    return records


def fetch_detail(client: PoliteClient, rec: dict[str, Any]) -> dict[str, Any]:
    return parse_detail(client.get_ok(rec["url"]).text)
