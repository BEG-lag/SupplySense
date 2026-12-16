"""Quintana Roo: licitaciones de la Secretaría de Finanzas y Planeación (SEFIPLAN).

El sistema central de licitaciones consolidadas (consultagob.qroo.gob.mx) y el Periódico
Oficial no responden; el estado no tiene hoy otro canal legible [BRECHA DE DATO]. La página de
licitaciones de SEFIPLAN (sefiplan.qroo.gob.mx/site/Licitacionesfp) sí responde: una tabla HTML
con número, descripción, fecha límite de registro y costo de la convocatoria, de 2019 a marzo
de 2024. Se lee cada día por si vuelve a publicar. Lo que el estado licita con ley federal
llega por ComprasMX y el DOF.
"""

from __future__ import annotations

import html
import re
from datetime import date
from typing import Any

from ..http import PoliteClient
from ..text import clean

URL = "https://sefiplan.qroo.gob.mx/site/Licitacionesfp"
BUYER = "Secretaría de Finanzas y Planeación del Estado de Quintana Roo"
_ROW = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S)
_CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.S)


def _text(fragment: str) -> str:
    return clean(html.unescape(re.sub(r"<[^>]+>", " ", fragment))) or ""


def parse_page(page: str, today: date) -> list[dict[str, Any]]:
    records = []
    for row in _ROW.findall(page):
        cells = [_text(c) for c in _CELL.findall(row)]
        if len(cells) < 3 or not re.search(r"\d{4}", cells[0]):
            continue
        numero, titulo, limite = cells[0], cells[1], cells[2]
        limite = limite if re.match(r"^\d{4}-\d{2}-\d{2}$", limite) else None
        open_now = bool(limite and limite >= today.isoformat())
        records.append(
            {
                "id": f"qroo:{numero}",
                "fuente": "quintana_roo",
                "fuente_id": numero,
                "numero": numero,
                "titulo": titulo or numero,
                "descripcion": f"Costo de la convocatoria: ${cells[3]}" if len(cells) > 3 else None,
                "comprador": BUYER,
                "entidad": "Quintana Roo",
                "orden_gobierno": "GEM",
                "tipo_procedimiento": "Licitación pública",
                "estatus_fuente": None,
                "estatus": "abierta" if open_now else "concluida",
                "registro": limite,
                "url": URL,
            }
        )
    return records


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    return parse_page(client.get_ok(URL).text, today)
