"""CESPT Tijuana: licitaciones e invitaciones de la Comisión Estatal de Servicios Públicos de
Tijuana, el organismo de agua de Tijuana y Playas de Rosarito (cespt.gob.mx).

Dos listados por año en HTML (ASP.NET), los que enlaza ``/transparenciacespt/convocalicita.aspx``:

* ``Licitaciones.aspx?anio=…&tipo=1&stipo=…``: adquisiciones, arrendamientos y servicios;
  ``stipo=1`` licitaciones, ``stipo=2`` invitaciones a cuando menos tres (``stipo=3`` son
  adjudicaciones directas y no se leen). Cada renglón trae número, objeto, fecha de publicación,
  fecha límite para adquirir las bases, carácter (regional o nacional) y los PDF de bases, junta,
  aperturas, fallo y contrato. Una marca "---DESIERTA---" o "---CANCELADA---" junto al número.
* ``obrapublica.aspx?anio=…&tipo=0&stipo=0``: obra pública. Número, objeto, publicación, tipo
  (licitación, invitación o adjudicación directa; estas no se leen), ley (estatal o federal) y
  los PDF de junta, acta de apertura, fallo y contrato. También ganador y monto: no se leen.

Las licitaciones ``OM-CESPT-…`` las conduce la Oficialía Mayor del Estado y ya vienen en la
fuente ``baja_california``: se omiten. Las de número federal (``LO-…``) se dejan; el build quita
las que ya están en ComprasMX.

La etapa sale de las actas publicadas: con fallo o contrato, concluida; con acta de apertura, en
evaluación; si no, abierta. Las bases de adquisiciones tienen texto y de ellas salen la junta, las
dos aperturas y el fallo. Las convocatorias e invitaciones de obra son escaneos.
"""

from __future__ import annotations

import html
import io
import logging
import re
from datetime import date
from typing import Any

from ..dates import MONTHS, from_dmy, recent_years
from ..http import PoliteClient
from ..text import clean, fold

BASE = "https://www.cespt.gob.mx/transparenciacespt/"
ADQ_URL = BASE + "Licitaciones.aspx"
OBRA_URL = BASE + "obrapublica.aspx"
BUYER = "Comisión Estatal de Servicios Públicos de Tijuana"
FIRST_YEAR = 2025
DETAIL_DAYS = 45
# stipo del listado de adquisiciones
ADQ_KINDS = {1: "Licitación pública", 2: "Invitación a cuando menos tres personas"}
OBRA_KINDS = {
    "licitacion publica": "Licitación pública",
    "invitacion": "Invitación a cuando menos tres personas",
}
STATE_OM = re.compile(r"^OM-CESPT-\d+-\d{4}$")  # Oficialía Mayor del Estado
_ROW_START = re.compile(r'<tr align="left"[^>]*>')
# Fin del renglón: después de la tabla anidada de documentos (o el primer </tr> si no la hay).
_ROW_END = re.compile(r"</div>\s*</font>\s*</td>\s*</tr>")
_CELL = re.compile(r'<td align="center" width="\d+%">(.*?)</td>', re.S)
_DOC = re.compile(r'href="([^"]+)"[^>]*><font[^>]*>\s*([^<]*?)\s*</font>')
_FLAG = re.compile(r"---\s*([A-ZÁÉÍÓÚ ]+?)\s*---")
_BR = re.compile(r"<br\s*/?>", re.I)
_FALLO_DOCS = ("FALLO", "AUDIENCIA DE FALLO")
_APERTURA_DOCS = ("APERTURA", "ACTA DE AUDIENCIA DE PRESENTACION Y APERTURA")
_DOC_KINDS = {"SER": "Servicios", "SUM": "Adquisiciones", "ADQ": "Adquisiciones"}
_DOC_KINDS["ARR"] = "Arrendamiento"

# Bases (texto compactado, sin espacios ni acentos): "El acto de Junta de Aclaraciones se
# llevará a cabo el día 04 de agosto de 2026 a las 12:00 horas", "apertura de proposiciones en
# su primera etapa a las 11:30 horas del día 11 de agosto de 2026", "…segunda etapa tendrá
# verificativo a las 11:30 horas del día 13 de agosto de 2026", "El Fallo de la Licitación se
# dará a conocer en junta pública el día 14 de agosto de 2026 a las 11:30 horas".
_D = r"(\d{1,2})de([a-z]+)de(\d{4})"
_T = r"(\d{1,2}):(\d{2})"
_JUNTA = re.compile(r"juntadeaclaracionessellevaraacabo(?:para)?eldia" + _D + r",?alas" + _T)
_APERTURA = re.compile(
    r"aperturadeproposiciones(?:ensu)?(?:primeraetapa)?alas" + _T + r"horas?deldia" + _D
)
_ECONOMICA = re.compile(
    r"aperturadeproposiciones(?:ensu|en)?segundaetapatendraverificativoalas"
    + _T
    + r"horas?deldia"
    + _D
)
_FALLO = re.compile(r"fallodelalicitacionsedaraaconocerenjuntapublicaeldia" + _D + r",?alas" + _T)


def _text(fragment: str) -> str:
    return clean(html.unescape(re.sub(r"<[^>]+>", " ", fragment))) or ""


def _parts(cell: str) -> list[str]:
    """Una celda con varios datos separados por ``<br />``."""
    return [p for p in (_text(x) for x in _BR.split(cell)) if p]


def _stage(labels: list[str], flag: str | None) -> tuple[str, str]:
    if flag in ("DESIERTA", "CANCELADA"):
        return flag.lower(), flag.capitalize()
    if any(label.startswith("CANCELACION") for label in labels):
        return "cancelada", "Con acta de cancelación"
    if any(label in _FALLO_DOCS or label.startswith("CONTRATO") for label in labels):
        return "concluida", "Con acta de fallo"
    if any(label.startswith(_APERTURA_DOCS) for label in labels):
        return "en_evaluacion", "Con acta de apertura"
    return "abierta", "Sin acta de apertura"


def _contract(numero: str, titulo: str) -> str | None:
    m = re.match(r"ADQ-([A-Z]{3})-", numero)
    if m and m.group(1) in _DOC_KINDS:
        return _DOC_KINDS[m.group(1)]
    head = fold(titulo)
    if head.startswith("arrendamiento") or (
        head.startswith("servicio") and "arrendamiento" in head[:40]
    ):
        return "Arrendamiento"
    if head.startswith(("adquisicion", "suministro", "compra")):
        return "Adquisiciones"
    if head.startswith(("servicio", "poliza", "contratacion", "mantenimiento")):
        return "Servicios"
    return None


def _rows(page: str) -> list[tuple[list[str], list[tuple[str, str]], str | None]]:
    out = []
    for part in _ROW_START.split(page)[1:]:
        end = _ROW_END.search(part)
        row = part[: end.end()] if end else part.split("</tr>", 1)[0]
        cells = _CELL.findall(row)
        if not cells:
            continue
        docs = [(html.unescape(u), _text(label).upper()) for u, label in _DOC.findall(row)]
        flag = _FLAG.search(_text(cells[0]))
        out.append((cells, docs, flag.group(1) if flag else None))
    return out


def _doc(docs: list[tuple[str, str]], *names: str) -> str | None:
    for name in names:
        for url, label in docs:
            if label == name:
                return url
    return None


def parse_adquisiciones(page: str, stipo: int, list_url: str) -> list[dict[str, Any]]:
    records = []
    for cells, docs, flag in _rows(page):
        if len(cells) < 5:
            continue
        numero = clean(_FLAG.sub("", _text(cells[0])))
        # Renglones que no son procedimientos: "SUFICIENCIA PRESUPUESTAL", "PRESUPUESTO 2026".
        if not numero or "-" not in numero or STATE_OM.match(numero):
            continue
        titulo = _text(cells[1]) or numero
        estatus, fuente = _stage([label for _, label in docs], flag)
        records.append(
            {
                "id": f"cespt:{numero}",
                "fuente": "cespt",
                "fuente_id": numero,
                "numero": numero,
                "titulo": titulo,
                "comprador": BUYER,
                "entidad": "Baja California",
                "orden_gobierno": "GEM",
                "tipo_procedimiento": ADQ_KINDS.get(stipo),
                "tipo_contratacion": _contract(numero, titulo),
                "caracter": _text(cells[4]) or None,
                "estatus_fuente": fuente,
                "estatus": estatus,
                "publicado": from_dmy(_text(cells[2])),
                "url": _doc(docs, "CONVOCATORIA", "BASES") or list_url,
            }
        )
    return records


def parse_obra(page: str, list_url: str) -> list[dict[str, Any]]:
    records = []
    for cells, docs, flag in _rows(page):
        if len(cells) < 3:
            continue
        number_parts = [p for p in _parts(cells[0]) if not _FLAG.search(p)]
        kind = _parts(cells[2])
        tipo = OBRA_KINDS.get(fold(kind[0])) if kind else None
        if not number_parts or not tipo:  # adjudicaciones directas y renglones vacíos
            continue
        numero = number_parts[0]
        description = _parts(cells[1])
        publicado = from_dmy(description[-1]) if description else None
        titulo = " ".join(description[:-1] if publicado else description) or numero
        estatus, fuente = _stage([label for _, label in docs], flag)
        records.append(
            {
                "id": f"cespt:{numero}",
                "fuente": "cespt",
                "fuente_id": numero,
                "numero": numero,
                "titulo": titulo,
                "comprador": BUYER,
                "entidad": "Baja California",
                "orden_gobierno": "GEM",
                "tipo_procedimiento": tipo,
                "tipo_contratacion": "Obra pública",
                "caracter": kind[1].capitalize() if len(kind) > 1 else None,
                "estatus_fuente": fuente,
                "estatus": estatus,
                "publicado": publicado,
                "url": _doc(docs, "CONVOCATORIA PUBLICA", "INVITACION") or list_url,
            }
        )
    return records


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    years = range(FIRST_YEAR, today.year + 1) if backfill else recent_years(today)
    records: dict[str, dict[str, Any]] = {}
    for year in years:
        for stipo in ADQ_KINDS:
            params = {"anio": str(year), "tipo": "1", "stipo": str(stipo)}
            response = client.get_ok(ADQ_URL, params=params)
            for rec in parse_adquisiciones(response.text, stipo, str(response.url)):
                records[rec["id"]] = rec
        response = client.get_ok(OBRA_URL, params={"anio": str(year), "tipo": "0", "stipo": "0"})
        for rec in parse_obra(response.text, str(response.url)):
            records[rec["id"]] = rec
    return sorted(records.values(), key=lambda r: r["publicado"] or "", reverse=True)


def _at(day: str, month: str, year: str, hour: str, minute: str) -> str | None:
    if month not in MONTHS or int(hour) > 23:
        return None
    try:
        return f"{date(int(year), MONTHS[month], int(day)).isoformat()}T{int(hour):02d}:{minute}:00"
    except ValueError:
        return None


def parse_bases(text: str) -> dict[str, Any]:
    """Junta, aperturas y fallo de las bases. pypdf parte palabras ("T ijuana", "licit ante"):
    se busca sobre el texto sin espacios."""
    compact = re.sub(r"\s+", "", fold(text))
    out: dict[str, Any] = {}
    if m := _JUNTA.search(compact):
        out["aclaraciones"] = _at(*m.groups())
    if m := _APERTURA.search(compact):
        hour, minute, day, month, year = m.groups()
        out["apertura"] = _at(day, month, year, hour, minute)
    if m := _ECONOMICA.search(compact):
        hour, minute, day, month, year = m.groups()
        out["apertura_economica"] = _at(day, month, year, hour, minute)
    if m := _FALLO.search(compact):
        out["fallo"] = _at(*m.groups())
    return {k: v for k, v in out.items() if v}


def pdf_text(data: bytes, pages: int = 80) -> str:
    from pypdf import PdfReader

    logging.getLogger("pypdf").setLevel(logging.ERROR)
    reader = PdfReader(io.BytesIO(data))
    return " ".join((p.extract_text() or "") for p in reader.pages[:pages])


def fetch_detail(client: PoliteClient, rec: dict[str, Any]) -> dict[str, Any]:
    """Solo adquisiciones: las bases (0.5 a 1 MB, con texto; el calendario puede estar pasada la
    página 20) están junto a la convocatoria con el sufijo ``_BASES.pdf``. Las de obra son
    escaneos."""
    url = rec.get("url") or ""
    if "/lic_docs/" not in url or "_" not in url.rsplit("/", 1)[-1]:
        return {}
    bases = url.rsplit("_", 1)[0] + "_BASES.pdf"
    data = client.get_ok(bases).content
    if not data.startswith(b"%PDF"):
        raise ValueError(f"{rec['numero']}: las bases no son un PDF")
    try:
        return parse_bases(pdf_text(data))
    except Exception as exc:  # pypdf lanza sus propios errores con un PDF dañado
        raise ValueError(f"{rec['numero']}: PDF ilegible ({exc})") from exc
