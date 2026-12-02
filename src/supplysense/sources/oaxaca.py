"""Oaxaca: licitaciones de la Secretaría de Administración (compras de todas las dependencias) y de
la Secretaría de Infraestructuras (SINFRA, obra pública), en www.oaxaca.gob.mx.

Las dos páginas usan la misma tabla (WordPress con TablePress): fecha, número, título y documentos
con su fecha ("BASES [2026-12-02]"). El año en curso viene completo en una página; los anteriores en
``historial-de-licitaciones-AAAA`` y ``licitaciones-publicas-anos-anteriores``. El título termina en
"SOLICITADO POR <dependencia>". No hay estatus: con acta de fallo se da por concluida, con acta de
apertura queda en evaluación y, si no, abierta hasta que pase su plazo. Las bases traen las fechas
de cada acto, pero aún no se leen.
"""

from __future__ import annotations

import contextlib
import html
import re
from datetime import date
from typing import Any

from ..http import FetchError, PoliteClient
from ..text import clean, title_name

PAGES = {
    "sa": "https://www.oaxaca.gob.mx/administracion/licitaciones/",
    "sinfra": "https://www.oaxaca.gob.mx/sinfra/licitaciones-publicas/",
}
HISTORY = "https://www.oaxaca.gob.mx/administracion/historial-de-licitaciones-{year}/"
_ROW = re.compile(r'<tr class="row-\d+[^"]*">(.*?)</tr>', re.S)
_TD = re.compile(r'<td class="column-(\d)">(.*?)</td>', re.S)
_A = re.compile(r'href="([^"]+)"[^>]*>([^<]+)</a>')
_DOC = re.compile(r"(.*?)\s*\[(\d{4}-\d\d-\d\d)\]")
_SOLICITA = re.compile(r",?\s*SOLICITAD[OA]S? POR (?:LA |EL |LOS |LAS )?(.+?)\.?\s*$", re.I)
_TYPES = {
    "LPE": "Licitación pública estatal",
    "LPN": "Licitación pública nacional",
    "LPI": "Licitación pública internacional",
    "IAE": "Invitación a cuando menos tres",
}


def _text(fragment: str) -> str:
    return clean(html.unescape(re.sub(r"<[^>]+>", " ", fragment))) or ""


def parse_table(page: str, kind: str) -> list[dict[str, Any]]:
    start, end = page.find("<tbody"), page.find("</tbody>")
    body = page[start:end] if start >= 0 else ""
    records = []
    for row in _ROW.findall(body):
        cells = dict(_TD.findall(row))
        numero = _text(cells.get("2", ""))
        titulo = _text(cells.get("3", ""))
        if not numero or not titulo:
            continue
        docs = []
        for href, label in _A.findall(re.sub(r"<!--.*?-->", "", cells.get("4", ""), flags=re.S)):
            m = _DOC.match(html.unescape(label).strip())
            docs.append(((m.group(1) if m else label).strip().upper(), href))
        kinds = " ".join(k for k, _ in docs)
        if "FALLO" in kinds:
            estatus = "concluida"
        elif "APERTURA" in kinds:
            estatus = "en_evaluacion"
        elif "CANCEL" in kinds:
            estatus = "cancelada"
        else:
            estatus = "abierta"
        comprador = None
        m = _SOLICITA.search(titulo)
        if m:
            comprador = title_name(clean(m.group(1)))
            titulo = clean(titulo[: m.start()].rstrip(" ,.")) or titulo
        if kind == "sinfra":
            comprador = comprador or "Secretaría de Infraestructuras"
        prefix = re.match(r"[A-Z]{3}", numero)
        link = next((u for k, u in docs if k.startswith("BASES")), None) or next(
            (u for k, u in docs if k.startswith("CONVOCATORIA")), None
        )
        published = (_text(cells.get("1", "")) or "")[:10]
        records.append(
            {
                "id": f"oax:{re.sub(r'[^A-Z0-9]+', '-', numero.upper()).strip('-')}",
                "fuente": "oaxaca",
                "fuente_id": numero,
                "numero": numero,
                "titulo": titulo,
                "comprador": comprador or "Secretaría de Administración",
                "entidad": "Oaxaca",
                "orden_gobierno": "GEM",
                "tipo_procedimiento": _TYPES.get(prefix.group(0)) if prefix else None,
                "tipo_contratacion": "Obra pública" if kind == "sinfra" else None,
                "estatus": estatus,
                "publicado": published if re.fullmatch(r"\d{4}-\d\d-\d\d", published) else None,
                "url": link or PAGES[kind],
            }
        )
    return records


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for kind, url in PAGES.items():
        records += parse_table(client.get_ok(url).text, kind)
    if backfill:
        with contextlib.suppress(FetchError):
            records += parse_table(client.get_ok(HISTORY.format(year=today.year - 1)).text, "sa")
    return records
