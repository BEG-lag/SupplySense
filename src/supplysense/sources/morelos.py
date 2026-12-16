"""Morelos: portal de compras de la Secretaría de Administración y Finanzas.

Sitio: compras.morelos.gob.mx. ``/procedimientos?tipo=LPN&year=AAAA`` (licitaciones públicas) y
``tipo=ITP`` (invitaciones) traen en HTML cada procedimiento del año con número, descripción
("Licitación Pública", raya y objeto; o "Invitación · dependencia", raya y objeto), fecha de
emisión (solo invitaciones) y sus documentos: convocatoria, bases, actas de junta, apertura,
diferimiento y fallo. Las fechas de junta y apertura solo están en los PDF, que son escaneos:
no se leen.

``tipo=ADB`` y ``tipo=ADS`` son adjudicaciones directas de bienes y servicios, con dependencia y
objeto: entran como adjudicadas (sin ganador ni monto, que solo están en el PDF del pedido).

La etapa sale de las actas publicadas: con acta de fallo, concluida; con acta de apertura y sin
fallo, en evaluación; si no, abierta. No dice si el fallo adjudicó o declaró desierto. Los
números ``LA-``/``IA-`` son federales y ya vienen de ComprasMX. Lo anterior a 2026 está en otro
sitio (h-compras.morelos.gob.mx) que no se lee.
"""

from __future__ import annotations

import html
import re
from datetime import date
from typing import Any

from ..dates import from_dmy, recent_years
from ..http import PoliteClient
from ..text import clean

BASE = "https://compras.morelos.gob.mx"
TYPES = {
    "LPN": "Licitación pública",
    "ITP": "Invitación a cuando menos tres personas",
    "ADB": "Adjudicación directa",
    "ADS": "Adjudicación directa",
}
# Adjudicaciones directas de bienes (ADB) y servicios (ADS): ya están asignadas, no son
# convocatorias abiertas. Traen autorización y pedido en PDF, sin ganador ni monto en HTML.
DIRECT = {"ADB", "ADS"}
BUYER = "Secretaría de Administración y Finanzas del Estado de Morelos"
_GROUP = re.compile(
    r'<div class="licitacion-group">(.*?)(?=<div class="licitacion-group">|$)', re.S
)
_NUM = re.compile(r'<span class="group-num">(.*?)</span>', re.S)
_DESC = re.compile(r'<span class="group-desc">(.*?)</span>', re.S)
_EMISION = re.compile(r'<span class="group-emision"[^>]*>(.*?)</span>', re.S)
_DOC = re.compile(r'<span class="paaas-file-type">(.*?)</span>.*?data-download="([^"]+)"', re.S)
_FEDERAL = re.compile(r"^(LA|LO|IA|IO|AA|AO)-", re.I)
# "LICITACIÓN PÚBLICA NACIONAL, A PLAZOS REDUCIDOS, REFERENTE A LA …" / "referente a la …"
_PREFIX = re.compile(
    r"^(?:LICITACI[ÓO]N P[ÚU]BLICA \w+,?\s*)?(?:A PLAZOS REDUCIDOS,?\s*)?"
    r"(?:REFERENTE\s+A\s+)(?:(?:LA|EL|LOS|LAS)\s+)?",
    re.I,
)


def _title(value: str) -> str:
    short = _PREFIX.sub("", value).strip()
    return short[:1].upper() + short[1:] if short else value


def _text(fragment: str) -> str:
    return clean(html.unescape(re.sub(r"<[^>]+>", " ", fragment))) or ""


def stage(doc_types: list[str]) -> str:
    kinds = " | ".join(t.lower() for t in doc_types)
    if "fallo" in kinds:
        return "concluida"
    if "apertura" in kinds:
        return "en_evaluacion"
    return "abierta"


def parse_page(page: str, tipo: str) -> list[dict[str, Any]]:
    records = []
    for group in _GROUP.findall(page):
        num = _NUM.search(group)
        numero = _text(num.group(1)) if num else ""
        if not numero or _FEDERAL.match(numero):
            continue
        desc_match = _DESC.search(group)
        desc = _text(desc_match.group(1)) if desc_match else ""
        # "Invitación · DEPENDENCIA", raya larga y objeto; o "Licitación Pública", raya y objeto.
        head, _, titulo = desc.partition(" \u2014 ")
        dependencia = head.split("·", 1)[1].strip() if "·" in head else None
        emision = _EMISION.search(group)
        docs = [(_text(kind), url) for kind, url in _DOC.findall(group)]
        convocatoria = next((u for k, u in docs if k.lower().startswith("convocatoria")), None)
        bases = next((u for k, u in docs if k.lower().startswith("bases")), None)
        direct = tipo in DIRECT
        estatus = "adjudicada" if direct else stage([k for k, _ in docs])
        if direct:
            convocatoria = next((u for k, u in docs if k.lower().startswith("pedido")), None)
        records.append(
            {
                "id": f"mor:{numero}",
                "fuente": "morelos",
                "fuente_id": numero,
                "numero": numero,
                "titulo": _title((titulo or desc or numero).strip()),
                "comprador": dependencia or BUYER,
                "unidad": None,
                "entidad": "Morelos",
                "orden_gobierno": "GEM",
                "tipo_procedimiento": TYPES.get(tipo),
                "estatus_fuente": {
                    "adjudicada": "Adjudicación directa",
                    "concluida": "Con acta de fallo",
                    "en_evaluacion": "Con acta de apertura",
                    "abierta": "Sin acta de apertura",
                }[estatus],
                "estatus": estatus,
                "publicado": from_dmy(_text(emision.group(1))) if emision else None,
                "url": convocatoria or bases or f"{BASE}/procedimientos?tipo={tipo}",
            }
        )
    return records


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    records: dict[str, dict[str, Any]] = {}
    for year in recent_years(today):
        for tipo in TYPES:
            page = client.get_ok(
                f"{BASE}/procedimientos", params={"tipo": tipo, "year": year, "per_page": 100}
            ).text
            records.update({r["id"]: r for r in parse_page(page, tipo)})
    return list(records.values())


# El portal acepta per_page hasta 100 (con 500 regresa 20 y pagina); un año trae unas 40.
