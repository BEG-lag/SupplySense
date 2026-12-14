"""Sonora: CompraNet Sonora v2 (compranetv2.sonora.gob.mx) del gobierno estatal.

El portal es una aplicación Angular; su API pública está en otro host,
``compranetv2_2.sonora.gob.mx``, sin token:

* Lista: POST ``/api/proveedores/obtenerProcedimientos`` con todos los filtros en null y
  ``pageSize`` 5000. Trae cada procedimiento desde abril de 2024: número, objeto, tipo,
  unidad responsable y compradora, estatus oficial (Vigente, Seguimiento, Adjudicada, Desierta,
  Cancelada) y fecha de publicación. Las adjudicaciones directas no traen fecha.
* Detalle: POST ``/api/proveedores/detalleProcedimiento`` con el id. Agrega límite de
  inscripción, junta, apertura y fallo (y las fechas nuevas si se movieron). Pesa de 1 a 3 MB
  porque trae la convocatoria y las bases en base64, así que solo se pide para lo vigente o en
  seguimiento, una vez por procedimiento.

El nombre del host lleva guion bajo y OpenSSL no acepta ahí el certificado comodín
``*.sonora.gob.mx``: el cliente verifica la cadena igual que siempre y compara el nombre con su
propia regla (``http.UNDERSCORE_HOSTS``). El ganador y el monto solo están en actas escaneadas:
no se leen. El segundo bloque del número dice el orden de gobierno (9 estatal, 8 municipal);
los de la "Unidad de Prueba" (bloque 1) se descartan.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from ..dates import from_local
from ..http import PoliteClient
from ..text import clean

API = "https://compranetv2_2.sonora.gob.mx/api/proveedores"
PORTAL = "https://compranetv2.sonora.gob.mx/inicio/portal-licitaciones"
PAGE_SIZE = 5000
DETAIL_DAYS = 30
OPEN = {"abierta", "en_evaluacion"}
STATUS = {
    "vigente": "abierta",
    "seguimiento": "en_evaluacion",
    "adjudicada": "adjudicada",
    "desierta": "desierta",
    "cancelada": "cancelada",
}
TYPES = {
    "LP": "Licitación pública",
    "LS": "Licitación simplificada",
    "AD": "Adjudicación directa",
}
ORDER = {"9": "GEM", "8": "Municipal"}
_NUMBER = re.compile(r"^([A-Z]{2})[A-Z]*-(\d)\d*-")


def _filters(page: int) -> dict[str, Any]:
    return {
        "unidad_responsable": None,
        "concepto_contratacion": None,
        "no_licitacion": None,
        "tipo_licitacion": None,
        "tipo_procedimiento": None,
        "estatus_procedimiento": None,
        "fecha_inicial": None,
        "fecha_final": None,
        "page": str(page),
        "pageSize": str(PAGE_SIZE),
    }


def _rows(payload: Any) -> list[dict[str, Any]]:
    """La lista viene en ``datos`` (directa o dentro del paginador)."""
    datos = payload.get("datos") if isinstance(payload, dict) else None
    if isinstance(datos, list):
        return datos
    if isinstance(datos, dict) and isinstance(datos.get("data"), list):
        return datos["data"]
    return []


def _total(payload: Any) -> int:
    datos = payload.get("datos") if isinstance(payload, dict) else None
    total = datos.get("total") if isinstance(datos, dict) else None
    return int(total) if isinstance(total, int | str) and str(total).isdigit() else 0


def _day(value: str | None) -> str | None:
    """Fecha con hora; una hora 00:00 quiere decir que solo se publicó el día."""
    when = from_local(value)
    return when[:10] if when and when.endswith("T00:00:00") else when


def _contracting(name: str | None) -> str | None:
    if name and "obra" in name.lower():
        return "Obra pública"
    return name


def parse_row(row: dict[str, Any]) -> dict[str, Any] | None:
    numero = clean(row.get("numero_procedimiento"))
    n = row.get("id_procedimiento_administrativo")
    if not numero or not isinstance(n, int):
        return None
    shape = _NUMBER.match(numero.upper())
    order = shape.group(2) if shape else None
    responsable = clean(row.get("nombre_unidad_responsable"))
    if order == "1" or "prueba" in (responsable or "").lower():
        return None
    raw = clean(row.get("nombre_estatus_procedimiento"))
    titulo = clean(row.get("descripcion_concepto_contratacion"))
    unidad = clean(row.get("nombre_unidad_compradora"))
    return {
        "id": f"son:{n}",
        "fuente": "sonora",
        "fuente_id": n,
        "numero": numero,
        "titulo": titulo or numero,
        "comprador": responsable or unidad,
        "unidad": unidad if responsable else None,
        "entidad": "Sonora",
        "orden_gobierno": ORDER.get(order or "", "GEM"),
        "tipo_procedimiento": TYPES.get(shape.group(1)) if shape else None,
        "tipo_contratacion": _contracting(clean(row.get("nombre_procedimiento"))),
        "caracter": clean(row.get("nombre_caracter_licitacion")),
        "forma": clean(row.get("nombre_modalidad")),
        "estatus_fuente": raw,
        "estatus": STATUS.get((raw or "").lower(), "concluida"),
        "publicado": _day(row.get("fecha_publicacion")),
        "url": PORTAL,
    }


def parse_list(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    records: dict[str, dict[str, Any]] = {}
    for row in rows:
        rec = parse_row(row)
        if rec:
            records[rec["id"]] = rec
    return list(records.values())


def parse_detail(payload: dict[str, Any]) -> dict[str, Any]:
    datos = payload.get("datos") if isinstance(payload, dict) else None
    proc = datos.get("procedimiento") if isinstance(datos, dict) else None
    if not isinstance(proc, dict):
        return {}

    def when(field: str) -> str | None:
        return _day(proc.get(f"{field}_nueva")) or _day(proc.get(field))

    return {
        "registro": when("fecha_limite_inscripcion"),
        "aclaraciones": when("fecha_junta_aclaraciones"),
        "apertura": when("fecha_apertura"),
        "fallo": _day(proc.get("fecha_fallo")),
    }


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    page = 1
    while True:
        payload = client.post_ok(f"{API}/obtenerProcedimientos", json=_filters(page)).json()
        batch = _rows(payload)
        rows += batch
        total = _total(payload)
        if len(batch) < PAGE_SIZE or (total and len(rows) >= total) or page >= 10:
            break
        page += 1
    return parse_list(rows)


def fetch_detail(client: PoliteClient, rec: dict[str, Any]) -> dict[str, Any]:
    """Solo lo vigente o en seguimiento: lo cerrado ya trae su estatus oficial."""
    if rec.get("estatus") not in OPEN:
        return {}
    payload = client.post_ok(
        f"{API}/detalleProcedimiento", json={"id_procedimiento_administrativo": rec["fuente_id"]}
    ).json()
    return parse_detail(payload)
