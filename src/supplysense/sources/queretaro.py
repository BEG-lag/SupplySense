"""Querétaro: Comisión Estatal de Infraestructura (CEI), ceiqro.queretaro.gob.mx.

El portal de compras del gobierno prohíbe la lectura automática en su robots.txt y se respeta;
el Periódico Oficial (La Sombra de Arteaga) no publica convocatorias. La CEI, en su propio
sitio (robots.txt sin restricciones), publica en JSON el año completo:

* Obra pública: POST ``adminweb/controllers/resultadoslicitaciones-controller.php`` con
  ``opcion=5&ejercicio=AAAA``. Cada registro liga al PDF de la convocatoria (una página, con
  texto): objeto entre comillas, venta de bases, visita, junta, apertura técnica y económica y
  fallo.
* Adquisiciones: POST ``licitaciones-controller.php`` con los mismos parámetros. La
  descripción trae tipo, número y objeto; el PDF es la imagen del aviso en el periódico.

Solo se siguen ligas a PDF (en 2025 la lista ligó un archivo .php que no es documento) y no se
guarda el campo ``usuario`` (logins del personal). Sin ganador ni monto.
"""

from __future__ import annotations

import io
import re
from datetime import date
from typing import Any
from urllib.parse import quote

from ..dates import recent_years
from ..http import PoliteClient
from ..text import clean

CEI = "https://ceiqro.queretaro.gob.mx/adminweb/"
BUYER = "Comisión Estatal de Infraestructura de Querétaro"
FIRST_YEAR = 2025
DETAIL_UNDATED = True
DETAIL_FIELDS = ("titulo", "publicado", "registro", "aclaraciones", "apertura", "fallo")
MONTHS = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
    "agosto": 8, "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
}  # fmt: skip
_DATE = re.compile(r"(\d{1,2})\s+de\s+([a-záéíóú]+)\s+de\s+(\d{4})", re.I)
_ADQ = re.compile(
    r"^(LICITACI[ÓO]N P[ÚU]BLICA \w+|INVITACI[ÓO]N RESTRINGIDA)\s+N[ÚU]MERO\s+([\d/]+)", re.I
)


def _day(d: str, month: str, y: str) -> str | None:
    n = MONTHS.get(month.lower())
    if not n:
        return None
    try:
        return date(int(y), n, int(d)).isoformat()
    except ValueError:
        return None


def parse_obra(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    records = []
    for item in items:
        link = item.get("link") or ""
        if not link.lower().endswith(".pdf"):
            continue
        stem = link.rsplit("/", 1)[-1][:-4]
        parts = [p for p in re.split(r"[ -]+", stem) if p]
        numero = (
            "/".join([*parts[:1], " ".join(parts[1:-2]), *parts[-2:]]) if len(parts) > 3 else stem
        )
        records.append(
            {
                "id": f"qro:{numero}",
                "fuente": "queretaro",
                "fuente_id": item.get("resultadoId"),
                "numero": numero,
                "titulo": f"Obra pública {numero}",
                "comprador": BUYER,
                "entidad": "Querétaro",
                "orden_gobierno": "GEM",
                "tipo_procedimiento": "Licitación pública",
                "tipo_contratacion": "Obra pública",
                "estatus_fuente": clean(item.get("periodo")),
                "estatus": "abierta",
                "url": CEI + quote(link),
            }
        )
    return records


def parse_adquisiciones(items: list[dict[str, Any]], today: date) -> list[dict[str, Any]]:
    current = next(m for m, n in MONTHS.items() if n == today.month).upper()
    records = []
    for item in items:
        desc = clean(item.get("descripcion")) or ""
        m = _ADQ.search(desc)
        if not m:
            continue
        restricted = m.group(1).upper().startswith("INVITACI")
        numero = f"CEI-{'IR' if restricted else 'LP'}-{m.group(2)}"
        objeto = re.search(r"[“\"](.+?)[”\"]", desc)
        link = item.get("link") or ""
        same_month = (clean(item.get("mes")) or "").upper() == current and str(
            item.get("ejercicio")
        ) == str(today.year)
        records.append(
            {
                "id": f"qro:{numero}",
                "fuente": "queretaro",
                "fuente_id": item.get("convocatoriaId"),
                "numero": numero,
                "titulo": (objeto.group(1).strip(" .") if objeto else desc) or numero,
                "comprador": BUYER,
                "entidad": "Querétaro",
                "orden_gobierno": "GEM",
                "tipo_procedimiento": "Invitación restringida"
                if restricted
                else "Licitación pública",
                "tipo_contratacion": "Adquisiciones",
                "estatus_fuente": clean(item.get("mes")),
                "estatus": "abierta" if same_month else "en_evaluacion",
                "url": CEI + quote(link) if link.lower().endswith(".pdf") else CEI,
            }
        )
    return records


def parse_obra_pdf(text: str) -> dict[str, Any]:
    flat = re.sub(r"\s+", " ", text)
    out: dict[str, Any] = {}
    obj = re.search(r"obra p[úu]blica:\s*[“\"](.+?)[”\"]", flat, re.I)
    if obj:
        out["titulo"] = obj.group(1).strip(" .")
    start = flat.lower().find("de conformidad con lo siguiente")
    end = flat.lower().find("el plazo de ejecuci", start)
    table = flat[start : end if end > start else start + 1500] if start >= 0 else ""
    days = [d for d in (_day(*m) for m in _DATE.findall(table)) if d]
    # Orden de la tabla: fin de venta de bases, visita, junta, apertura técnica, económica, fallo.
    for key, i in (("registro", 0), ("aclaraciones", 2), ("apertura", 3), ("fallo", 5)):
        if len(days) > i:
            out[key] = days[i]
    pub = re.search(r"Quer[ée]taro, Qro\., a\s+(\d{1,2})\s+de\s+([a-záéíóú]+)\s+de\s+(\d{4})", flat)
    if pub:
        out["publicado"] = _day(*pub.groups())
    return {k: v for k, v in out.items() if v}


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    years = range(FIRST_YEAR, today.year + 1) if backfill else recent_years(today)
    records: dict[str, dict[str, Any]] = {}
    for year in years:
        params = {"opcion": 5, "ejercicio": year}
        obra = client.post_ok(
            CEI + "controllers/resultadoslicitaciones-controller.php", data=params
        )
        adq = client.post_ok(CEI + "controllers/licitaciones-controller.php", data=params)
        for rec in parse_obra(obra.json()) + parse_adquisiciones(adq.json(), today):
            records[rec["id"]] = rec
    return list(records.values())


def fetch_detail(client: PoliteClient, rec: dict[str, Any]) -> dict[str, Any]:
    from pypdf import PdfReader

    if rec.get("tipo_contratacion") != "Obra pública":
        return {}  # el aviso de adquisiciones es una imagen
    reader = PdfReader(io.BytesIO(client.get_ok(rec["url"]).content))
    return parse_obra_pdf("\n".join((p.extract_text() or "") for p in reader.pages[:3]))
