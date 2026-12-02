"""Michoacán: CompraMich, procedimientos del Comité de Adquisiciones del Poder Ejecutivo (CADPE)
en sip.cadpe.michoacan.gob.mx.

``/api/compramich/procedures/list`` responde JSON a un POST sin sesión, 20 por página como
máximo y del más reciente al más antiguo (por id): año, tipo, número, dependencia, descripción y
si la venta de bases está abierta (``bases`` = ``"true"``). Con ``filters.year`` se acota a un año;
sin filtro salen todos los años en el mismo orden.

No hay fechas de publicación ni de los actos: los documentos son ligas firmadas que caducan y
PDF escaneados, así que no se leen. Con venta de bases abierta, el procedimiento está abierto
(dato oficial); si no, queda en evaluación y el sitio decide por antigüedad. Los tipos con
nomenclatura federal (licitación o invitación "Nacional"/"Internacional", con recursos federales)
se descartan porque ya vienen de ComprasMX.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from ..http import FetchError, PoliteClient
from ..text import clean, fold

API_URL = "https://sip.cadpe.michoacan.gob.mx/api/compramich/procedures/list"
PORTAL = "https://sip.cadpe.michoacan.gob.mx/CADPE/#/procedimientos"
SIZE = 20  # el servicio rechaza páginas más grandes
DAILY_PAGES = 3
MAX_PAGES = 30
FEDERAL_TYPES = {
    "licitacion publica nacional",
    "licitacion publica internacional",
    "invitacion nacional electronica",
    "invitacion internacional electronica",
}
_FEDERAL_NUMBER = re.compile(r"-(LPN|LPI|INE|IIE)-", re.I)
# "Nº CADPE-EM-CP-004/2026-2ª (CADPE-EM-CP-001/2026) PRODUCTOS…": segunda convocatoria.
_REPEAT = re.compile(r"^(?:N[º°]|No\.)\s*[A-Z0-9-]+/\d{4}\S*\s*(?:\([^)]*\))?\s*", re.I)


def _flat(row: dict[str, Any]) -> dict[str, Any]:
    return {f.get("key"): f.get("value") for f in row.get("fields") or []} | {"id": row["id"]}


def parse_page(payload: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
    """Registros de una página y el total de páginas."""
    if not payload.get("success"):
        raise FetchError(f"Michoacán: {payload.get('error') or 'respuesta sin éxito'}")
    data = payload.get("data") or {}
    records = []
    for row in map(_flat, data.get("data") or []):
        numero = clean(row.get("number_procedure"))
        tipo = clean(row.get("type_procedure"))
        if not numero or fold(tipo) in FEDERAL_TYPES or _FEDERAL_NUMBER.search(numero):
            continue
        descripcion = clean(row.get("description")) or ""
        open_sale = str(row.get("bases")).lower() == "true"
        rec = {
            "id": f"mich:{row['id']}",
            "fuente": "michoacan",
            "fuente_id": int(row["id"]),
            "numero": numero,
            "titulo": clean(_REPEAT.sub("", descripcion)) or descripcion or numero,
            "comprador": clean(row.get("dependency")),
            "entidad": "Michoacán",
            "orden_gobierno": "GEM",
            "tipo_procedimiento": tipo,
            "estatus_fuente": "Venta de bases abierta" if open_sale else None,
            # Sin bases a la venta no se sabe si ya hubo fallo: el sitio decide por antigüedad.
            "estatus": "abierta" if open_sale else "en_evaluacion",
            "url": PORTAL,  # las ligas a los PDF caducan
        }
        if open_sale:
            rec["estatus_oficial"] = True
        records.append(rec)
    return records, int(data.get("total_pages") or 0)


def fetch_pages(client: PoliteClient, pages: int, year: int | None = None) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for page in range(1, pages + 1):
        body = {"size": SIZE, "page": page, "filters": {"year": str(year)} if year else {}}
        found, total = parse_page(client.post_ok(API_URL, json=body).json())
        records += found
        if page >= total:
            break
    return records


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    """Diario: las 3 páginas más recientes de todos los años (60 procedimientos, 3 peticiones);
    carga inicial: 2025 y el año en curso completos (unas 25 peticiones)."""
    if not backfill:
        return fetch_pages(client, DAILY_PAGES)
    records: dict[str, dict[str, Any]] = {}
    for year in range(2025, today.year + 1):
        for rec in fetch_pages(client, MAX_PAGES, year):
            records[rec["id"]] = rec
    return list(records.values())
