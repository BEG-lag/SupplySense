"""Chihuahua: Portal de Contrataciones Abiertas de la Secretaría de la Función Pública
(contrataciones.chihuahua.gob.mx), compras con recursos estatales de 215 entes: dependencias,
organismos, autónomos y municipios (Juárez incluido).

Es Django: ``GET /`` da el token CSRF y el mismo formulario de búsqueda, enviado a ``/exportar/``,
devuelve un Excel 97 (``Procedimientos.xls``) con 42 columnas: fechas de publicación, junta,
apertura y fallo con hora, costo, cancelación, estatus, desierta y, por cada contrato, número,
monto y proveedor. Una fila por contrato: se agrupan por procedimiento. El estatus "Vigente" del
portal no se actualiza; el sitio lo calcula con las fechas.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

import xlrd

from ..http import FetchError, PoliteClient
from ..text import clean

BASE = "https://contrataciones.chihuahua.gob.mx"
TYPES = {"1": "Licitación pública", "2": "Invitación a cuando menos tres"}
_TOKEN = re.compile(r'name="csrfmiddlewaretoken"[^>]*value="([^"]+)"')
_ID = re.compile(r"/licitaciones/(\d+)/")
COLUMNS = {
    "numero": "Número de procedimiento",
    "contratante": "Ente público contratante",
    "solicitante": "Ente público solicitante",
    "tipo": "Tipo procedimiento",
    "materia": "Materia",
    "concepto": "Concepto de contratacion",
    "publicado": "Fecha de publicación de la convocatoria",
    "junta": "Fecha de junta de aclaraciones",
    "junta_hora": "Hora junta de aclaraciones",
    "apertura": "Fecha de apertura de propuestas",
    "apertura_hora": "Hora apertura de propuestas",
    "fallo": "Fecha de fallo",
    "fallo_hora": "Hora de fallo",
    "cancelado": "Cancelado",
    "estatus": "Estatus",
    "contrato": "Número de contrato",
    "firma": "Fecha de firma del contrato",
    "monto": "Monto del contrato/Monto máximo del contrato",
    "nombre": "Nombre proveedor o contratista",
    "apellido1": "Primer apellido proveedor o contratista",
    "apellido2": "Segundo apellido proveedor o contratista",
    "razon": "Razón social",
    "url": "URL",
    "desierta": "Desierta",
    "descripcion": "Descripción del procedimiento",
}


def _date(value: Any, datemode: int) -> str | None:
    """Fecha de Excel (número de serie) o texto dd/mm/aaaa → ISO."""
    if isinstance(value, float) and value > 1000:
        y, m, d, *_ = xlrd.xldate_as_tuple(value, datemode)
        return date(y, m, d).isoformat()
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", str(value))
    if m:
        try:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
        except ValueError:
            return None
    return None


def _when(day: str | None, hour: Any) -> str | None:
    if not day:
        return None
    m = re.match(r"^\s*(\d{1,2}):(\d{2})", str(hour or ""))
    return f"{day}T{int(m.group(1)):02d}:{m.group(2)}:00" if m else day


def _amount(value: Any) -> float | None:
    try:
        number = float(str(value).replace(",", "").replace("$", "").strip())
    except ValueError:
        return None
    return number if number > 0 else None


def _getter(row: list[Any], col: dict[str, int]) -> Any:
    return lambda key: row[col[key]] if key in col else ""


def parse_xls(data: bytes) -> list[dict[str, Any]]:
    book = xlrd.open_workbook(file_contents=data)
    sheet = book.sheet_by_index(0)
    header = [str(c.value).strip() for c in sheet.row(0)]
    col = {k: header.index(v) for k, v in COLUMNS.items() if v in header}
    records: dict[str, dict[str, Any]] = {}
    for i in range(1, sheet.nrows):
        row = sheet.row_values(i)
        get = _getter(row, col)
        url = str(get("url")).strip()
        m = _ID.search(url)
        numero = clean(str(get("numero")))
        if not m or not numero:
            continue
        rid = f"chih:{m.group(1)}"
        rec = records.get(rid)
        if rec is None:
            published = _date(get("publicado"), book.datemode)
            titulo = clean(str(get("descripcion"))) or clean(str(get("concepto"))) or numero
            contratante = clean(str(get("contratante")))
            solicitante = clean(str(get("solicitante")))
            raw_status = clean(str(get("estatus"))) or ""
            if str(get("cancelado")).strip().lower().startswith("s"):
                estatus = "cancelada"
            elif str(get("desierta")).strip().upper().startswith("S"):
                estatus = "desierta"
            elif raw_status.lower() == "terminado":
                estatus = "concluida"
            else:
                estatus = "abierta"  # el sitio decide con las fechas
            rec = {
                "id": rid,
                "fuente": "chihuahua",
                "fuente_id": int(m.group(1)),
                "numero": numero,
                "titulo": titulo,
                "comprador": contratante,
                "unidad": solicitante if solicitante and solicitante != contratante else None,
                "entidad": "Chihuahua",
                "orden_gobierno": "Municipal"
                if (contratante or "").startswith("Municipio")
                else "GEM",
                "tipo_procedimiento": clean(str(get("tipo"))),
                "tipo_contratacion": clean(str(get("materia"))),
                "estatus_fuente": raw_status or None,
                "estatus": estatus,
                "publicado": published,
                "aclaraciones": _when(_date(get("junta"), book.datemode), get("junta_hora")),
                "apertura": _when(_date(get("apertura"), book.datemode), get("apertura_hora")),
                "fallo": _when(_date(get("fallo"), book.datemode), get("fallo_hora")),
                "url": url,
            }
            records[rid] = rec
        amount = _amount(get("monto"))
        if amount:
            name = clean(str(get("razon"))) or clean(
                " ".join(str(get(k)) for k in ("nombre", "apellido1", "apellido2"))
            )
            if name:
                winners = rec.setdefault("ganadores", [])
                if name not in winners:
                    winners.append(name)
            rec["monto"] = round((rec.get("monto") or 0) + amount, 2)
            rec["moneda"] = "MXN"
            rec["firma"] = rec.get("firma") or _date(get("firma"), book.datemode)
            if rec["estatus"] in ("abierta", "concluida"):
                rec["estatus"] = "adjudicada"
    return list(records.values())


def fetch(client: PoliteClient, start: date, end: date) -> list[dict[str, Any]]:
    """Licitaciones e invitaciones con fechas del procedimiento entre ``start`` y ``end``."""
    home = client.get_ok(BASE + "/").text
    token = _TOKEN.search(home)
    if not token:
        raise FetchError("Chihuahua: no se encontró el token del formulario")
    records: list[dict[str, Any]] = []
    for tipo in TYPES:
        form = {
            "Unidades_Responsables": "",
            "Tipo_de_Licitaci_n": tipo,
            "Estatus": "-1",
            "num_pricedimineto": "",
            "num_contrato": "",
            "TipoProc": "-1",
            "nom_proveedor": "",
            "concepto_contratacion": "",
            "desc_procedimiento": "",
            "rdFechas": "2",
            "fechainicio": start.strftime("%d/%m/%Y"),
            "fechafin": end.strftime("%d/%m/%Y"),
            "csrfmiddlewaretoken": token.group(1),
        }
        response = client.post_ok(BASE + "/exportar/", data=form, headers={"Referer": BASE + "/"})
        if not response.content.startswith(b"\xd0\xcf\x11\xe0"):  # Excel 97 (OLE)
            raise FetchError("Chihuahua: la exportación no devolvió un Excel")
        records += parse_xls(response.content)
    return records


def window(today: date, backfill: bool) -> tuple[date, date]:
    """Diario: lo de los últimos 120 días y lo programado a 60; carga inicial: desde 2025."""
    start = date(today.year - 1, 1, 1) if backfill else today - timedelta(days=120)
    return start, today + timedelta(days=60)
