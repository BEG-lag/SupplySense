"""Aguascalientes: Dirección General de Adquisiciones de la Secretaría de Administración.

Dos páginas ASP.NET con tablas HTML (eservicios2.aguascalientes.gob.mx), solo del año en curso:

* Licitaciones públicas estatales (``/sae/ConvocatoriasAnexos/Default.aspx``): ``GridView1``
  convocatorias en PDF, ``GridView2`` anexos y ``GridView3`` actas (RAR). El texto de cada fila
  es el nombre del archivo ("017- 2026 CONVOCATORIA … objeto.pdf"), que vive en
  ``FormatosConvocatorias/OFMA/``.
* Invitaciones a cuando menos tres (``/solicitudes_cotizacion/``): un PDF por etapa con sufijo
  ``-C`` convocatoria, ``-AJ`` junta, ``-AP`` apertura, ``-F``/``-AF`` fallo.

La etapa sale de los documentos (actas o PDF de apertura y fallo). Lo que sigue abierto se
completa con el PDF de la convocatoria, que tiene texto: objeto, área requirente y el
calendario (publicación, junta, apertura y fallo). El ganador solo está en actas escaneadas.
Como el portal no guarda años anteriores, lo visto se conserva día con día.
"""

from __future__ import annotations

import html
import io
import re
from datetime import date
from typing import Any
from urllib.parse import quote

from ..http import PoliteClient
from ..text import clean

BASE = "https://eservicios2.aguascalientes.gob.mx/"
LP_URL = BASE + "sae/ConvocatoriasAnexos/Default.aspx"
LP_FILES = BASE + "sae/ConvocatoriasAnexos/FormatosConvocatorias/OFMA/"
IM_URL = BASE + "solicitudes_cotizacion/"
IM_FILES = IM_URL + "Solicitudes_Cotizacion/Invitaciones/"
BUYER = "Secretaría de Administración del Estado de Aguascalientes"
DETAIL_UNDATED = True
DETAIL_FIELDS = ("titulo", "unidad", "publicado", "aclaraciones", "apertura", "fallo")
MONTHS = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
    "agosto": 8, "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
}  # fmt: skip
_DATE = r"(\d{1,2})\s+de\s+(" + "|".join(MONTHS) + r")\s+del?\s+(\d{4})"
_LP = re.compile(r"(\d{3})[- _]+(\d{4})")
_IM = re.compile(r"(I[MF])[- _]?0*(\d{1,3})[- _](20\d\d)")
_STAGE = re.compile(r"[- ](C|AJ|AP|AF|F)\s*\.pdf$", re.I)


def grid(page: str, grid_id: str) -> list[str]:
    """Textos (nombres de archivo) de las filas de una GridView."""
    i = page.find(f'id="{grid_id}"')
    if i < 0:
        return []
    segment = page[i : page.find("</table>", i)]
    return [html.unescape(t).strip() for t in re.findall(r"<td>([^<]+)</td>", segment)]


def _record(numero: str, titulo: str, kind: str, estatus: str, fuente: str, url: str | None):
    return {
        "id": f"ags:{numero}",
        "fuente": "aguascalientes",
        "fuente_id": numero,
        "numero": numero,
        "titulo": titulo,
        "comprador": BUYER,
        "entidad": "Aguascalientes",
        "orden_gobierno": "GEM",
        "tipo_procedimiento": kind,
        "estatus_fuente": fuente,
        "estatus": estatus,
        "url": url,
    }


def parse_lp(page: str) -> list[dict[str, Any]]:
    with_minutes = {m.group(1) for f in grid(page, "GridView3") if (m := _LP.match(f))}
    records = []
    for name in grid(page, "GridView1"):
        m = _LP.match(name)
        if not m:
            continue
        seq, year = m.groups()
        plain = name.replace("_", " ")
        cut = re.search(r"DGAD.LEA.N?\d{3}.\d{4}", plain) or re.search(r"CONVOCATORIA", plain)
        short = plain[cut.end() :] if cut else plain[8:]
        short = re.sub(r"\.+pdf$", "", short, flags=re.I).strip(" .-")
        numero = f"DGAD-LEA-N{seq}-{year}"
        minutes = seq in with_minutes
        records.append(
            _record(
                numero,
                short or numero,
                "Licitación pública",
                "en_evaluacion" if minutes else "abierta",
                "Con actas" if minutes else "Sin actas",
                LP_FILES + quote(name),
            )
        )
    return records


def parse_im(page: str) -> list[dict[str, Any]]:
    docs: dict[str, dict[str, str]] = {}
    for name in grid(page, "GridView2"):
        m = _IM.search(name)
        if not m:
            continue
        numero = f"DGAD-{m.group(1)}-{int(m.group(2)):03d}-{m.group(3)}"
        stage = _STAGE.search(name)
        docs.setdefault(numero, {})[stage.group(1).upper() if stage else "OTRO"] = IM_FILES + quote(
            name
        )
    records = []
    for numero, found in docs.items():
        if {"F", "AF"} & found.keys():
            estatus, fuente = "concluida", "Con fallo"
        elif "AP" in found:
            estatus, fuente = "en_evaluacion", "Con acta de apertura"
        else:
            estatus, fuente = "abierta", "Sin acta de apertura"
        records.append(
            _record(
                numero,
                f"Invitación {numero}",
                "Invitación a cuando menos tres personas",
                estatus,
                fuente,
                found.get("C") or next(iter(found.values())),
            )
        )
    return records


def _date(text: str, label: str) -> str | None:
    m = re.search(label + r".{0,400}?" + _DATE, text, re.S | re.I)
    if not m:
        return None
    try:
        return date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1))).isoformat()
    except ValueError:
        return None


def parse_convocatoria(text: str) -> dict[str, Any]:
    plain = re.sub(r"\s+", " ", text)
    obj = re.search(r"N[ÚU]MERO\s+DGAD-\S+\s+(PARA .+?)\s+[ÍI]NDICE", plain)
    i = text.find("CALENDARIO DE EVENTOS")
    calendar = text[i : text.find("IMPEDIMENTOS", i)] if i >= 0 else text
    req = re.search(
        r"REQUERID[OA]S?\s+POR\s+(?:LA\s+|EL\s+)?(.+?)(?:\s+PARA EL|\s+Y CONVOCAD|\.|\s+[ÍI]NDICE)",
        plain,
    )
    out: dict[str, Any] = {
        "publicado": _date(
            calendar, r"(?:Publicaci[oó]n del resumen|Env[ií]o de la\s*I\s*NVITACI)"
        ),
        "aclaraciones": _date(calendar, r"Junta de aclaraciones\.?"),
        "apertura": _date(calendar, r"Apertura de proposiciones\.?"),
        "fallo": _date(calendar, r"Emisi[oó]n y notificaci[oó]n del\s+fallo"),
        "unidad": clean(req.group(1)) if req else None,
    }
    if obj:
        objeto = re.sub(r"^PARA\s+(?:LLEVAR A CABO\s+)?(?:LA|EL|LOS|LAS)?\s*", "", obj.group(1))
        objeto = re.sub(r",?\s+REQUERID[OA]S?\s+POR\s+.*$", "", objeto).strip(" .")
        if objeto:
            out["titulo"] = objeto
    return {k: v for k, v in out.items() if v}


def fetch_list(client: PoliteClient, today: date, backfill: bool) -> list[dict[str, Any]]:
    records = parse_lp(client.get_ok(LP_URL).text) + parse_im(client.get_ok(IM_URL).text)
    return list({r["id"]: r for r in records}.values())


def fetch_detail(client: PoliteClient, rec: dict[str, Any]) -> dict[str, Any]:
    """Solo lo abierto: el PDF de la convocatoria pesa de 0.7 a 1.8 MB."""
    from pypdf import PdfReader

    if rec.get("estatus") != "abierta" or not (rec.get("url") or "").lower().endswith(".pdf"):
        return {}
    reader = PdfReader(io.BytesIO(client.get_ok(rec["url"]).content))
    return parse_convocatoria("\n".join((p.extract_text() or "") for p in reader.pages[:8]))
