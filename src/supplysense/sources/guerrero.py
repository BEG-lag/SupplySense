"""Guerrero: CompraNet-Guerrero (compranet.guerrero.gob.mx/expedientespublicos.aspx).

Lista de expedientes (licitaciones e invitaciones) de dependencias, organismos y algunos
municipios desde 2019, con estatus oficial. Es una aplicación GeneXus que se lee con
postbacks completos, sin su AJAX cifrado: el GET trae la primera página de "Vigente" (lo más
nuevo primero); un POST con ``_EventName=EENTER.`` cambia el filtro de estatus y uno con
``EGRIDPAGING.`` y ``GRIDPAGING=NEXT`` pasa de página (10 filas). Cada POST devuelve el
``GXState`` de la respuesta anterior. Los datos van en el campo oculto ``GridContainerDataV``:
id, número, objeto, fecha de publicación, tipo, estatus, dependencia y unidad.

"Vigente" no siempre se actualiza (hay vigentes de 2019): el estatus se estima con la fecha de
publicación. No hay junta, apertura, fallo, ganador ni monto. Los números federales (LA-, LO-,
EA-, EO-) ya vienen de ComprasMX.
"""

from __future__ import annotations

import html
import json
import re
from datetime import date, datetime
from typing import Any

from ..http import PoliteClient
from ..text import clean

URL = "https://compranet.guerrero.gob.mx/expedientespublicos.aspx"
TYPES = {
    "1": "Licitación pública",
    "2": "Licitación pública internacional",
    "3": "Licitación pública",
    "4": "Invitación a cuando menos tres personas",
    "5": "Adjudicación directa",
}
STATUS = {
    "1": ("Vigente", "abierta"),
    "2": ("Por adjudicar", "en_evaluacion"),
    "3": ("Adjudicado", "adjudicada"),
    "4": ("Cancelado", "cancelada"),
    "5": ("Archivado", "concluida"),
}
# Páginas por estatus: cada día lo más reciente; en la carga inicial, más hacia atrás.
DAILY_PAGES = {"1": 3, "2": 2}
BACKFILL_PAGES = {"1": 30, "2": 12, "3": 20}
_FEDERAL = re.compile(r"^(LA|LO|IA|IO|AA|AO|EA|EO)-", re.I)


def hidden(page: str, name: str) -> Any:
    m = re.search(rf"name=\"{name}\" value='(.*?)'", page, re.S)
    return json.loads(html.unescape(m.group(1))) if m else None


def parse_page(page: str) -> list[dict[str, Any]]:
    state = hidden(page, "GXState") or {}
    names: dict[str, str] = {}
    for key, value in state.items():
        if "DEPENDENCIA" in key and key.endswith("_Values"):
            try:
                names.update({i: n.strip() for i, n in json.loads(value)["v"] if i != "0"})
            except (ValueError, KeyError, TypeError):
                continue
    records = []
    for row in hidden(page, "GridContainerDataV") or []:
        if len(row) < 8:
            continue
        exp_id, numero, objeto, fecha, tipo, est, dep, uc = (str(x).strip() for x in row[:8])
        numero = re.sub(r"\s+", "", numero)
        if not numero or _FEDERAL.match(numero):
            continue
        try:
            published = datetime.strptime(fecha, "%d/%m/%y %H:%M").isoformat(timespec="seconds")
        except ValueError:
            published = None
        source_status, status = STATUS.get(est, (None, "concluida"))
        records.append(
            {
                "id": f"gro:{exp_id}",
                "fuente": "guerrero",
                "fuente_id": exp_id,
                "numero": numero,
                "titulo": clean(objeto) or numero,
                "comprador": names.get(dep) or "Gobierno del Estado de Guerrero",
                "unidad": names.get(uc) if uc and uc != dep else None,
                "entidad": "Guerrero",
                "orden_gobierno": "Municipal"
                if re.search(r"municip|ayuntamiento|CAPAM", names.get(dep, ""), re.I)
                else "GEM",
                "tipo_procedimiento": TYPES.get(tipo),
                "tipo_contratacion": "Obra pública" if tipo == "3" else None,
                "estatus_fuente": source_status,
                "estatus": status,
                "publicado": published,
                "url": URL,
            }
        )
    return records


def _post(client: PoliteClient, page: str, status: str, event: str, extra: dict | None = None):
    state = hidden(page, "GXState") or {}
    state["_EventName"] = event
    data = {
        "vEXPEDIENTEPROCEDIMIENTOTIPO": "0",
        "vEXPEDIENTEPROCEDIMIENTOESTATUS": status,
        "vEXPEDIENTEDEPENDENCIAID": "0",
        "vEXPEDIENTEDEPENDENCIAUNIDADCOMPRADORAID": "0",
        "vEXPEDIENTEPROCEDIMIENTONUMERO": "",
        "GXState": json.dumps(state, ensure_ascii=False),
        **(extra or {}),
    }
    return client.post_ok(URL, data=data, headers={"Referer": URL}).text


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    records: dict[str, dict[str, Any]] = {}
    pages = BACKFILL_PAGES if backfill else DAILY_PAGES
    for status, count in pages.items():
        page = client.get_ok(URL).text
        if status != "1":
            page = _post(client, page, status, "EENTER.")
        for i in range(count):
            for rec in parse_page(page):
                records[rec["id"]] = rec
            state = hidden(page, "GXState") or {}
            if i == count - 1 or str(state.get("GRID_nEOF")) == "1":
                break
            page = _post(client, page, status, "EGRIDPAGING.", {"GRIDPAGING": "NEXT"})
    return list(records.values())
