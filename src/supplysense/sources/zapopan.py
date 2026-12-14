"""Zapopan: Portal de Proveedores del Gobierno Municipal (pagos.zapopan.gob.mx/PortalProveedores).

Dos listados en JSON, los mismos que llenan las tablas del portal:

* ``/Inicio/listLicitaciones``: licitaciones públicas activas.
* ``/Inicio/listFallos?fecha_inicio=…&fecha_fin=…``: el histórico desde 2017 (unas 800 al año).

Cada fila trae número de requisición (``202601750-00``), convocatoria y ronda (``933 -1``), la
partida del gasto como descripción (el objeto preciso está en las bases, en PDF), fecha de
publicación, fecha de cierre y ligas a las bases y a la junta de aclaraciones. No trae ganador ni
monto. La fecha de cierre se toma como la presentación de propuestas: el estatus lo estiman las
fechas. El portal muestra correos de servidores públicos: no se leen.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

from ..dates import from_local
from ..http import PoliteClient
from ..text import clean

BASE = "https://pagos.zapopan.gob.mx/PortalProveedores/Inicio"
FIRST_DAY = date(2017, 1, 1)
# Cada día se relee lo que cerró en este periodo, para pasarlo de abierta a en evaluación.
WINDOW_DAYS = 180
BUYER = "Gobierno Municipal de Zapopan"
_LINK = re.compile(r"href='([^']+)'[^>]*>\s*([^<]+?)\s*</a>")


def _when(value: Any) -> str | None:
    """``2026-12-08T12:42:48.793`` (con milisegundos) → ``2026-12-08T12:42:48``."""
    return from_local(str(value).split(".", 1)[0].replace("T", " ")) if value else None


def _bases(actions: str | None) -> str | None:
    """Liga a las bases sin el ``?v=`` aleatorio (cambia en cada consulta)."""
    links = _LINK.findall(actions or "")
    url = next((u for u, label in links if "BASES" in label.upper()), None)
    if not url and links:
        url = links[0][0]
    return url.replace("\\", "/").split("?", 1)[0] if url else None


def parse_row(row: dict[str, Any], today: date, active: bool) -> dict[str, Any] | None:
    numero = clean(row.get("numero"))
    if not numero:
        return None
    publicado = _when(row.get("fechaPub"))
    cierre = _when(row.get("fechaCierre"))
    open_now = active or bool(cierre and cierre[:10] >= today.isoformat())
    ronda = re.match(r"^\s*(\d+)\s*-\s*(\d+)\s*$", str(row.get("invitacionRonda") or ""))
    return {
        "id": f"zap:{numero}",
        "fuente": "zapopan",
        "fuente_id": numero,
        "numero": numero,
        "titulo": clean(row.get("descripcion")) or numero,
        "descripcion": f"Convocatoria {ronda.group(1)}, ronda {ronda.group(2)}" if ronda else None,
        "comprador": BUYER,
        "entidad": "Jalisco",
        "orden_gobierno": "Municipal",
        "tipo_procedimiento": "Licitación pública",
        "estatus_fuente": "Activa" if active else "Histórico",
        "estatus": "abierta" if open_now else "en_evaluacion",
        "publicado": publicado,
        "apertura": cierre,
        "url": _bases(row.get("acciones")),
    }


def parse_list(payload: Any, today: date, active: bool) -> list[dict[str, Any]]:
    rows = payload.get("data") if isinstance(payload, dict) else payload
    records = (parse_row(r, today, active) for r in rows or [] if isinstance(r, dict))
    return [r for r in records if r]


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    since = FIRST_DAY if backfill else today - timedelta(days=WINDOW_DAYS)
    history = client.get_ok(
        f"{BASE}/listFallos",
        params={"fecha_inicio": since.isoformat(), "fecha_fin": today.isoformat()},
    ).json()
    active = client.get_ok(f"{BASE}/listLicitaciones").json()
    records = {r["id"]: r for r in parse_list(history, today, active=False)}
    records.update({r["id"]: r for r in parse_list(active, today, active=True)})
    return list(records.values())
