"""León, Guanajuato: licitaciones de la Dirección General de Recursos Materiales y Servicios
Generales del Municipio (leon.gob.mx).

``/convocatorias-licitaciones.php`` arma la tabla con un POST a
``modulos/licitaciones/ajax_licitaciones_teso-v2.php`` (``pagina``, ``filtro``, ``formulario``),
que responde un fragmento HTML con 5 registros por página, el más reciente primero (unos 290
desde 2020). Cada renglón trae el número (``DGRMYSG-LPN-040/2026``), el objeto, la liga a las
bases en PDF (``documento.php?id=592&tipo=teso_bases``) y un texto libre con la fecha de
presentación y apertura de propuestas. No hay fecha de publicación, estatus, ganador ni monto.

Un mismo número se repite en primera y segunda convocatoria: el id es el del documento en el
portal. Las subastas de venta de bienes muebles (``SPN``) no son compras y se omiten. Las bases
tienen texto: de la primera página salen la junta de aclaraciones y la fecha del fallo.
"""

from __future__ import annotations

import html
import io
import logging
import re
from datetime import date
from typing import Any
from urllib.parse import urljoin

from ..dates import MONTHS
from ..http import PoliteClient
from ..text import clean, fold

BASE = "https://leon.gob.mx/"
LIST_URL = BASE + "convocatorias-licitaciones.php"
AJAX_URL = BASE + "modulos/licitaciones/ajax_licitaciones_teso-v2.php"
BUYER = "Municipio de León"
PAGE = 5
DAILY_PAGES = 3  # 15 registros: unos dos meses
MAX_PAGES = 25
FIRST_YEAR = 2025
DETAIL_DAYS = 45
CHARACTER = {"LPN": "Nacional", "LPL": "Local", "LPI": "Internacional"}
_ROW = re.compile(r"<tr>(.*?)</tr>", re.S)
_CELL = re.compile(r"<td class='celda-licita[^']*'>(.*?)</td>", re.S)
_DOC = re.compile(r"href='([^']*documento\.php\?id=(\d+)[^']*)'")
_TOTAL = re.compile(r"TOTAL DE REGISTROS:\s*(\d+)")
_NUMBER = re.compile(r"\b([A-Z]+-([A-Z]{3})-?\d+/(20\d{2}))\b")
# "… PRESENTARLAS EL DÍA 15 DE DICIEMBRE DE 2026 HASTA LAS 09:00 HORAS, … SE PROCEDERÁ A SU
# APERTURA A LAS 10:00 HORAS", "… EL DÍA JUEVES 28 DE MAYO DEL AÑO 2026 A LAS 12:00 HORAS".
_DAY = re.compile(r"(\d{1,2})\s+de\s+([a-z]+)\s+del?\s+(?:ano\s+)?(\d{4})")
_TIME = re.compile(r"(\d{1,2}):(\d{2})")
_OPENING_TIME = re.compile(r"apertura\s+a\s+las\s+(\d{1,2}):(\d{2})")
_PREFIX = re.compile(
    r"^(?:licitaci[oó]n|subasta)\s+p[uú]blica\b[^,]*?\b[A-Z]+-[A-Z]{3}-?\d+/\d{4}\.?\s*", re.I
)
_UNIT = re.compile(
    r"\bpara\s+(?:la|el)\s+((?:direcci[oó]n|secretar[ií]a|tesorer[ií]a|contralor[ií]a|"
    r"coordinaci[oó]n|instituto|sistema|patronato|comisi[oó]n|unidad|consejo)\b.+?)\s+del\s+"
    r"municipio\s+de\s+le[oó]n",
    re.I,
)
# Bases, texto sin espacios ni acentos: "La Junta de Aclaraciones se llevará a cabo el 11 de
# diciembre de 2026 a las 12:00 horas". En la primera página, el calendario (visita, si hay,
# junta, apertura y fallo) es una fila de fechas seguidas tras el encabezado "NOTIFICACIÓN DE
# FALLO": "… $3,000.00 02 de diciembre de 2026 a las 10:00 horas 11 de diciembre …".
_MOMENT = r"(\d{1,2})de([a-z]+)del?(\d{4}),?alas(\d{1,2}):(\d{2})"
_JUNTA = re.compile(r"juntadeaclaracionessellevaraacabo(?:el|eldia)" + _MOMENT)
_CALENDAR = re.compile(r"(?:\d{1,2}de[a-z]+del?\d{4},?alas\d{1,2}:\d{2}horas\.?){3,}")


def _text(fragment: str) -> str:
    return clean(html.unescape(re.sub(r"<[^>]+>", " ", fragment))) or ""


def _opening(value: str) -> str | None:
    text = fold(value)
    m = _DAY.search(text)
    if not m or m.group(2) not in MONTHS:
        return None
    try:
        day = date(int(m.group(3)), MONTHS[m.group(2)], int(m.group(1))).isoformat()
    except ValueError:
        return None
    rest = text[m.end() :]
    t = _OPENING_TIME.search(rest) or _TIME.search(rest[:80])
    if t and int(t.group(1)) < 24:
        return f"{day}T{int(t.group(1)):02d}:{t.group(2)}:00"
    return day


def _contract(titulo: str) -> str | None:
    head = fold(titulo)
    if head.startswith("arrendamiento"):
        return "Arrendamiento"
    if head.startswith(("adquisicion", "suministro", "compra")):
        return "Adquisiciones"
    if head.startswith(("contratacion", "servicio", "prestacion", "mantenimiento")):
        return "Servicios"
    return None


def parse_page(fragment: str, min_year: int = FIRST_YEAR) -> list[dict[str, Any]]:
    records = []
    for row in _ROW.findall(fragment):
        cells = _CELL.findall(row)
        doc = _DOC.search(row)
        if len(cells) < 4 or not doc:
            continue
        m = _NUMBER.search(_text(cells[0]))
        if not m or m.group(2) == "SPN" or int(m.group(3)) < min_year:
            continue  # SPN: subasta de venta de bienes del municipio, no es una compra
        numero, kind = m.group(1), m.group(2)
        description = _text(cells[1])
        titulo = _PREFIX.sub("", description) or description or numero
        unit = _UNIT.search(titulo)
        second = "SEGUNDA CONVOCATORIA" in description.upper() or "SEGUNDA" in _text(cells[0])
        records.append(
            {
                "id": f"leon:{doc.group(2)}",
                "fuente": "leon",
                "fuente_id": int(doc.group(2)),
                "numero": numero,
                "titulo": titulo,
                "descripcion": "Segunda convocatoria" if second else None,
                "comprador": BUYER,
                "unidad": clean(unit.group(1).rstrip(" ,;.")) if unit else None,
                "entidad": "Guanajuato",
                "orden_gobierno": "Municipal",
                "tipo_procedimiento": "Licitación pública" if kind.startswith("LP") else None,
                "tipo_contratacion": _contract(titulo),
                "caracter": CHARACTER.get(kind),
                "estatus_fuente": "Sin estatus en la fuente",
                "estatus": "abierta",
                "apertura": _opening(_text(cells[3])),
                # El fragmento se inserta en la página de la raíz: la liga es relativa a ella.
                "url": urljoin(BASE, html.unescape(doc.group(1))),
            }
        )
    return records


def _page(client: PoliteClient, n: int) -> str:
    data = {"pagina": str(n), "filtro": "", "formulario": "1"}
    return client.post_ok(AJAX_URL, data=data).text


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    """Lo reciente cada día; en la carga inicial, página por página hasta llegar a 2024."""
    first = _page(client, 1)
    total = _TOTAL.search(first)
    pages = -(-int(total.group(1)) // PAGE) if total else 1
    limit = min(pages, MAX_PAGES if backfill else DAILY_PAGES)
    records = {r["id"]: r for r in parse_page(first)}
    for n in range(2, limit + 1):
        fragment = _page(client, n)
        records.update({r["id"]: r for r in parse_page(fragment)})
        years = [int(m.group(3)) for m in _NUMBER.finditer(_text(fragment))]
        if not years or max(years) < FIRST_YEAR:  # ya todo es anterior a FIRST_YEAR
            break
    return list(records.values())


def _at(day: str, month: str, year: str, hour: str, minute: str) -> str | None:
    if month not in MONTHS or int(hour) > 23:
        return None
    try:
        return f"{date(int(year), MONTHS[month], int(day)).isoformat()}T{int(hour):02d}:{minute}:00"
    except ValueError:
        return None


def parse_bases(text: str) -> dict[str, Any]:
    """Junta de aclaraciones y fallo de las bases; la apertura, del calendario si el listado
    no la trae. Calendario: visita (si hay), junta, apertura y fallo, en ese orden."""
    compact = re.sub(r"\s+", "", fold(text))
    out: dict[str, Any] = {}
    header = compact.find("notificaciondefallo")
    calendar = _CALENDAR.search(compact, header) if header >= 0 else None
    moments = [_at(*m) for m in re.findall(_MOMENT, calendar.group(0))] if calendar else []
    moments = [m for m in moments if m]
    if len(moments) >= 3:
        out["fallo"] = moments[-1]
        out["apertura"] = moments[-2]
        out["aclaraciones"] = moments[-3]
    if m := _JUNTA.search(compact):
        out["aclaraciones"] = _at(*m.groups())
    return {k: v for k, v in out.items() if v}


def pdf_text(data: bytes, pages: int = 3) -> str:
    from pypdf import PdfReader

    logging.getLogger("pypdf").setLevel(logging.ERROR)
    reader = PdfReader(io.BytesIO(data))
    return " ".join((p.extract_text() or "") for p in reader.pages[:pages])


def fetch_detail(client: PoliteClient, rec: dict[str, Any]) -> dict[str, Any]:
    """Las bases pesan unos 5 MB (tienen imágenes); solo se leen las primeras páginas."""
    data = client.get_ok(rec["url"]).content
    if not data.startswith(b"%PDF"):
        raise ValueError(f"{rec['numero']}: las bases no son un PDF")
    try:
        detail = parse_bases(pdf_text(data))
    except Exception as exc:  # pypdf lanza sus propios errores con un PDF dañado
        raise ValueError(f"{rec['numero']}: PDF ilegible ({exc})") from exc
    if rec.get("apertura"):  # el listado se corrige si se difiere; las bases no
        detail.pop("apertura", None)
    return detail
