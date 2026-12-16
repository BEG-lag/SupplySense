"""Tlajomulco de Zúñiga: tarjetas de convocatorias con sus documentos."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import httpx

from supplysense.http import PoliteClient
from supplysense.sources import tlajomulco

FIX = Path(__file__).parent / "fixtures"
TODAY = date(2026, 12, 16)
PDF = "https://tlajomulco.gob.mx/sites/default/files/transparencia/convocatoriasconcursos/"


def page() -> str:
    return (FIX / "tlajomulco_lista.html").read_text(encoding="utf-8")


def records() -> dict[str, dict]:
    return {r["numero"]: r for r in tlajomulco.parse_page(page())}


def test_status_from_published_documents():
    recs = records()
    lpl84 = recs["LPL-84/2026"]
    assert lpl84["id"] == "tlaj:LPL-84/2026"
    assert lpl84["titulo"] == "Alimentos para Detenidos y Personal Operativo (Consolidada)"
    assert (lpl84["estatus"], lpl84["estatus_fuente"]) == ("abierta", "Sin acta de apertura")
    assert (lpl84["publicado"], lpl84["aclaraciones"]) == ("2026-12-03", "2026-12-10")
    assert lpl84["url"] == PDF + "CV-LPL-84-2026.pdf"
    assert (lpl84["entidad"], lpl84["orden_gobierno"]) == ("Jalisco", "Municipal")
    assert lpl84["comprador"] == "Municipio de Tlajomulco de Zúñiga"
    lpl81 = recs["LPL-81/2026"]
    assert (lpl81["estatus"], lpl81["fallo"]) == ("adjudicada", "2026-12-03")
    assert not {"ganador", "monto"} & set(lpl81)
    lpl72 = recs["LPL-72/2026"]
    assert (lpl72["estatus"], lpl72["estatus_fuente"]) == ("desierta", "Fallo Desierto")
    assert lpl72["titulo"] == "Suministro y Control de Combustible"  # sin comillas
    assert recs["LPL-68/2026"]["estatus"] == "cancelada"
    # "Fallo" a secas, con una fe de erratas posterior que no cuenta.
    lpl24 = recs["LPL-24/2026"]
    assert (lpl24["estatus"], lpl24["fallo"]) == ("concluida", "2026-04-30")
    sc152 = recs["SC-152/2026"]
    assert (sc152["estatus"], sc152["apertura"]) == ("en_evaluacion", "2026-12-10")
    assert recs["SC-80-02/2026"]["estatus"] == "adjudicada"  # "Fallo de Adquisición"


def test_commented_documents_are_ignored():
    sc141 = records()["SC-141-02/2026"]
    # El fallo desierto está comentado en la página: no se publica.
    assert (sc141["estatus"], sc141["fallo"]) == ("en_evaluacion", None)
    assert sc141["aclaraciones"] == "2026-12-07"  # "07 Diciembre de 2026"
    sc80 = records()["SC-80-02/2026"]
    assert sc80["publicado"] == "2026-09-10"  # no la convocatoria comentada del 4 de septiembre


def test_decentralized_body_and_missing_date():
    opd = records()["OPD/IAJ/SC/001/2026"]
    assert opd["comprador"].startswith("Instituto de Alternativas para los Jóvenes")
    assert opd["publicado"] is None
    assert opd["url"] == PDF + "OPD-IAJ-SC-001-2026.pdf"


def test_previous_years_format_is_not_read():
    recs = records()
    assert len(recs) == 9
    assert not any(n.endswith("/2025") for n in recs)


def test_fetch_filters_by_year():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return httpx.Response(200, text=page())

    client = PoliteClient(min_interval=0, retries=0, transport=httpx.MockTransport(handler))
    recs = tlajomulco.fetch_list(client, TODAY, backfill=False)
    assert len(calls) == 1
    assert len(recs) == 9
    assert recs[0]["numero"] == "LPL-84/2026"  # lo más reciente primero
    assert tlajomulco.fetch_list(client, date(2028, 3, 1), backfill=False) == []
    assert len(tlajomulco.fetch_list(client, date(2028, 3, 1), backfill=True)) == 9
