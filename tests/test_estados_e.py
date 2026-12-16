"""Chiapas (Oficialía Mayor y SEINFRA) y San Luis Potosí (Periódico Oficial)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import httpx

from supplysense.http import PoliteClient
from supplysense.sources import chiapas, slp

FIXTURES = Path(__file__).parent / "fixtures"
TODAY = date(2026, 12, 15)


def read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_chiapas_om_rows():
    recs = {r["numero"]: r for r in chiapas.parse_om(read("chiapas_om.html"), vigentes=False)}
    assert set(recs) == {"LR/070/2026", "LR/067/2026", "LCPE/006/2026"}
    lr = recs["LR/070/2026"]
    assert lr["titulo"] == "Subsidios a la producción"
    assert lr["tipo_procedimiento"] == "Licitación restringida"
    assert lr["publicado"] == "2026-11-06"
    assert lr["estatus"] == "en_evaluacion"
    assert lr["url"].endswith("DetallesConvocatoria?ConvocatoriaDescr=LR%2F070%2F2026")
    assert recs["LCPE/006/2026"]["tipo_procedimiento"] == "Licitación pública"


def test_chiapas_seinfra_detail():
    rec = chiapas.parse_si(json.loads(read("chiapas_si_detalle.json")), TODAY)
    assert rec["numero"] == "SI-907005975-E9-2026"
    assert rec["titulo"].startswith("ZOOLOGICO MIGUEL ALVAREZ DEL TORO")
    assert rec["aclaraciones"] == "2026-04-22T10:00:00"
    assert rec["apertura"] == "2026-04-28T08:30:00"
    assert rec["estatus"] in {"concluida", "en_evaluacion"}
    assert rec["url"].startswith(chiapas.SI + "DESCARGAS/publicaciones/estatales/2026/E-9/")


def test_chiapas_fetch_reads_recent_details_only():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path.rsplit("/", 1)[-1])
        if "busqueda" in request.url.path:
            return httpx.Response(200, json=json.loads(read("chiapas_si_busqueda.json")))
        if "licitacion.php" in request.url.path:
            return httpx.Response(200, json=json.loads(read("chiapas_si_detalle.json")))
        return httpx.Response(200, text=read("chiapas_om.html"))

    client = PoliteClient(min_interval=0, retries=0, transport=httpx.MockTransport(handler))
    recs = chiapas.fetch_list(client, TODAY, backfill=False)
    assert calls.count("js_php_licitacion.php") == chiapas.DAILY_DETAILS
    assert {r["numero"] for r in recs} >= {"LR/070/2026", "SI-907005975-E9-2026"}


def test_slp_search_numbers_and_buyers():
    recs = slp.parse_search(json.loads(read("slp_busqueda.json")))
    by = {r["numero"]: r for r in recs}
    interapas = by["LP/2026-014"]
    assert interapas["orden_gobierno"] == "Municipal"
    assert interapas["comprador"] == "Organismo Operador de Agua de San Luis Potosí"
    assert interapas["publicado"] == "2026-12-11"
    assert interapas["url"].endswith("/descargar/guest/20376/documento")
    soledad = by["MSDGS-RMPAL-LPE-001-2026"]
    assert soledad["comprador"] == "Ayuntamiento de Soledad de Graciano Sánchez"
    om = by["DGA-CAASPE-LPE054-2026"]
    assert om["orden_gobierno"] == "GEM"
    assert slp.numbers(
        "-Convocatoria No. DGA-CAASPE-LPE052-2026.\n-Convocatoria No. X-53-2026."
    ) == [
        "DGA-CAASPE-LPE052-2026",
        "X-53-2026",
    ]


def test_slp_object_from_pdf_text():
    detail = slp.parse_pdf_text(read("slp_interapas.txt"), "LP/2026-014")
    assert detail["titulo"].startswith("Servicios de Operación, Conservación y Mantenimiento")
    assert slp.parse_pdf_text("CCOONNVVOOCCAA", "X") == {}
