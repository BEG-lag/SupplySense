"""Sinaloa: CompraNet Sinaloa (compranet.sinaloa.gob.mx).

Una página por dependencia (unas 78: secretarías y organismos estatales, ayuntamientos y juntas
de agua), cada una con un JSON incrustado (``<script id="react-engine-props">``) que trae todo
su historial sin paginar:

* ``Licitaciones``: título con el número ("Licitación Pública Nacional No. GES 22/2026"),
  descripción y ``createdAt`` (alta en el portal: se toma como publicación).
* ``Archivos``: documentos por ``apartado``: 1 convocatoria, 2 junta, 3 apertura, 4 fallo,
  5 contrato, 6 testimonio. Se bajan de ``/uploads/files/{filename}``.

Los campos ``fechaApertura`` y ``fechaFallo`` solo repiten la fecha de consulta: no sirven. La
etapa sale de los archivos: con fallo o contrato, concluida; con acta de apertura, en
evaluación; si no, abierta solo mientras es reciente (el estatus lo estiman las fechas). La
página principal trae la lista de dependencias. Cada día se leen las de más movimiento y los
lunes todas: algunas páginas pesan varios MB (Obras Públicas, unos 18).
"""

from __future__ import annotations

import html
import json
import re
from datetime import date, datetime, timedelta
from typing import Any

from ..http import FetchError, PoliteClient
from ..text import clean

BASE = "https://compranet.sinaloa.gob.mx"
# Abierta sin acta de apertura solo si se dio de alta hace menos de esto [SUPUESTO].
OPEN_DAYS = 20
# Las de más movimiento (2025-2026), que se leen cada día; las demás, los lunes.
DAILY = (
    "instituto-sinaloense-de-la-infraestructura-fisica-educativa-isife",
    "secretaria-de-obras-publicas",
    "h-ayuntamiento-de-mazatlan",
    "h-ayuntamiento-de-culiacan",
    "h-ayuntamiento-de-ahome",
    "h-ayuntamiento-de-badiraguato",
    "junta-municipal-de-agua-potable-y-alcantarillado-de-culiacan-japac",
    "h-ayuntamiento-de-escuinapa",
    "junta-de-agua-potable-y-alcantarillado-del-municipio-de-ahome-japama",
    "h-ayuntamiento-de-sinaloa-municipio",
    "secretaria-de-administracion-y-finanzas-ges",
    "h-ayuntamiento-de-el-fuerte",
    "servicios-de-salud-de-sinaloa-sss-obra-publica",
    "servicios-de-salud-de-sinaloa-sss-adquisiciones",
    "h-ayuntamiento-de-angostura",
    "h-ayuntamiento-de-guasave",
)
_PROPS = re.compile(
    r'<script id="react-engine-props" type="application/json"\s*>(.*?)</script>', re.S
)
_NUMBER = re.compile(r"\b(?:No\.?|N[úu]m(?:ero|\.)?|N°)\s*(.+)$", re.I)
_FEDERAL = re.compile(r"^(LA|LO|IA|IO|AA|AO)-", re.I)
_MUNICIPAL = ("h-ayuntamiento", "junta-", "instituto-de-vivienda-del-municipio", "comun-")


def props(page: str) -> dict[str, Any]:
    m = _PROPS.search(page)
    if not m:
        raise ValueError("Sinaloa: la página no trae el JSON de datos")
    return json.loads(html.unescape(m.group(1)))


def _local_day(value: str | None) -> str | None:
    """``2026-12-01T03:10:00.000Z`` (UTC) → día en la Ciudad de México (UTC-6)."""
    if not value:
        return None
    try:
        when = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return (when - timedelta(hours=6)).date().isoformat()


# "ADJUDICACION DIRECTA", con erratas frecuentes ("ADJDUICACION", "AJUDICACION").
_DIRECT = re.compile(r"ADJUDICACI|ADJDUICACI|AJUDICACI|ADJUDICAC", re.I)
_CODE = re.compile(r"\b([A-Z][A-Z0-9]*(?:[-/][A-Z0-9]+)*-\d{4})\b")


def _kind(title: str) -> str | None:
    folded = title.lower()
    if _DIRECT.search(title):
        return "Adjudicación directa"
    if "invitaci" in folded:
        return "Invitación a cuando menos tres personas"
    if "licitaci" in folded or "concurso" in folded:
        return "Licitación pública"
    return None


def parse_page(data: dict[str, Any], slug: str, today: date) -> list[dict[str, Any]]:
    deps = data.get("Dependencias") or []
    if isinstance(deps, dict):  # en la página de una dependencia viene sola
        dependency = deps
    else:
        dependency = next((d for d in deps if isinstance(d, dict) and d.get("slug") == slug), {})
    buyer = clean(dependency.get("title")) or slug
    municipal = slug.startswith(_MUNICIPAL)
    files: dict[str, list[dict[str, Any]]] = {}
    for f in data.get("Archivos") or []:
        files.setdefault(f.get("licitacion"), []).append(f)
    records = []
    for lic in data.get("Licitaciones") or []:
        title = clean(lic.get("title")) or ""
        number = _NUMBER.search(title)
        codes = _CODE.findall(title)
        numero = (number.group(1) if number else (codes[-1] if codes else title)).strip(" .")
        if not numero or _FEDERAL.match(numero):
            continue
        docs = files.get(lic.get("_id"), [])
        apartados = {d.get("apartado") for d in docs}
        publicado = _local_day(lic.get("createdAt"))
        kind = _kind(title)
        if kind == "Adjudicación directa":
            # Sin concurso: no está abierta a propuestas aunque no tenga actas.
            estatus, fuente = "adjudicada", "Adjudicación directa"
        elif apartados & {4, 5}:
            estatus, fuente = "concluida", "Con acta de fallo o contrato"
        elif 3 in apartados:
            estatus, fuente = "en_evaluacion", "Con acta de apertura"
        elif publicado and (today - date.fromisoformat(publicado)).days <= OPEN_DAYS:
            estatus, fuente = "abierta", "Sin acta de apertura"
        else:
            estatus, fuente = "en_evaluacion", "Sin acta de apertura"
        convocatoria = next(
            (
                d
                for d in docs
                if d.get("apartado") == 1 and (d.get("archivo") or {}).get("filename")
            ),
            None,
        )
        url = (
            f"{BASE}/uploads/files/{convocatoria['archivo']['filename']}"
            if convocatoria
            else f"{BASE}/{slug}"
        )
        descripcion = clean(lic.get("descripcion"))
        records.append(
            {
                "id": f"sin:{lic.get('_id')}",
                "fuente": "sinaloa",
                "fuente_id": lic.get("_id"),
                "numero": numero,
                "titulo": (descripcion or title).rstrip(". ") or numero,
                "comprador": buyer,
                "entidad": "Sinaloa",
                "orden_gobierno": "Municipal" if municipal else "GEM",
                "tipo_procedimiento": kind,
                "estatus_fuente": fuente,
                "estatus": estatus,
                "publicado": publicado,
                "url": url,
            }
        )
    return records


def dependency_slugs(data: dict[str, Any]) -> list[str]:
    deps = data.get("Dependencias") or []
    slugs = [d["slug"] for d in deps if isinstance(d, dict) and d.get("slug")]
    return list(dict.fromkeys(slugs))  # sin repetidos, en el orden del portal


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    slugs = dependency_slugs(props(client.get_ok(BASE + "/").text))
    if not slugs:
        raise FetchError("Sinaloa: la página principal no trae dependencias")
    if not (backfill or today.weekday() == 0):
        slugs = [s for s in slugs if s in DAILY]
    records: dict[str, dict[str, Any]] = {}
    for slug in slugs:
        try:
            page = props(client.get_ok(f"{BASE}/{slug}").text)
        except (FetchError, ValueError):
            continue  # una dependencia que falla no detiene las demás
        records.update({r["id"]: r for r in parse_page(page, slug, today)})
    return list(records.values())
