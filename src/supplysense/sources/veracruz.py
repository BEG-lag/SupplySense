"""Veracruz: convocatorias en la Gaceta Oficial del Estado (Editora de Gobierno).

El portal de compras tiene CAPTCHA y no se toca. La Gaceta Oficial tiene una "Consulta de
Sumarios" cuyo calendario no pide verificación: POST a
``consulta_publica/funciones_consulta.php`` con ``data[action]=gacetasExtraordinarias`` y un rango
de fechas regresa JSON (aunque diga text/html) con una fila por publicación: número de gaceta,
fecha, folio, sumario, poder y dependencia. Los sumarios existen desde diciembre de 2025.

Se toman las publicaciones de licitación (no las de montos, padrones o becas). El sumario trae
número, objeto y dependencia; el PDF del número extraordinario, con texto, trae límite de
inscripción, junta, apertura y fallo, y se lee una vez para lo reciente. Las invitaciones no se
publican en la Gaceta. Sin ganador ni monto.
"""

from __future__ import annotations

import io
import json
import re
from datetime import date, timedelta
from typing import Any

from ..http import PoliteClient
from ..text import clean

BASE = "https://www.editoraveracruz.gob.mx/"
API = BASE + "consulta_publica/funciones_consulta.php"
PDF = BASE + "sigav2/front/views/cargar_pdf.php?id={}"
FIRST_DAY = date(2025, 12, 1)
WINDOW_DAYS = 45
DETAIL_DAYS = 30
DETAIL_FIELDS = ("registro", "aclaraciones", "apertura", "fallo")
MONTHS = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
    "agosto": 8, "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
}  # fmt: skip
_PURCHASE = re.compile(
    r"LICITACI|CONVOCATORIA P[ÚU]BLICA|S[ÍI]NTESIS DE (?:LA )?CONVOCATORIA", re.I
)
_NOT_PURCHASE = re.compile(
    r"MONTOS|UMBRAL|POLIC|RECLUTAMIENTO|TARIFAS|ACUERDO (?:OPLEV|INE)|BECA|PREMIO|PADR[ÓO]N", re.I
)
_FEDERAL = re.compile(r"\b(?:LA|LO|IA|IO|AA|AO)-\d", re.I)
_NUM_LABEL = re.compile(
    r"(?:\bN[OoÚú](?:M(?:ERO)?)?\.?|\bNO-|P[ÚU]BLICA (?:ESTATAL|NACIONAL))\s+"
    r"([A-Z0-9][\w/\-. ]{3,60}?)\s*,?\s+(?:RELATIV|REFERENTE|DE LA COMISI|DE SERVICIOS)",
    re.I,
)
_NUM = re.compile(
    r"\b((?:LP[NE]|SIOP-PE|UV-LPN|DOSG-LPE|LPE/|LOP/)[A-Z0-9/\-. ]{3,45}?)"
    r"(?=\s+(?:RELATIV|REFERENTE|DE LA|DE SERVICIOS)|,|$)",
    re.I,
)
_OBJECT = re.compile(
    r"(?:RELATIV[OA]S?|REFERENTE)\s+AL?\s+(?:LA\s+|EL\s+|LOS\s+|LAS\s+)?(.+)$", re.I
)
_DATE = r"(\d{1,2}) de (\w+) de (\d{4})"
_FIELDS = {
    "registro": r"L[ií]mite de inscripci[oó]n\s+" + _DATE,
    "aclaraciones": r"Junta de [Aa]claraciones[^\d]{0,60}?" + _DATE,
    "apertura": r"(?:Presentaci[oó]n y apertura de\s+proposiciones:|Apertura de Proposiciones"
    r"[^\d]{0,80}?)\s*" + _DATE,
    "fallo": r"[Ff]allo[^\d]{0,40}?" + _DATE,
}
_cache: dict[str, str] = {}


def _number(sumario: str) -> str | None:
    m = _NUM_LABEL.search(re.sub(r"(?<=[A-Z]) (?=[A-Z] )", "", sumario)) or _NUM.search(sumario)
    if not m:
        return None
    numero = re.sub(r"\s*([-/])\s*", r"\1", m.group(1)).strip(" .")
    return re.sub(r"^(?:N[OoÚú](?:M(?:ERO)?)?\.?|NO-)\s*", "", numero, flags=re.I) or None


def parse_sumarios(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    records: dict[str, dict[str, Any]] = {}
    for item in items:
        sumario = re.sub(r"\s+", " ", item.get("sumario") or "").strip()
        if not _PURCHASE.search(sumario) or _NOT_PURCHASE.search(sumario):
            continue
        if _FEDERAL.search(sumario):
            continue  # con número federal: ya viene de ComprasMX
        numero = _number(sumario) or f"GACETA-{item.get('gaceta_num')}-{item.get('folio')}"
        objeto = _OBJECT.search(sumario)
        buyer = clean(item.get("dependencia")) or clean(item.get("opds"))
        records.setdefault(
            numero,
            {
                "id": f"ver:{numero}",
                "fuente": "veracruz",
                "fuente_id": f"{item.get('id_gaceta')}:{item.get('folio')}",
                "numero": numero,
                "titulo": clean(objeto.group(1)) if objeto else sumario[:300],
                "descripcion": sumario[:600] if objeto else None,
                "comprador": buyer or clean(item.get("publicante")) or "Gobierno de Veracruz",
                "entidad": "Veracruz",
                "orden_gobierno": "Municipal" if item.get("poder") == "Ayuntamientos" else "GEM",
                "tipo_procedimiento": "Licitación pública",
                "estatus_fuente": "Convocatoria publicada",
                "estatus": "abierta",
                "publicado": (item.get("fecha_hora_pub") or "")[:10] or None,
                "url": PDF.format(item.get("id_gaceta")),
            },
        )
    return list(records.values())


def parse_pdf_text(text: str, numero: str) -> dict[str, Any]:
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"(?<=\d) (?=\d)", "", text)  # pypdf parte números: "202 6"
    blocks = re.split(r"(?=No\. de licitaci[oó]n:)", text)
    block = next((b for b in blocks if numero in b), blocks[-1] if len(blocks) > 1 else text)
    out: dict[str, Any] = {}
    for key, pattern in _FIELDS.items():
        m = re.search(pattern, block, re.S)
        if not m:
            continue
        month = MONTHS.get(m.group(2).lower())
        if month:
            try:
                out[key] = date(int(m.group(3)), month, int(m.group(1))).isoformat()
            except ValueError:
                continue
    return out


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    since = FIRST_DAY if backfill else today - timedelta(days=WINDOW_DAYS)
    response = client.post_ok(
        API,
        data={
            "data[action]": "gacetasExtraordinarias",
            "data[fecha_inicio]": since.isoformat(),
            "data[fecha_fin]": today.isoformat(),
        },
        headers={"X-Requested-With": "XMLHttpRequest", "Referer": BASE + "consulta_publica/index"},
    )
    payload = json.loads(response.text)
    items = payload.get("data") or [] if str(payload.get("status")) == "200" else []
    return parse_sumarios(items)


def fetch_detail(client: PoliteClient, rec: dict[str, Any]) -> dict[str, Any]:
    from pypdf import PdfReader

    url = rec["url"]
    if url not in _cache:
        reader = PdfReader(io.BytesIO(client.get_ok(url).content))
        _cache[url] = "\n".join((p.extract_text() or "") for p in reader.pages)
    return parse_pdf_text(_cache[url], rec["numero"])
