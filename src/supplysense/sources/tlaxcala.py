"""Tlaxcala: licitaciones publicadas en el Periódico Oficial del Estado.

El Ejecutivo no publica en ningún canal legible sus licitaciones con recursos propios: la
Oficialía Mayor licita con ley federal (eso llega por ComprasMX) y su sitio no tiene sección de
licitaciones [BRECHA DE DATO]. Lo que sí está en el Periódico Oficial
(publicaciones.tlaxcala.gob.mx) son las convocatorias del Poder Judicial del estado (Órgano de
Administración Judicial). El índice de cada año es una sola página HTML
(``/indices/nuevo/listado.php?anio=AAAA&embed=1``) con fecha, edición, sumario y liga al PDF;
el sumario trae el número ("PJET/LPN/024-2025") y casi siempre el objeto entre paréntesis.
Cada convocatoria sale en tres ediciones: se toma la primera.

El PDF de cada convocatoria (dos páginas, con texto) trae una tabla con número, descripción
general, junta, presentación y apertura, y fallo: de ahí salen el objeto y las fechas. No hay
ganador ni monto. El estatus lo estiman las fechas.
"""

from __future__ import annotations

import html
import io
import re
from datetime import date, datetime
from typing import Any

from ..dates import recent_years
from ..http import PoliteClient
from ..text import clean

BASE = "https://publicaciones.tlaxcala.gob.mx"
LIST_URL = BASE + "/indices/nuevo/listado.php"
FIRST_YEAR = 2024
# Pocas y ligeras (unos 100 KB): se lee el PDF de todas, una vez.
DETAIL_DAYS = 800
DETAIL_FIELDS = ("titulo", "aclaraciones", "apertura", "fallo")
MONTHS = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
    "agosto": 8, "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
}  # fmt: skip
_WEEKDAY = r"(?:Lunes|Martes|Mi[ée]rcoles|Jueves|Viernes|S[áa]bado|Domingo)"
_DATE = re.compile(r"(\d{1,2})\s+de\s+([A-Za-zé]+)\s+de\s+(\d{4})", re.I)
_cache: dict[str, str] = {}
_ROW = re.compile(
    r'<tr><td>(\d\d/\d\d/\d{4})</td><td>([^<]*)</td><td>(.*?)</td><td><a href="([^"]+)"', re.S
)
_NUMBER = re.compile(r"\b([A-Z]{3,6}/LP[NE]/\d{3}-\d{4})\b")
_LICIT = re.compile(r"LICITACI[OÓ]N(?:ES)?\s+P[UÚ]BLICA", re.I)


def parse_index(page: str) -> list[dict[str, Any]]:
    rows = []
    for day, _edition, content, href in _ROW.findall(page):
        try:
            published = datetime.strptime(day, "%d/%m/%Y").date().isoformat()
        except ValueError:
            continue
        text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", content))).strip('" ')
        rows.append((published, text, href if href.startswith("http") else BASE + href))
    records: dict[str, dict[str, Any]] = {}
    for published, text, url in sorted(rows):
        if not _LICIT.search(text):
            continue
        convocante = clean(re.split(r"\s+-\s+|\.\s*-", text)[0].strip(" .-")) or "Poder Judicial"
        if re.search(r"ADMINISTRACI[OÓ]N,? JUDICIAL", text, re.I):
            convocante = "Órgano de Administración Judicial del Estado de Tlaxcala"
        objeto = re.search(r"\(([^()]{8,})\)", text)
        for numero in _NUMBER.findall(text):
            if numero in records:
                continue
            title = clean(objeto.group(1)) if objeto else None
            records[numero] = {
                "id": f"tlax:{numero}",
                "fuente": "tlaxcala",
                "fuente_id": numero,
                "numero": numero,
                "titulo": title or numero,
                "comprador": convocante,
                "entidad": "Tlaxcala",
                "orden_gobierno": "GEM",
                "tipo_procedimiento": "Licitación pública",
                "estatus_fuente": "Convocatoria publicada",
                "estatus": "abierta",
                "publicado": published,
                "url": url,
            }
    return list(records.values())


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    years = range(FIRST_YEAR, today.year + 1) if backfill else recent_years(today)
    records: dict[str, dict[str, Any]] = {}
    for year in years:
        page = client.get_ok(LIST_URL, params={"anio": year, "embed": 1}).text
        for rec in parse_index(page):
            records.setdefault(rec["id"], rec)
    return list(records.values())


def parse_pdf_text(text: str, numero: str) -> dict[str, Any]:
    """Renglón de la tabla de la convocatoria: número, descripción y fechas."""
    flat = re.sub(r"\s+", " ", text)
    prefix, _, tail = numero.rpartition("-")
    pattern = re.escape(prefix) + r"-\s?" + re.escape(tail)
    found = list(re.finditer(pattern, flat))
    if not found:
        return {}
    row = flat[found[-1].end() : found[-1].end() + 900]
    out: dict[str, Any] = {}
    desc = re.match(r"\s*(.+?)\s+" + _WEEKDAY + r"\b", row, re.S)
    if desc and len(desc.group(1)) > 8:
        objeto = desc.group(1).strip(" .")
        out["titulo"] = objeto
    days = []
    for d, month, y in _DATE.findall(row):
        m = MONTHS.get(month.lower())
        if m:
            try:
                days.append(date(int(y), m, int(d)).isoformat())
            except ValueError:
                continue
    if days:
        out["aclaraciones"] = days[0]
    if len(days) > 1:
        out["apertura"] = days[1]
    if len(days) > 3:
        out["fallo"] = days[3]
    return out


def fetch_detail(client: PoliteClient, rec: dict[str, Any]) -> dict[str, Any]:
    from pypdf import PdfReader

    url = rec["url"]
    if url not in _cache:
        reader = PdfReader(io.BytesIO(client.get_ok(url).content))
        _cache[url] = "\n".join((p.extract_text() or "") for p in reader.pages[:8])
    return parse_pdf_text(_cache[url], rec["numero"])
