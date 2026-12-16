"""San Luis Potosí: convocatorias de licitación en el Periódico Oficial "Plan de San Luis".

El portal de Oficialía Mayor no publica licitaciones; el Periódico Oficial sí, de todas las
dependencias y de los municipios, y tiene una API JSON pública
(``periodicooficial.slp.gob.mx/api/publicacion``):

* ``/busqueda/filtro/gt`` con ``tipo=disposiciones``, ``tipoPalabra=titulo``,
  ``palabra=Licitación`` y un rango de fechas: cada publicación trae id, fecha, título con los
  números ("Convocatoria a la Licitación Pública Estatal No. DGA-CAASPE-LPE054-2026."), emisor,
  municipio y nivel de gobierno.
* ``/descargar/guest/{id}/documento``: el PDF, con texto. De ahí se saca el objeto ("se convoca
  … para la adquisición de chalecos tácticos, de conformidad con lo siguiente") y, cuando se
  encuentra, la fecha de apertura. El formato cambia por emisor: lo que no se reconoce se deja
  vacío. Solo se lee el PDF de lo publicado en los últimos días, una vez.

No hay ganador ni monto. El estatus lo estiman las fechas.
"""

from __future__ import annotations

import contextlib
import io
import re
from datetime import date, timedelta
from typing import Any

from ..http import PoliteClient
from ..text import clean

API = "https://periodicooficial.slp.gob.mx/api/publicacion"
FIRST_DAY = date(2024, 1, 1)
WINDOW_DAYS = 90
DETAIL_DAYS = 30
DETAIL_FIELDS = ("titulo", "apertura")
_NUMBER = re.compile(r"\bNo\.?\s*([A-Z0-9][A-Z0-9/\-. ]*?\d{2,4})(?=[.,;\s]|$)", re.I)
_OBJECT = re.compile(
    r"se convoca a (?:los|las|todos los) interesad\w+.{0,200}?\bpara\s+(.{8,600}?),?\s+"
    r"(?:de conformidad|conforme|bajo las|con base|de acuerdo)",
    re.I | re.S,
)
# Obra pública: "Descripción de la Licitación PAVIMENTACIÓN … Volumen …"
_DESCRIPTION = re.compile(
    r"Descripci[óo]n (?:de la (?:licitaci[óo]n|obra)|general de la obra)\s*:?\s*(.{8,400}?)"
    r"(?=\s+(?:Volumen|Fecha|Lugar|Plazo|Capital|Experiencia|Costo|No\.)|\n\s*\n)",
    re.I | re.S,
)
_APERTURA = re.compile(r"apertura[^0-9]{0,250}?(\d{1,2})/(\d{1,2})/(\d{4})", re.I | re.S)
_cache: dict[int, str] = {}


def _doubled(text: str) -> str:
    """pypdf duplica letras en negritas ("CCOONNVVOOCCAA"): se quita la duplicación."""
    return re.sub(r"((?:(.)\2){3,})", lambda m: m.group(1)[::2], text)


def numbers(title: str) -> list[str]:
    found = [n.strip(" .") for n in _NUMBER.findall(title or "")]
    return list(dict.fromkeys(found))


def _buyer(pub: dict[str, Any]) -> tuple[str, str]:
    emisor = clean(pub.get("autoridad_emisora")) or "Gobierno del Estado"
    if (pub.get("nivel_gobierno") or "").lower().startswith("municipal"):
        place = re.sub(
            r"\b(De|Del|La|Las|Los|Y)\b",
            lambda m: m.group(1).lower(),
            (clean(pub.get("segundo")) or "").title(),
        )
        return (f"{emisor} de {place}" if place else emisor), "Municipal"
    return emisor, "GEM"


def parse_search(payload: dict[str, Any]) -> list[dict[str, Any]]:
    records = []
    for group, items in (payload.get("agrupadas") or {}).items():
        if not group.startswith("nivel_gob_") or not isinstance(items, list):
            continue
        for pub in items:
            title = clean(pub.get("titulo")) or ""
            if "licitaci" not in title.lower():
                continue
            buyer, order = _buyer(pub)
            published = (pub.get("fecha_publicacion") or "")[:10] or None
            second = "segunda vez" in title.lower()
            for numero in numbers(title):
                records.append(
                    {
                        "id": f"slp:{numero}",
                        "fuente": "slp",
                        "fuente_id": pub.get("id"),
                        "numero": numero,
                        "titulo": f"Licitación pública {numero}",
                        "descripcion": "Segunda convocatoria" if second else None,
                        "comprador": buyer,
                        "entidad": "San Luis Potosí",
                        "orden_gobierno": order,
                        "tipo_procedimiento": "Licitación pública",
                        "estatus_fuente": "Convocatoria publicada",
                        "estatus": "abierta",
                        "publicado": published,
                        "url": f"{API}/descargar/guest/{pub.get('id')}/documento",
                    }
                )
    return records


def parse_pdf_text(text: str, numero: str) -> dict[str, Any]:
    text = _doubled(text)
    # El número sale primero en el índice de la portada; la convocatoria empieza en la
    # siguiente aparición (si hay varias convocatorias en el mismo PDF, cada una tiene la suya).
    starts = [m.start() for m in re.finditer(re.escape(numero), text)]
    start = starts[1] if len(starts) > 1 else (starts[0] if starts else 0)
    section = text[start:]
    out: dict[str, Any] = {}
    m = (
        _OBJECT.search(section)
        or _DESCRIPTION.search(section)
        or _OBJECT.search(text)
        or _DESCRIPTION.search(text)
    )
    if m:
        objeto = clean(re.sub(r"\s+", " ", m.group(1))) or ""
        objeto = re.sub(r"^(?:la|el|los|las)\s+", "", objeto, flags=re.I)
        objeto = re.sub(r"\s+", " ", objeto.replace(numero, " ")).strip(" ,.")
        if objeto:
            out["titulo"] = objeto[:1].upper() + objeto[1:]
    a = _APERTURA.search(section)
    if a:
        day, month, year = (int(x) for x in a.groups())
        with contextlib.suppress(ValueError):
            out["apertura"] = date(year, month, day).isoformat()
    return out


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    start = FIRST_DAY if backfill else today - timedelta(days=WINDOW_DAYS)
    payload = client.get_ok(
        f"{API}/busqueda/filtro/gt",
        params={
            "fechaInicio": start.isoformat(),
            "fechaFin": today.isoformat(),
            "tipo": "disposiciones",
            "tipoPalabra": "titulo",
            "palabra": "Licitación",
            "order": "recent",
        },
    ).json()
    records = {r["id"]: r for r in parse_search(payload)}
    return list(records.values())


def fetch_detail(client: PoliteClient, rec: dict[str, Any]) -> dict[str, Any]:
    from pypdf import PdfReader

    pub = int(rec["fuente_id"])
    if pub not in _cache:
        pdf = client.get_ok(f"{API}/descargar/guest/{pub}/documento").content
        reader = PdfReader(io.BytesIO(pdf))
        _cache[pub] = "\n".join((p.extract_text() or "") for p in reader.pages[:6])
    return parse_pdf_text(_cache[pub], rec["numero"])
