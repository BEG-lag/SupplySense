"""León: fragmento HTML del listado de licitaciones y calendario de las bases."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from urllib.parse import parse_qs

import httpx
import pytest

from supplysense.http import PoliteClient
from supplysense.sources import leon

FIX = Path(__file__).parent / "fixtures"
TODAY = date(2026, 12, 16)

# Fragmento de la primera página de las bases de DGRMYSG-LPN-040/2026 (pypdf).
BASES = (
    "MUNICIPIO DE LEÓN LICITACIÓN PÚBLICA NACIONAL PRESENCIAL N°DGRMYSG-LPN-040/2026 PRIMERA "
    "CONVOCATORIA N° DE LICITACIÓN CONCEPTO COSTO DE BASES VISITA EN SITIO JUNTA DE ACLARACIONES "
    "ACTO DE APERTURA DE PROPUESTAS NOTIFICACIÓN DE FALLO DGRMYSG-LPN- 040/2026 Adquisición de "
    "unidad de almacenamiento de datos, servidor especializado y video Wall para varias unidades "
    "responsables del Municipio de León, Guanajuato, en su primera convocatoria $3,000.00 02 de "
    "diciembre de 2026 a las 10:00 horas 11 de diciembre de 2026 a las 12:00 horas 15 de "
    "diciembre de 2026 a las 10:00 horas 22 de enero de 2027 a las 12:00 horas ATENTAMENTE: El "
    "Comité de Adquisiciones"
)


def page() -> str:
    return (FIX / "leon_pagina.html").read_text(encoding="utf-8")


def client_for(handler) -> PoliteClient:
    return PoliteClient(min_interval=0, retries=0, transport=httpx.MockTransport(handler))


def test_rows_give_number_object_opening_and_bases():
    recs = {r["id"]: r for r in leon.parse_page(page())}
    # La subasta de venta (SPN) no es una compra; lo de 2024 queda fuera.
    assert set(recs) == {"leon:592", "leon:591", "leon:567"}
    servers = recs["leon:592"]
    assert servers["numero"] == "DGRMYSG-LPN-040/2026"
    assert servers["fuente_id"] == 592
    # "PRESENTARLAS EL DÍA 15 DE DICIEMBRE DE 2026 HASTA LAS 09:00 HORAS, … SE PROCEDERÁ A SU
    # APERTURA A LAS 10:00 HORAS"
    assert servers["apertura"] == "2026-12-15T10:00:00"
    assert (
        servers["url"]
        == "https://leon.gob.mx/modulos/licitaciones/documento.php?id=592&tipo=teso_bases"
    )
    assert (servers["tipo_procedimiento"], servers["caracter"]) == (
        "Licitación pública",
        "Nacional",
    )
    assert (servers["estatus"], servers["comprador"]) == ("abierta", "Municipio de León")
    assert (servers["entidad"], servers["orden_gobierno"]) == ("Guanajuato", "Municipal")
    license_ = recs["leon:591"]
    # Sin el encabezado repetido "LICITACIÓN PÚBLICA NACIONAL PRESENCIAL DGRMYSG-LPN-041/2026".
    assert license_["titulo"].startswith("CONTRATACIÓN DEL SERVICIO DE RENOVACIÓN")
    assert (
        license_["unidad"]
        == "DIRECCIÓN GENERAL DE TECNOLOGÍAS DE LA INFORMACIÓN Y GOBIERNO DIGITAL"
    )
    assert license_["tipo_contratacion"] == "Servicios"
    cleaning = recs["leon:567"]
    assert cleaning["numero"] == "DGRMYSG-LPL-019/2026"  # "DGRMYSG-LPL-019/2026 SEGUNDA"
    assert cleaning["descripcion"] == "Segunda convocatoria"
    assert cleaning["caracter"] == "Local"
    # "… EL DÍA JUEVES 28 DE MAYO DEL AÑO 2026 A LAS 09:30 HORAS"
    assert cleaning["apertura"] == "2026-05-28T09:30:00"
    older = {r["id"] for r in leon.parse_page(page(), min_year=2024)}
    assert older == {"leon:592", "leon:591", "leon:567", "leon:500"}


def test_daily_reads_three_pages_and_backfill_stops_at_2024():
    calls = []
    only_2024 = page().split("<tr>", 1)[0] + "</table>"  # sin renglones de 2025 en adelante

    def handler(request: httpx.Request) -> httpx.Response:
        form = parse_qs(request.content.decode())
        calls.append((request.method, form["pagina"][0], form["formulario"][0]))
        return httpx.Response(200, text=page() if form["pagina"][0] in ("1", "2", "3") else "")

    with client_for(handler) as client:
        recs = leon.fetch_list(client, TODAY, backfill=False)
        assert calls == [("POST", "1", "1"), ("POST", "2", "1"), ("POST", "3", "1")]
        assert len(recs) == 3  # mismos documentos en las tres páginas
        calls.clear()
        leon.fetch_list(client, TODAY, backfill=True)
    assert [c[1] for c in calls] == ["1", "2", "3", "4"]  # la 4 viene vacía: se detiene
    assert leon.parse_page(only_2024) == []


def test_bases_give_junta_and_fallo():
    assert leon.parse_bases(BASES) == {
        "aclaraciones": "2026-12-11T12:00:00",
        "apertura": "2026-12-15T10:00:00",
        "fallo": "2027-01-22T12:00:00",
    }
    # Sin visita en sitio: tres fechas; la junta también se lee de su párrafo.
    text = (
        "NOTIFICACIÓN DE FALLO DGRMYSG-LPN-041/2026 … $3,000.00 7 de diciembre del 2026 a las "
        "10:00 horas 10 de diciembre del 2026 a las 10:00 horas 19 de enero del 2027 a las 11:00 "
        "horas. 1. Las bases … La Junta de Aclaraciones se llevará a cabo el 7 de diciembre de "
        "2026 a las 10:00 horas, en la Sala de Juntas"
    )
    assert leon.parse_bases(text) == {
        "aclaraciones": "2026-12-07T10:00:00",
        "apertura": "2026-12-10T10:00:00",
        "fallo": "2027-01-19T11:00:00",
    }


def test_detail_that_is_not_a_pdf_is_skipped_not_fatal():
    rec = leon.parse_page(page())[0]
    with (
        client_for(lambda r: httpx.Response(200, text="<html>error</html>")) as client,
        pytest.raises(ValueError, match="no son un PDF"),
    ):
        leon.fetch_detail(client, rec)
