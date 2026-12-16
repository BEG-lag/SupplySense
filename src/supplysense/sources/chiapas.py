"""Chiapas: Oficialía Mayor (adquisiciones) y Secretaría de Infraestructura (obra pública).

* Oficialía Mayor, ``oficialiamayor.chiapas.gob.mx/Home/VistaConvocatorias``: tabla HTML de
  convocatorias vigentes (``TipoConvocatoria=1``) y en seguimiento (``=2``, por año desde 2021
  con ``Anios``). Trae número (``LR/070/2026`` licitación restringida, ``LCPE/006/2026``
  licitación pública estatal), fechas de inicio y vencimiento y la partida presupuestal; el
  objeto preciso está en las bases (PDF). La liga es la página de detalle con los documentos.
* SEINFRA, ``www.seinfra.chiapas.gob.mx/ObrasLicitaciones/publicaciones/``: dos POST que
  regresan JSON. ``js_php_licitacion_busqueda.php`` da los números de licitación pública
  estatal del año y ``js_php_licitacion.php`` el detalle de cada uno: objeto, visita, junta,
  apertura, plazo e inicio y fin de la obra, y los documentos. Cada día se lee el detalle de
  las más recientes; en la carga inicial, de todas.

No hay ganador ni monto fuera de los PDF. Las vigentes de Oficialía Mayor son abiertas y las de
seguimiento, en evaluación; en SEINFRA el estatus lo estiman las fechas.
"""

from __future__ import annotations

import html
import re
from datetime import date
from typing import Any

from ..dates import recent_years
from ..http import FetchError, PoliteClient
from ..text import clean

OM = "https://oficialiamayor.chiapas.gob.mx"
SI = "https://www.seinfra.chiapas.gob.mx/ObrasLicitaciones/publicaciones/"
FIRST_YEAR = 2021
DAILY_DETAILS = 15
MONTHS = {
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6, "jul": 7, "ago": 8,
    "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dic": 12,
}  # fmt: skip
OM_BUYER = "Oficialía Mayor del Estado de Chiapas"
SI_BUYER = "Secretaría de Infraestructura del Estado de Chiapas"
_ROW = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S)
_CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.S)
_HREF = re.compile(r'href="([^"]*DetallesConvocatoria[^"]*)"')
_OPTION = re.compile(r"value='([^']+)'")
_DMY_SHORT = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{2,4})(?:\s+(\d{1,2}):(\d{2}))?")


def _text(fragment: str) -> str:
    return clean(html.unescape(re.sub(r"<[^>]+>", " ", fragment))) or ""


def _spanish_day(value: str) -> str | None:
    """``06 nov. 2026`` → ``2026-11-06``."""
    m = re.match(r"(\d{1,2})\s+([a-z]+)\.?\s+(\d{4})", value.strip().lower())
    month = MONTHS.get(m.group(2)) if m else None
    if not m or not month:
        return None
    try:
        return date(int(m.group(3)), month, int(m.group(1))).isoformat()
    except ValueError:
        return None


def _when(value: str | None) -> str | None:
    """``22/04/26 10:00 HRS`` → ``2026-04-22T10:00:00``."""
    m = _DMY_SHORT.search(value or "")
    if not m:
        return None
    day, month, year, hour, minute = m.groups()
    year_n = int(year) + (2000 if len(year) == 2 else 0)
    try:
        when = date(year_n, int(month), int(day)).isoformat()
    except ValueError:
        return None
    return f"{when}T{int(hour):02d}:{minute}:00" if hour else when


def _partida(value: str) -> str:
    """``27201 - Prendas de Protección Personal`` → ``Prendas de protección personal``."""
    name = re.sub(r"^\d+\s*-\s*", "", value).strip()
    return name[:1].upper() + name[1:].lower() if name else value


def parse_om(page: str, vigentes: bool) -> list[dict[str, Any]]:
    records = []
    for row in _ROW.findall(page):
        cells = [_text(c) for c in _CELL.findall(row)]
        if len(cells) < 4 or not re.match(r"^[A-Z]+/\d+/\d{4}$", cells[0]):
            continue
        numero = cells[0]
        link = _HREF.search(row)
        tipo = "Licitación pública" if numero.startswith("LCP") else "Licitación restringida"
        records.append(
            {
                "id": f"chis:{numero}",
                "fuente": "chiapas",
                "fuente_id": numero,
                "numero": numero,
                "titulo": _partida(cells[3]),
                "descripcion": f"Partida {cells[3]}",
                "comprador": OM_BUYER,
                "entidad": "Chiapas",
                "orden_gobierno": "GEM",
                "tipo_procedimiento": tipo,
                "estatus_fuente": "Vigente" if vigentes else "Seguimiento",
                "estatus": "abierta" if vigentes else "en_evaluacion",
                "publicado": _spanish_day(cells[1]),
                "registro": _spanish_day(cells[2]),
                "url": OM + html.unescape(link.group(1)) if link else OM,
            }
        )
    return records


def parse_si(detail: dict[str, Any], today: date) -> dict[str, Any] | None:
    info = (detail.get("info") or [None])[0]
    if not isinstance(info, dict) or not info.get("idLicitacion"):
        return None
    numero = clean(info["idLicitacion"]) or ""
    apertura = _when(info.get("apertura_propuesta"))
    docs = detail.get("documentos") or []
    convocatoria = next(
        (d.get("ruta") for d in docs if "convo" in (d.get("ruta") or "").lower()), None
    )
    fallo = any("fallo" in (d.get("ruta") or d.get("documento") or "").lower() for d in docs)
    if fallo:
        estatus = "concluida"
    elif apertura and apertura[:10] < today.isoformat():
        estatus = "en_evaluacion"
    else:
        estatus = "abierta"
    return {
        "id": f"chis:{numero}",
        "fuente": "chiapas",
        "fuente_id": numero,
        "numero": numero,
        "titulo": clean(info.get("descripcionLicitacion")) or numero,
        "comprador": SI_BUYER,
        "entidad": "Chiapas",
        "orden_gobierno": "GEM",
        "tipo_procedimiento": "Licitación pública",
        "tipo_contratacion": "Obra pública",
        "estatus_fuente": "Con acta de fallo" if fallo else None,
        "estatus": estatus,
        "aclaraciones": _when(info.get("junta_aclaraciones")),
        "apertura": apertura,
        "url": SI + convocatoria.replace("\\", "/") if convocatoria else SI,
    }


def _si_numbers(client: PoliteClient, year: int) -> list[str]:
    payload = client.post_ok(
        SI + "js_php_licitacion_busqueda.php",
        data={"valorSelect": "ESTATAL", "valor1": str(year), "valor2": "Licitación Publica"},
    ).json()
    numbers = [n for n in _OPTION.findall(payload.get("html") or "") if re.search(r"\d{4}$", n)]

    def order(n: str) -> int:
        m = re.search(r"-E(\d+)-", n)
        return int(m.group(1)) if m else 0

    return sorted(set(numbers), key=order)


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    records: dict[str, dict[str, Any]] = {}
    years = range(FIRST_YEAR, today.year + 1) if backfill else recent_years(today)
    for year in years:
        page = client.get_ok(
            f"{OM}/Home/VistaConvocatorias", params={"TipoConvocatoria": 2, "Anios": year}
        ).text
        records.update({r["id"]: r for r in parse_om(page, vigentes=False)})
    vigentes = client.get_ok(f"{OM}/Home/VistaConvocatorias", params={"TipoConvocatoria": 1})
    records.update({r["id"]: r for r in parse_om(vigentes.text, vigentes=True)})
    si_years = (today.year - 1, today.year) if backfill else recent_years(today)
    for year in si_years:
        numbers = _si_numbers(client, year)
        for numero in numbers if backfill else numbers[-DAILY_DETAILS:]:
            try:
                detail = client.post_ok(
                    SI + "js_php_licitacion.php", data={"valorSelect": numero}
                ).json()
            except (FetchError, ValueError):
                continue
            rec = parse_si(detail, today)
            if rec:
                records[rec["id"]] = rec
    return list(records.values())
