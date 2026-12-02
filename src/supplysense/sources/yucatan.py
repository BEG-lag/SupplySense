"""Yucatán: Plataforma de Adquisiciones del gobierno estatal (adquisiciones.yucatan.gob.mx).

La aplicación (Angular) lee dos servicios JSON públicos, por POST sin sesión:

* ``/api/landing/listadoConvocatoriasGenv2``: las convocatorias en proceso, que el portal muestra
  hasta el fallo, con dependencia, objeto, número, tipo de recurso, medio y fecha de publicación,
  periodo de bases y fechas de junta, apertura y fallo (``dd/mm/aaaa``, sin hora).
* ``/api/landing/Obtnerlicitaciones``: todas las licitaciones de un año, sin fechas de los actos.

Lo que está en el año pero ya no en proceso se da por concluido (el portal lo quita al dar el
fallo). Una misma convocatoria puede salir dos veces (periódico y Diario Oficial): se queda la
primera publicación. Lo de recursos federales (``sTipoRecurso`` "Federal", números ``LA-``) se
descarta porque ya viene de ComprasMX. Las observaciones traen domicilios y teléfonos: no se
guardan. La liga es el Diario Oficial del Estado con la convocatoria.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

from ..dates import from_dmy, from_spanish
from ..http import PoliteClient
from ..text import clean, fold

API = "https://adquisiciones.yucatan.gob.mx/api/landing/"
CURRENT_URL = API + "listadoConvocatoriasGenv2"
YEAR_URL = API + "Obtnerlicitaciones"
PORTAL = "https://adquisiciones.yucatan.gob.mx/licitaciones"
_FEDERAL = re.compile(r"^(LA|LO|IA|IO|AA|AO)-", re.I)


def key(numero: str) -> str:
    """Clave estable del número ("CULTUR-LIC-SEGUROS-06/2026" → "CULTUR-LIC-SEGUROS-06-2026")."""
    return re.sub(r"[^A-Z0-9]+", "-", fold(numero).upper()).strip("-")


def _record(
    numero: str | None,
    dependencia: str | None,
    objeto: str | None,
    recurso: str | None,
    medio: str | None,
    link: str | None,
) -> dict[str, Any] | None:
    numero = clean(numero)
    if not numero or fold(recurso) == "federal" or _FEDERAL.match(numero):
        return None
    link = clean(link)
    return {
        "id": f"yuc:{key(numero)}",
        "fuente": "yucatan",
        "fuente_id": numero,
        "numero": numero,
        "titulo": clean(objeto) or numero,
        "comprador": clean(dependencia),
        "entidad": "Yucatán",
        "orden_gobierno": "GEM",
        "tipo_procedimiento": "Licitación pública",
        "publicado": from_spanish(medio),
        "url": link if link and "yucatan.gob.mx" in link else PORTAL,
    }


def parse_current(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Convocatorias en proceso, con fechas: el sitio decide con ellas si siguen abiertas."""
    records = []
    for row in payload.get("optConvocatorias") or []:
        rec = _record(
            row.get("sNumConvocatoria"),
            row.get("sDependenciaEntidad"),
            row.get("sConcepto"),
            row.get("sTipoRecurso"),
            row.get("sMedioFechaPubliacion"),
            row.get("sRutaConvocatoria"),
        )
        if not rec:
            continue
        rec["publicado"] = rec["publicado"] or from_dmy(row.get("dtFechaInicioBase"))
        rec.update(
            estatus_fuente="En proceso",
            estatus="abierta",
            registro=from_dmy(row.get("dtFechaFinalBase")),
            aclaraciones=from_dmy(row.get("dtFechaAclaraciones")),
            apertura=from_dmy(row.get("dtFechaApertura")),
            fallo=from_dmy(row.get("dtFechaFallo")),
        )
        records.append(rec)
    return records


def parse_year(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Licitaciones del año, sin fechas de los actos. Las repetidas se juntan."""
    records: dict[str, dict[str, Any]] = {}
    for row in payload.get("optLicitaciones") or []:
        rec = _record(
            row.get("cNUMERODECONVOCATORIA"),
            row.get("cDEPENDENCIA"),
            row.get("cMATERIA"),
            row.get("cTIPODERECURSO"),
            row.get("cMEDIOYFECHADEPUBLICACION"),
            row.get("cLINK"),
        )
        if not rec:
            continue
        prev = records.get(rec["id"])
        if prev:
            # Segunda publicación (Diario Oficial tras el periódico): fecha de la primera,
            # liga de la que tenga convocatoria.
            dates = [d for d in (prev["publicado"], rec["publicado"]) if d]
            prev["publicado"] = min(dates) if dates else None
            if prev["url"] == PORTAL:
                prev["url"] = rec["url"]
            continue
        records[rec["id"]] = rec
    return list(records.values())


def merge(current: list[dict[str, Any]], yearly: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Une las dos listas. Lo del año que ya no está en proceso se da por concluido, siempre que
    la lista en proceso haya llegado con algo (si vino vacía no se concluye nada)."""
    out = {r["id"]: r for r in yearly}
    for rec in out.values():
        rec["estatus"] = "concluida" if current else "abierta"
    for rec in current:
        prev = out.get(rec["id"], {})
        dates = [d for d in (rec["publicado"], prev.get("publicado")) if d]
        rec["publicado"] = min(dates) if dates else None
        out[rec["id"]] = {**prev, **{k: v for k, v in rec.items() if v is not None}}
    return list(out.values())


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    """En proceso y las del año en curso (y del anterior en enero): 2 peticiones al día. Carga
    inicial: también 2025."""
    body = {"ipiPagina": 1, "ipiNumResults": 100, "ipsEstatus": "ENP"}
    current = parse_current(client.post_ok(CURRENT_URL, json=body).json())
    first = 2025 if backfill else (today - timedelta(days=31)).year
    yearly: list[dict[str, Any]] = []
    for year in range(first, today.year + 1):
        payload = client.post_ok(YEAR_URL, json={"iAnio": year, "sNumConvocatoria": ""}).json()
        yearly += parse_year(payload)
    return merge(current, yearly)
