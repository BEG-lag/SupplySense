"""Tamaulipas: convocatorias de licitación en el Periódico Oficial del Estado.

El portal de compras tiene CAPTCHA y el de Obras Públicas una verificación anti-robots: no se
leen. El Periódico Oficial (po.tamaulipas.gob.mx, WordPress) publica con texto las
convocatorias de Administración, Obras Públicas, DIF, ITIFE, el Poder Judicial y varios
ayuntamientos. ``/archivo/?mes=M&año=AAAA`` liga los ejemplares del mes
(``wp-content/uploads/AAAA/MM/cli-NNN-DDMMAA.pdf`` y extraordinarios ``cli-Ext-No.NN-…``).

El sumario de cada ejemplar (primeras páginas, leído conservando el acomodo) agrupa las
publicaciones por convocante, en un renglón en mayúsculas, y cada entrada termina con puntos y
el número de página. De las entradas que hablan de licitación salen convocante, números
(LPE-N061-2026, DA-REY-RFI-001-2026-LP…) y objeto. Las convocatorias de la Secretaría de
Administración no traen número de licitación en el sumario: se arma como ``57062002-044-2026``
con el número de convocatoria, y sus fechas (junta, aperturas, fallo) salen del cuerpo.
No hay ganador ni monto.
"""

from __future__ import annotations

import io
import re
from datetime import date, timedelta
from typing import Any

from ..http import FetchError, PoliteClient
from ..text import clean

BASE = "https://po.tamaulipas.gob.mx/"
MONTHS = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
    "agosto": 8, "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
}  # fmt: skip
BACKFILL_MONTHS = 6
SA_PREFIX = "57062002"
_ISSUE_PDF = re.compile(
    r"https?://po\.tamaulipas\.gob\.mx/wp-content/uploads/\d{4}/\d{2}/cli-(?:\d{3}|Ext-No\.\d+)-\d{6}\.pdf"
)
_DATE = re.compile(r"Victoria, Tam\., \w+ (\d{1,2}) de (\w+) de (\d{4})")
_END = re.compile(r"(?:[.…]{3,}|…)\s*\d+\s*$")
_NUM = re.compile(r"\b(LPE-[NI]\d{3}-\d{4}|[A-Z]{2,}[-A-Z0-9/]*-\d{2,4}(?:-[A-Z]{2,3})?)\b")
_CONV = re.compile(
    r"CONVOCATORIA\s+(?:P[ÚU]BLICA\s+NACIONAL\s+)?(?:N[úu]mero|No\.|N°)?\s*(\d{3})", re.I
)
_QUOTED = re.compile(r"[“\"]([^”\"]{8,})[”\"]")
_FOR = re.compile(
    r"Licitaci[óo]n\s+P[úu]blica\s+(?:Nacional|Internacional|Estatal)[^,]*?\s+para\s+(?:la\s+|el\s+)?"
    r"(.+?)(?:,?\s+solicitad[oa]s?\s+por\s+(?:la\s+|el\s+)?(.+?))?(?:[.…]{3,}|…|$)",
    re.I,
)
_STATE = re.compile(
    r"^(SECRETAR[ÍI]A|O\.P\.D\.|SISTEMA PARA EL DESARROLLO INTEGRAL|INSTITUTO TAMAULIPECO|"
    r"COMISI[ÓO]N ESTATAL|UNIVERSIDAD|INSTITUTO DE PREVISI|PODER JUDICIAL|ÓRGANO DE ADMINISTRACI)"
)
_SKIP = ("CONVOCATORIA", "LICITACI", "FE DE", "ACUERDO", "DECRETO", "CONTIN", "AVISOS", "PERI",
         "SUMARIO", "TAMAULIPAS", "TOMO", "GOBIERNO", "PODER EJECUTIVO", "EDICTO")  # fmt: skip
_NOISE = re.compile(
    r"CONTIN[ÚU]A EN LA SIGUIENTE|^P[áa]gina \d+|Victoria, Tam\.,.*Peri[óo]dico Oficial"
)
_LIC_NO = re.compile(r"Licitaci[óo]n\s+No\.?\s*([A-Z0-9][A-Z0-9\-/]{5,})", re.I)
_FOR2 = re.compile(
    r",\s*para\s+(?:la\s+|el\s+)?(.+?)\.\s+(?:Para el ejercicio[^.]*\.\s+)?Licitaci", re.I
)
_BODY_DATE = re.compile(r"(\d{1,2})\s+DE\s+([A-ZÁÉÍÓÚa-záéíóú]+)\s+(?:DEL?\s+)?(20\d{2})", re.I)


def issue_urls(page: str) -> list[str]:
    return sorted({u.replace("http://", "https://") for u in _ISSUE_PDF.findall(page)})


def _published(text: str) -> str | None:
    m = _DATE.search(text)
    month = MONTHS.get(m.group(2).lower()) if m else None
    if not m or not month:
        return None
    try:
        return date(int(m.group(3)), month, int(m.group(1))).isoformat()
    except ValueError:
        return None


def parse_summary(text: str, url: str) -> list[dict[str, Any]]:
    """Licitaciones del sumario de un ejemplar (texto con acomodo)."""
    published = _published(text)
    year = (published or "")[:4]
    records: list[dict[str, Any]] = []
    head: str | None = None
    buf: list[str] = []
    start = text.find("SUMARIO")
    for line in text[start if start >= 0 else 0 :].splitlines():
        st = line.strip()
        if not st or _NOISE.search(st):
            continue
        heading = (
            st.isupper()
            and len(st) < 130
            and not _END.search(st)
            and not re.search(r"\.{3,}|…|\d+-\d", st)
            and not st.startswith(_SKIP)
        )
        if heading:
            head, buf = re.sub(r"\s+", " ", st), []
            continue
        buf.append(st)
        if not _END.search(st):
            continue
        entry = re.sub(r"\s+", " ", " ".join(buf))
        entry = re.sub(r"(?<=[A-Z0-9])-\s+(?=[A-Z0-9])", "-", entry)  # "DA- REY-…" partido
        buf = []
        if not re.search(r"licitaci", entry, re.I) or re.search(r"fe de erratas", entry, re.I):
            continue
        quoted = _QUOTED.search(entry)
        purpose = _FOR.search(entry)
        purpose2 = _FOR2.search(entry)
        objeto = (
            quoted.group(1)
            if quoted
            else (purpose.group(1) if purpose else (purpose2.group(1) if purpose2 else None))
        )
        labeled = [m.strip("-") for m in _LIC_NO.findall(entry)]
        found = labeled or _NUM.findall(entry)
        numbers = [n for n in dict.fromkeys(found) if any(c.isdigit() for c in n)]
        conv = _CONV.search(entry)
        if not numbers and conv and head and "ADMINISTRACI" in head:
            numbers = [f"{SA_PREFIX}-{conv.group(1)}-{year}"]
        text_entry = re.sub(r"(?:[.…]{3,}|…)\s*\d+$", "", entry).strip()
        for numero in numbers:
            records.append(
                {
                    "id": f"tam:{numero}",
                    "fuente": "tamaulipas",
                    "fuente_id": numero,
                    "numero": numero,
                    "titulo": clean(objeto) or text_entry[:300],
                    "descripcion": text_entry[:600] if objeto else None,
                    "comprador": head or "Gobierno del Estado de Tamaulipas",
                    "unidad": clean(purpose.group(2)) if purpose and purpose.group(2) else None,
                    "entidad": "Tamaulipas",
                    "orden_gobierno": "GEM" if head and _STATE.search(head) else "Municipal",
                    "tipo_procedimiento": "Licitación pública",
                    "estatus_fuente": "Convocatoria publicada",
                    "estatus": "abierta",
                    "publicado": published,
                    "url": url,
                }
            )
    return records


def sa_dates(text: str, convocatoria: str) -> dict[str, str]:
    """Junta, aperturas y fallo de una convocatoria de Administración (cuerpo del ejemplar)."""
    flat = re.sub(r"\s+", " ", text)
    m = re.search(r"N\s?Ú\s?M\s?E\s?R\s?O\s+" + convocatoria + r"\b", flat)
    if not m:
        return {}
    days = []
    for d, month, y in _BODY_DATE.findall(flat[m.end() : m.end() + 4000])[:4]:
        n = MONTHS.get(month.lower())
        if n:
            try:
                days.append(date(int(y), n, int(d)).isoformat())
            except ValueError:
                continue
    out = {}
    if days:
        out["aclaraciones"] = days[0]
    if len(days) > 1:
        out["apertura"] = days[1]
    if len(days) > 3:
        out["fallo"] = days[3]
    return out


def _month_pages(client: PoliteClient, months: list[tuple[int, int]]) -> list[str]:
    urls: list[str] = []
    for year, month in months:
        page = client.get_ok(BASE + "archivo/", params={"mes": month, "año": year}).text
        urls += issue_urls(page)
    return list(dict.fromkeys(urls))


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    from pypdf import PdfReader

    months: list[tuple[int, int]] = []
    span = BACKFILL_MONTHS if backfill else (2 if today.day <= 7 else 1)
    cursor = today.replace(day=1)
    for _ in range(span):
        months.append((cursor.year, cursor.month))
        cursor = (cursor - timedelta(days=1)).replace(day=1)
    records: dict[str, dict[str, Any]] = {}
    for url in _month_pages(client, months):
        try:
            reader = PdfReader(io.BytesIO(client.get_ok(url).content))
        except (FetchError, ValueError):
            continue
        summary = "\n".join(
            (p.extract_text(extraction_mode="layout") or "") for p in reader.pages[:4]
        )
        found = parse_summary(summary, url)
        if not found:
            continue
        body = None
        for rec in found:
            if rec["numero"].startswith(SA_PREFIX + "-"):
                if body is None:
                    body = "\n".join((p.extract_text() or "") for p in reader.pages)
                rec.update(sa_dates(body, rec["numero"].split("-")[1]))
            records.setdefault(rec["id"], rec)
    return list(records.values())
