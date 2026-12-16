"""Nayarit: convocatorias de licitación en el Periódico Oficial del Estado.

No hay portal de compras legible: ``nayarit.gob.mx`` rechaza a lectores automáticos (403) y se
respeta. El Periódico Oficial (periodicooficial.nayarit.gob.mx) tiene un buscador que responde
JSON: POST a ``controllers/PublicacionesController.php`` con ``tipo=palabra-fecha`` y la palabra
"licitación" en un rango de fechas (10 resultados por página). Cada publicación de tipo
LICITACION trae fecha, sumario con los números ("L.P.E.-INAAPS-233/2026") y el PDF, que tiene
texto; el servidor antepone HTML al PDF. Convoca sobre todo el Instituto de Adquisiciones
(INAAPS), que compra para todas las dependencias, y algunos ayuntamientos.

Del PDF se sacan objeto, junta y apertura de cada convocatoria. No hay fallo, ganador ni monto,
y las invitaciones no se publican.
"""

from __future__ import annotations

import io
import re
from datetime import date, timedelta
from typing import Any
from urllib.parse import quote, urlencode

from ..http import PoliteClient
from ..text import clean

BASE = "https://periodicooficial.nayarit.gob.mx/"
API = BASE + "controllers/PublicacionesController.php"
FIRST_DAY = date(2025, 1, 1)
WINDOW_DAYS = 60
DETAIL_DAYS = 30
DETAIL_FIELDS = ("titulo", "unidad", "aclaraciones", "apertura")
MONTHS = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
    "agosto": 8, "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
}  # fmt: skip
_DATE = re.compile(r"(\d{1,2})\s+de\s+(" + "|".join(MONTHS) + r")\s+(?:de|del)\s+(\d{4})", re.I)
_NUMBER = re.compile(r"\b([A-Z][A-Z0-9.]*(?:-\s?[A-Z0-9.]+)*-\d{1,4}/\d{4})\b")
_BUYER = re.compile(
    r"\b(?:EL|LA)\s+(.+?)\s*,?\s*(?:A\s?TRAV[ÉE]S|CONVOCA|POR\s+CONDUCTO)", re.S | re.I
)
_CONV = re.compile(
    r"participar\s+en\s+la\s+Licitaci[oó]n\s+P[uú]blica\s+(?:Estatal|Nacional)\s+No\.?\s*"
    r"([A-Z.]+-\s*[A-Z]+-\s*\d+/\d{4}),?\s*(?:para\s+la|correspondiente\s+a\s+la|relativa\s+a\s+la)?"
    r"\s*(.+?),?\s+mism[ao]s?\s+que\s+se\s+llevar[aá]n?\s+a\s+cabo",
    re.S | re.I,
)
_DEP = re.compile(
    r"\b(?:para|del|de la)\s+(?:el|la|los)?\s*((?:Sistema|Secretar[ií]a|Instituto|Comit[eé]|"
    r"Fiscal[ií]a|Servicios|Comisi[oó]n|Coordinaci[oó]n|Universidad|Colegio|Consejo|"
    r"Direcci[oó]n|Tribunal|Poder|Procuradur[ií]a|Junta|Hospital|Centro)\b.+?)(?:\s*\(|$)"
)
_cache: dict[str, str] = {}


def pdf_url(name: str) -> str:
    return BASE + "descargar_pdf.php?archivo=" + quote(name.strip()) + ".pdf"


def _buyer(sumario: str) -> tuple[str, str]:
    m = _BUYER.search(sumario)
    name = clean(m.group(1)) if m else None
    name = name or "Instituto de Adquisiciones, Arrendamientos y Prestación de Servicios"
    municipal = bool(re.search(r"AYUNTAMIENTO|MUNICIP", name, re.I))
    return name, "Municipal" if municipal else "GEM"


def parse_results(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    records: dict[str, dict[str, Any]] = {}
    for pub in results:
        if (pub.get("tipo") or "").strip().upper() != "LICITACION":
            continue
        sumario = clean(pub.get("sumario")) or ""
        if "ERRATA" in sumario.upper():
            continue
        buyer, order = _buyer(sumario)
        for numero in dict.fromkeys(_NUMBER.findall(sumario)):
            numero = re.sub(r"\s+", "", numero)
            if numero.upper().startswith(("C.E.", "C.N.")):
                continue  # número de la convocatoria, no de la licitación
            records.setdefault(
                numero,
                {
                    "id": f"nay:{numero}",
                    "fuente": "nayarit",
                    "fuente_id": pub.get("id"),
                    "numero": numero,
                    "titulo": f"Licitación pública {numero}",
                    "comprador": buyer,
                    "entidad": "Nayarit",
                    "orden_gobierno": order,
                    "tipo_procedimiento": "Licitación pública",
                    "estatus_fuente": "Convocatoria publicada",
                    "estatus": "abierta",
                    "publicado": (pub.get("fecha_publicacion") or "")[:10] or None,
                    "url": pdf_url(pub.get("nombre_pdf") or ""),
                },
            )
    return list(records.values())


def parse_pdf_text(text: str, numero: str) -> dict[str, Any]:
    text = re.sub(r"[ \t]+", " ", text)
    found = list(_CONV.finditer(text))
    for k, m in enumerate(found):
        if re.sub(r"\s+", "", m.group(1)) != numero:
            continue
        block = text[m.end() : found[k + 1].start() if k + 1 < len(found) else len(text)]
        junta = re.search(r"Junta\s+de\s+Aclaraciones", block, re.I)
        table = block[junta.start() : junta.start() + 900] if junta else ""
        days = []
        for d, month, y in _DATE.findall(table):
            try:
                days.append(date(int(y), MONTHS[month.lower()], int(d)).isoformat())
            except ValueError:
                continue
        objeto = re.sub(r"\s+", " ", m.group(2)).strip(" ,")
        dep = _DEP.search(objeto)
        out = {
            "titulo": objeto[:1].upper() + objeto[1:] if objeto else None,
            "unidad": clean(dep.group(1)) if dep else None,
            "aclaraciones": days[0] if days else None,
            "apertura": days[1] if len(days) > 1 else None,
        }
        return {k: v for k, v in out.items() if v}
    return {}


def search(client: PoliteClient, since: date, until: date) -> list[dict[str, Any]]:
    datos = urlencode(
        {"palabra": "licitación", "fecha_inicio": since.isoformat(), "fecha_fin": until.isoformat()}
    )
    results: list[dict[str, Any]] = []
    for page in range(1, 60):
        payload = client.post_ok(
            API, data={"tipo": "palabra-fecha", "datos": datos, "pagina": page}
        ).json()
        results += payload.get("resultados") or []
        per_page = int(payload.get("resultadosPorPagina") or 10)
        if page * per_page >= int(payload.get("total") or 0):
            break
    return results


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    since = FIRST_DAY if backfill else today - timedelta(days=WINDOW_DAYS)
    return parse_results(search(client, since, today))


def fetch_detail(client: PoliteClient, rec: dict[str, Any]) -> dict[str, Any]:
    from pypdf import PdfReader

    url = rec["url"]
    if url not in _cache:
        raw = client.get_ok(url).content
        raw = raw[raw.find(b"%PDF") :] if b"%PDF" in raw else raw
        reader = PdfReader(io.BytesIO(raw))
        _cache[url] = "\n".join((p.extract_text() or "") for p in reader.pages)
    return parse_pdf_text(_cache[url], rec["numero"])
