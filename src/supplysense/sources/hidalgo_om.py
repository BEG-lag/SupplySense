"""Hidalgo: licitaciones de la Oficialía Mayor en SIOM (siom.hidalgo.gob.mx).

``LICITACIONES/VISTAS/WebFrmLC004.aspx`` es una página ASP.NET (unos 4.5 MB) con un árbol por
mes del ejercicio: cada convocatoria ("CONVOCATORIA - 186 | Dic 2 2026"), sus licitaciones
("EA-913003989-N0981-2026 | Dic 2 2026", la fecha es la de publicación) y los archivos de cada
una con su fecha: anexos técnicos, "Junta de Aclaraciones …", "Apertura de Proposiciones …" y
"Fallo …". Los ids del árbol (``data-tt-id="2026_12_993_7153"``: año, mes, convocatoria y
licitación) dan la liga de la convocatoria a la licitación en PDF, que el portal guarda en
``Recursos/Temporal/993_7153_0.pdf``. Del PDF (con texto) salen el objeto, el área que pide la
compra y las fechas de junta y apertura.

La etapa sale de las actas publicadas: con fallo, concluida; con apertura, en evaluación; si no,
abierta. No hay ganador ni monto fuera de los PDF del fallo. El ejercicio anterior se pide con el
selector "Ejercicio fiscal" de la propia página, solo en enero y la primera mitad de febrero.
"""

from __future__ import annotations

import html
import io
import logging
import re
from datetime import date
from typing import Any

from ..dates import from_spanish, recent_years
from ..http import PoliteClient
from ..text import clean

BASE = "https://siom.hidalgo.gob.mx/LICITACIONES/"
LIST_URL = BASE + "VISTAS/WebFrmLC004.aspx"
PDF_URL = BASE + "Recursos/Temporal/{conv}_{base}_0.pdf"
BUYER = "Oficialía Mayor del Estado de Hidalgo"
DETAIL_DAYS = 30
MONTHS = {
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
    "jul": 7, "ago": 8, "sep": 9, "oct": 10, "nov": 11, "dic": 12,
}  # fmt: skip
_ROW = re.compile(
    r'<tr title="([^"]+)" data-tt-parent-id="([^"]*)" data-tt-id="([^"]+)"[^>]*>\s*<td>([^<]*)</td>'
)
_DATE = re.compile(r"([A-Za-z]{3})\s+(\d{1,2})\s+(\d{4})\s*$")
_NUMBER = re.compile(r"^\s*([A-Z]{2}-\d{6,}-[A-Z]{1,2}\d+-\d{4})\s*\|")
# "… No. EA-913003989-N0981-2026, para la contratación de Mantenimiento de Maquinaria y Equipo,
# solicitado por la Dirección General de Servicios Generales de la Oficialía Mayor …, conforme"
# A veces con "SEGUNDO PROCEDIMIENTO" tras el número y espacios antes de las comas.
_OBJECT = re.compile(
    r"No\.\s*[A-Z]{2}-[\w-]+\s*([A-ZÁÉÍÓÚÑ ]*?)\s*,?\s*para\s+(?:la|el)\s+((?:contrataci[oó]n|"
    r"adquisici[oó]n|arrendamiento|prestaci[oó]n)\s+.+?)\s*,\s*solicitad[oa]s?\s+por\s+"
    r"(?:la|el|los|las)\s+(.+?)\s*,\s*conforme",
    re.I,
)
_WHEN = r"el\s+d[ií]a\s+(\d{1,2}\s+de\s+[a-záéíóú]+\s+de\s+\d{4}),?\s+a\s+las\s+(\d{1,2}):(\d{2})"
_JUNTA = re.compile(r"junta de aclaraciones se llevar[aá] a cabo\s+" + _WHEN, re.I)
_APERTURA = re.compile(r"apertura de proposiciones se llevar[aá] a cabo.{0,60}?" + _WHEN, re.I)


def _day(text: str) -> str | None:
    """``Dic  2 2026`` → ``2026-12-02``."""
    m = _DATE.search(text)
    if not m or m.group(1).lower() not in MONTHS:
        return None
    try:
        return date(int(m.group(3)), MONTHS[m.group(1).lower()], int(m.group(2))).isoformat()
    except ValueError:
        return None


def parse_tree(page: str) -> list[dict[str, Any]]:
    """Una licitación por renglón "Base" del árbol, con la etapa que dan sus actas; la más
    reciente primero."""
    bases: dict[str, dict[str, Any]] = {}
    acts: dict[str, dict[str, str]] = {}
    for title, parent, node, text in _ROW.findall(page):
        text = html.unescape(text)
        if title == "Base":
            m = _NUMBER.match(text)
            parts = node.split("_")
            if m and len(parts) == 4:
                bases[node] = {"numero": m.group(1), "publicado": _day(text), "ids": parts}
        elif title.startswith("Archivo"):
            kind = text.lower()
            for key, prefix in (
                ("junta", "junta de aclaraciones"),
                ("apertura", "apertura de proposiciones"),
                ("fallo", "fallo"),
            ):
                if kind.startswith(prefix):
                    acts.setdefault(parent, {})[key] = _day(text) or ""
    records = []
    for node, base in bases.items():
        done = acts.get(node, {})
        if "fallo" in done:
            estatus, fuente = "concluida", "Con acta de fallo"
        elif "apertura" in done:
            estatus, fuente = "en_evaluacion", "Con acta de apertura"
        else:
            estatus, fuente = "abierta", "Sin acta de apertura"
        _, _, conv, base_id = base["ids"]
        numero = base["numero"]
        records.append(
            {
                "id": f"hgoom:{numero}",
                "fuente": "hidalgo_om",
                "fuente_id": f"{conv}_{base_id}",
                "numero": numero,
                "titulo": f"Licitación {numero} de la Oficialía Mayor",
                "comprador": BUYER,
                "entidad": "Hidalgo",
                "orden_gobierno": "GEM",
                "tipo_procedimiento": "Licitación pública",
                "estatus_fuente": fuente,
                "estatus": estatus,
                "publicado": base["publicado"],
                "fallo": done.get("fallo") or None,
                "url": PDF_URL.format(conv=conv, base=base_id),
            }
        )
    records.sort(key=lambda r: (r["publicado"] or "", r["numero"]), reverse=True)
    return records


def _form(page: str) -> dict[str, str]:
    fields = {}
    names = ("__VIEWSTATE", "__VIEWSTATEGENERATOR", "__VIEWSTATEENCRYPTED", "__EVENTVALIDATION")
    for name in names:
        m = re.search(rf'name="{name}"[^>]*value="([^"]*)"', page)
        fields[name] = html.unescape(m.group(1)) if m else ""
    return fields


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    page = client.get_ok(LIST_URL).text
    records = {r["id"]: r for r in parse_tree(page)}
    for year in recent_years(today)[:-1]:  # el ejercicio anterior, con el selector de la página
        form = _form(page) | {"fiscal": str(year), "btnConsultar.x": "10", "btnConsultar.y": "10"}
        for rec in parse_tree(client.post_ok(LIST_URL, data=form).text):
            records.setdefault(rec["id"], rec)
    return sorted(records.values(), key=lambda r: r["publicado"] or "", reverse=True)


def _when(m: re.Match[str] | None) -> str | None:
    if not m:
        return None
    day = from_spanish(m.group(1))
    return f"{day}T{int(m.group(2)):02d}:{m.group(3)}:00" if day else None


def parse_text(text: str) -> dict[str, Any]:
    """Objeto, área que pide la compra y fechas de la convocatoria a la licitación."""
    # pypdf a veces parte palabras ("H idalgo", "total idad"): se toleran en los textos.
    text = re.sub(r"\s+", " ", text)
    out: dict[str, Any] = {}
    if m := _OBJECT.search(text):
        objeto = clean(m.group(2)) or ""
        titulo = objeto[:1].upper() + objeto[1:]
        repeat = clean(m.group(1))  # "SEGUNDO PROCEDIMIENTO"
        out["titulo"] = f"{titulo} ({repeat.lower()})" if repeat else titulo
        out["unidad"] = clean(m.group(3))
    out["aclaraciones"] = _when(_JUNTA.search(text))
    out["apertura"] = _when(_APERTURA.search(text))
    return {k: v for k, v in out.items() if v}


def pdf_text(data: bytes) -> str:
    from pypdf import PdfReader

    logging.getLogger("pypdf").setLevel(logging.ERROR)
    reader = PdfReader(io.BytesIO(data))
    return " ".join((p.extract_text() or "") for p in reader.pages[:4])


def fetch_detail(client: PoliteClient, rec: dict[str, Any]) -> dict[str, Any]:
    data = client.get_ok(rec["url"]).content
    if not data.startswith(b"%PDF"):
        raise ValueError(f"{rec['numero']}: la convocatoria no es un PDF")
    try:
        return parse_text(pdf_text(data))
    except Exception as exc:  # pypdf lanza sus propios errores con un PDF dañado
        raise ValueError(f"{rec['numero']}: PDF ilegible ({exc})") from exc
