"""Lectores de Durango, Zacatecas, Colima, Baja California Sur, Baja California, Yucatán y
Michoacán, probados con muestras reales recortadas. Las muestras no traen nombres, correos ni
teléfonos de servidores públicos (donde los había dicen [OMITIDO])."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import httpx

from supplysense.http import PoliteClient
from supplysense.sources import (
    baja_california,
    bcs,
    colima,
    durango,
    michoacan,
    yucatan,
    zacatecas,
)

FIXTURES = Path(__file__).parent / "fixtures"
TODAY = date(2026, 12, 2)


def read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def mock_client(handler) -> PoliteClient:
    return PoliteClient(min_interval=0, retries=0, transport=httpx.MockTransport(handler))


def test_durango_list_types_and_federal_filter():
    recs = {r["id"]: r for r in durango.parse_list(read("durango_lista.html"))}
    # La de la UJED trae número de control federal (LA-UJED-FAM-…): ya viene de ComprasMX.
    assert all("UJED" not in r["numero"] for r in recs.values())
    assert len(recs) == 6
    lp = recs["dgo:10624"]
    assert lp["numero"] == "LP/E/SFyA/045/2026"
    assert lp["titulo"].startswith("MANTENIMIENTO DE INMUEBLES DE LA SECRETARIA GENERAL")
    assert lp["comprador"] == "Secretaría de Finanzas y de Administración"
    assert lp["tipo_procedimiento"] == "Licitación pública"
    assert (lp["estatus"], lp["publicado"], lp["orden_gobierno"]) == (
        "abierta",
        "2026-11-26",
        "GEM",
    )
    assert lp["url"].endswith("/consulta/ProcedimientosDeContratacion/10624")
    direct = recs["dgo:10633"]
    assert (direct["tipo_procedimiento"], direct["estatus"]) == (
        "Adjudicación directa",
        "concluida",
    )
    assert '""' not in direct["titulo"]
    assert recs["dgo:9324"]["orden_gobierno"] == "Municipal"
    assert recs["dgo:9324"]["tipo_procedimiento"] == "Invitación restringida"
    assert recs["dgo:755"]["publicado"] is None  # 2000-03-19 es basura


def test_durango_detail_dates():
    assert durango.parse_detail(read("durango_detalle.html")) == {
        "unidad": "DIR. DE REC. MAT. DE LA SUBSECRETARIA DE ADMON. DE LA S.F.A.",
        "tipo_contratacion": "Adquisiciones/Servicios",
        "caracter": "Nacional",
        "aclaraciones": "2026-12-01T12:00:00",
        "apertura": "2026-12-08T11:00:00",
        "fallo": "2026-12-11T12:00:00",
    }


def test_zacatecas_open_closed_and_detail():
    active = {r["id"]: r for r in zacatecas.parse_list(read("zacatecas_activas.html"))}
    assert len(active) == 9
    rec = active["zac:2485"]
    assert rec["numero"] == "SAD-932079957-35-2026"  # sin el espacio del portal
    assert rec["comprador"] == "Secretaría de Administración"
    assert rec["titulo"].startswith("ADQUISICIÓN DE 17 PAQUETES DE EQUIPAMIENTO")
    assert (rec["publicado"], rec["registro"]) == ("2026-11-27", "2026-12-03")
    assert rec["estatus"] == "abierta"
    assert rec["estatus_oficial"] is True
    assert active["zac:2491"]["tipo_contratacion"] == "Obra pública"

    closed = {r["id"]: r for r in zacatecas.parse_list(read("zacatecas_historial.html"))}
    assert "zac:2362" not in closed  # IA-932063953-SOP043-2026: prefijo federal
    assert closed["zac:2481"]["estatus_fuente"] == "Convocatoria cerrada"
    assert "estatus_oficial" not in closed["zac:2481"]
    assert closed["zac:2495"]["tipo_procedimiento"] == "Invitación restringida"
    assert closed["zac:672"]["publicado"] == "2020-02-04"  # la de 01/01/2000 no se usa

    assert zacatecas.parse_detail(read("zacatecas_detalle.html")) == {
        "titulo": rec["titulo"],
        "registro": "2026-12-03T16:00:00",  # 04:00 pm
        "aclaraciones": "2026-12-04T10:00:00",
        "apertura": "2026-12-14T10:00:00",
        "fallo": "2026-12-16T10:00:00",
    }
    assert zacatecas.long_date("sábado, 1 de enero de 2000, 12:00 am") is None
    assert zacatecas.long_date("lunes, 31 de agosto de 2026, 12:15 pm") == "2026-08-31T12:15:00"


def test_colima_status_buyers_and_federal_filter():
    current = {r["id"]: r for r in colima.parse_rows(read("colima_lista.html"))}
    # 14 filas en proceso: las 8 del INCOIFED con número LO- son federales.
    assert len(current) == 6
    assert all(not r["numero"].startswith("LO-") for r in current.values())
    rec = current["col:770"]
    assert rec["numero"] == "06002-026-26"
    assert rec["comprador"] == "Secretaría de Planeación, Finanzas y Administración"
    assert rec["unidad"].startswith("DIRECCIÓN DE SERVICIOS GENERALES")
    assert rec["titulo"].startswith("CONTRATACIÓN DEL SERVICIO DE LIMPIEZA DE OFICINAS")
    assert (rec["estatus"], rec["apertura"]) == ("abierta", "2026-12-01T12:00:00")
    assert rec["url"] == "https://secop.col.gob.mx/secop/detalle_licitacion/Nzcw"
    assert current["col:768"]["apertura"] == "2026-11-25"  # 00:00:00: solo el día

    done = {
        r["id"]: r for r in colima.parse_rows(json.loads(read("colima_concluidas.json"))["html"])
    }
    assert all(r["estatus"] == "concluida" for r in done.values())
    assert not any(r["numero"].startswith(("LA-", "LO-", ".")) for r in done.values())
    assert done["col:598"]["numero"] == "06007-010-25"  # sin "No."
    assert done["col:657"]["orden_gobierno"] == "Municipal"  # CIAPACOV es intermunicipal

    detail = colima.parse_detail(read("colima_detalle.html"))
    assert detail["registro"] == "2026-11-24T11:00:00"
    assert detail["aclaraciones"] == "2026-11-24T12:00:00"
    assert detail["apertura"] == "2026-12-01T12:00:00"
    assert "fallo" not in detail  # el portal dice 07/11/2026, antes de la apertura


def test_bcs_posts_page_and_convocatoria():
    recs = {r["id"]: r for r in bcs.parse_posts(json.loads(read("bcs_licitaciones.json")))}
    assert recs["bcs:26913"]["numero"] == "LPA-000000014-264-2026"
    assert recs["bcs:26913"]["titulo"] == "Adquisición de Vehículo Terrestre Nuevo"
    assert recs["bcs:26913"]["publicado"] == "2026-11-25"
    assert recs["bcs:26936"]["numero"] is None  # el título no lo trae: lo da el detalle
    assert recs["bcs:26936"]["comprador"] == "Secretaría de Finanzas y Administración"
    assert bcs.parse_page(read("bcs_licitacion.html")) == {
        "numero": "LPA-000000014-279-2026",
        "pdf": "https://finanzas.bcs.gob.mx/wp-content/uploads/licitaciones/2026/"
        "LPA-000000014-279-2026.pdf",
    }
    out = bcs.parse_text(read("bcs_convocatoria.txt"))
    assert out["numero"] == "LPA-000000014-279-2026"
    assert out["titulo"].startswith("Adquisición de Material de Construcción")
    assert out["unidad"] == "Secretaría de Educación Pública en el Estado de Baja California Sur"
    assert (out["publicado"], out["registro"]) == ("2026-11-30", "2026-12-09")
    assert out["aclaraciones"] == "2026-12-09T14:00:00"
    assert out["apertura"] == "2026-12-15T14:00:00"
    assert out["apertura_economica"] == "2026-12-18T14:00:00"
    assert out["fallo"] == "2026-12-23"
    assert out["ley"] == bcs.LAW
    assert "OMITID" not in json.dumps(out)
    # "01 diciembre del 2026", sin "de".
    other = bcs.parse_text(read("bcs_convocatoria_264.txt"))
    assert (other["registro"], other["aclaraciones"]) == ("2026-12-01", "2026-12-01T11:00:00")
    assert other["fallo"] == "2026-12-16"


def test_bcs_detail_reads_page_then_pdf(monkeypatch):
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        if request.url.path.endswith(".pdf"):
            return httpx.Response(200, content=b"%PDF-1.4")
        return httpx.Response(200, text=read("bcs_licitacion.html"))

    monkeypatch.setattr(bcs, "pdf_text", lambda data: read("bcs_convocatoria.txt"))
    rec = bcs.parse_posts(json.loads(read("bcs_licitaciones.json")))[0]
    with mock_client(handler) as client:
        out = bcs.fetch_detail(client, rec)
    assert seen[1] == "/wp-content/uploads/licitaciones/2026/LPA-000000014-279-2026.pdf"
    assert out["numero"] == "LPA-000000014-279-2026"
    assert "publicado" not in out  # la del portal manda
    assert set(out) <= set(bcs.DETAIL_FIELDS)


def test_baja_california_list_and_detail_without_contact():
    recs = baja_california.parse_list(json.loads(read("baja_california_lista.json")))
    assert len(recs) == 6  # las dos con número LA-… (tipoId 2, federal) se descartan
    rec = recs[0]
    assert rec["id"] == "bc:202600000857"
    assert rec["numero"] == "32065001-120-2026"
    assert rec["comprador"] == "OFICIALÍA MAYOR DE GOBIERNO"
    assert (rec["caracter"], rec["publicado"], rec["estatus"]) == (
        "Regional",
        "2026-11-27",
        "abierta",
    )
    assert not rec["titulo"].endswith("...")
    assert rec["url"].endswith("/VerDetalle?folio=32065001-120-2026")
    detail = baja_california.parse_detail(read("baja_california_detalle.html"))
    assert detail == {
        "titulo": "ADQUISICIÓN DE SOLUCIÓN INTEGRAL DE TELEFONÍA IP PARA LA SECRETARÍA DE "
        "SEGURIDAD CIUDADANA DEL ESTADO DE BAJA CALIFORNIA",
        "aclaraciones": "2026-12-01T13:00:00",
        "apertura": "2026-12-08T11:00:00",
        "apertura_economica": "2026-12-10T12:30:00",
        "fallo": "2026-12-11T12:00:00",
    }


def test_yucatan_current_yearly_and_federal():
    current = yucatan.parse_current(json.loads(read("yucatan_en_proceso.json")))
    assert len(current) == 6  # la LA-90-Z29-… es de recurso federal
    yearly = yucatan.parse_year(json.loads(read("yucatan_anual.json")))
    recs = {r["id"]: r for r in yucatan.merge(current, yearly)}
    assert not any(k.startswith("yuc:LA-") for k in recs)
    rec = recs["yuc:CULTUR-LIC-SEGUROS-06-2026"]
    assert rec["numero"] == "CULTUR-LIC-SEGUROS-06/2026"
    assert rec["comprador"].startswith("PATRONATO DE LAS UNIDADES DE SERVICIOS CULTURALES")
    assert rec["estatus"] == "abierta"
    assert (rec["publicado"], rec["registro"]) == ("2026-12-01", "2026-12-03")
    assert (rec["aclaraciones"], rec["apertura"], rec["fallo"]) == (
        "2026-12-04",
        "2026-12-09",
        "2026-12-11",
    )
    assert rec["url"].endswith("/diarios/2026/2026-12-01_1.pdf")
    # Fuera de "en proceso": ya hubo fallo.
    assert recs["yuc:COBAY-DA-COMPUTADORAS-04-2026"]["estatus"] == "concluida"
    # Publicada dos veces: primera fecha, liga del Diario Oficial.
    twice = recs["yuc:HCPY-LP-YUC-MEDICAMENTOS-01-2026"]
    assert twice["publicado"] == "2026-05-21"
    assert twice["url"].endswith("2026-05-27_1.pdf")
    assert "OMITIDO" not in json.dumps(recs, ensure_ascii=False)
    # Si la lista en proceso viene vacía no se concluye nada.
    assert {r["estatus"] for r in yucatan.merge([], yearly)} == {"abierta"}


def test_yucatan_fetch_list_two_requests():
    bodies = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        if request.url.path.endswith("listadoConvocatoriasGenv2"):
            return httpx.Response(200, text=read("yucatan_en_proceso.json"))
        return httpx.Response(200, text=read("yucatan_anual.json"))

    with mock_client(handler) as client:
        recs = yucatan.fetch_list(client, TODAY, backfill=False)
    assert bodies[1] == {"iAnio": 2026, "sNumConvocatoria": ""}
    assert len(bodies) == 2
    assert len(recs) == 9


def test_michoacan_open_sale_federal_types_and_paging():
    payload = json.loads(read("michoacan_pagina.json"))
    recs, pages = michoacan.parse_page(payload)
    assert pages == 12
    by_number = {r["numero"]: r for r in recs}
    # Invitaciones "Nacional Electrónica" y la LPN usan nomenclatura federal: se descartan.
    assert not any("-INE-" in n or "-LPN-" in n for n in by_number)
    rec = by_number["CADPE-EM-LPE-142/2026"]
    assert rec["id"] == "mich:1930"
    assert rec["titulo"] == "SEGUROS DE BIENES PATRIMONIALES."
    assert rec["comprador"] == "SECRETARIA DE FINANZAS Y ADMINISTRACION"
    assert (rec["estatus"], rec["estatus_oficial"]) == ("abierta", True)
    assert rec["url"] == michoacan.PORTAL
    closed = by_number["CADPE-EM-LPE-138/2026"]
    assert closed["estatus"] == "en_evaluacion"
    assert "estatus_oficial" not in closed
    second = by_number["CADPE-EM-CP-004/2026"]
    assert second["titulo"].startswith("PRODUCTOS ALIMENTICIOS")  # sin "Nº … (…)"

    bodies = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(200, text=read("michoacan_pagina.json"))

    with mock_client(handler) as client:
        michoacan.fetch_list(client, TODAY, backfill=False)
    assert [b["page"] for b in bodies] == [1, 2, 3]
    assert all(b["size"] == 20 and b["filters"] == {} for b in bodies)
