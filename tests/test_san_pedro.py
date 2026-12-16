"""San Pedro Garza García: listado por etapas y bases en PDF."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import httpx
import pytest

from supplysense.http import PoliteClient
from supplysense.sources import san_pedro

FIX = Path(__file__).parent / "fixtures"
TODAY = date(2026, 12, 16)
DOC = "https://licitaciones.sanpedro.gob.mx/Doc/"


def records() -> dict[str, dict]:
    page = (FIX / "san_pedro_lista.html").read_text(encoding="utf-8")
    return {r["numero"]: r for r in san_pedro.parse_page(page, 2026)}


def test_status_from_portal_and_stages():
    recs = records()
    assert len(recs) == 7
    cl70 = recs["SAIA-DA-CL-70/2026"]
    assert cl70["id"] == "spgg:SAIA-DA-CL-70/2026"
    assert cl70["titulo"] == (
        "Pólizas de seguro de vida fijo, seguro de vida variable, seguro adicional, para "
        "Servidores Públicos activos de Base, Jubilados y Pensionados"
    )
    assert (cl70["estatus"], cl70["estatus_fuente"]) == (
        "abierta",
        "En Proceso, sin acta de apertura",
    )
    assert cl70["publicado"] == "2026-12-09"
    assert cl70["aclaraciones"] is None
    assert cl70["url"] == DOC + "106f4e5f-0952-4c66-8406-c1e39601122a.pdf"  # las bases
    assert cl70["unidad"] == "SECRETARIA DE ADMINISTRACION - DIRECCION DE RECURSOS HUMANOS"
    assert cl70["comprador"] == "Municipio de San Pedro Garza García"
    assert (cl70["entidad"], cl70["orden_gobierno"]) == ("Nuevo León", "Municipal")
    assert cl70["tipo_procedimiento"] == "Licitación pública"
    cl69 = recs["SAIA-DA-CL-69/2026"]
    assert (cl69["estatus"], cl69["aclaraciones"]) == ("abierta", "2026-12-10")
    # El portal aún dice "En Proceso", pero ya publicó el fallo.
    cl66 = recs["SAIA-DA-CL-66/2026"]
    assert (cl66["estatus"], cl66["fallo"]) == ("concluida", "2026-12-16")
    assert cl66["estatus_fuente"] == "En Proceso, con acta de fallo"
    cl67 = recs["SAIA-DA-CL-67/2026"]
    assert (cl67["estatus"], cl67["estatus_fuente"]) == ("desierta", "Declarada Desierta")
    assert cl67["apertura"] == "2026-12-11"  # la técnica, no la económica
    cl31 = recs["SAIA-DA-CL-31/2026"]
    assert (cl31["estatus"], cl31["estatus_fuente"]) == ("concluida", "Finalizada")
    assert cl31["fallo"] == "2026-07-06"  # no el "Fallo Diferido" ni el testimonio
    assert recs["SAIA-DA-CL-29/2026"]["estatus"] == "cancelada"
    assert not {"ganador", "monto"} & set(cl31)


def test_without_convocatoria_falls_back_to_listing():
    cl15 = records()["SAIA-DA-CL-15/2026"]
    assert cl15["publicado"] is None
    assert cl15["apertura"] == "2026-05-06"  # solo publicó la apertura económica
    assert cl15["url"] == "https://licitaciones.sanpedro.gob.mx/Default.aspx?Year=2026&T=1&Pro=1"


def test_fetch_reads_types_of_recent_years():
    page = (FIX / "san_pedro_lista.html").read_text(encoding="utf-8")
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        calls.append((params["Year"], params["T"]))
        return httpx.Response(200, text=page if params["T"] == "1" else "<html></html>")

    client = PoliteClient(min_interval=0, retries=0, transport=httpx.MockTransport(handler))
    recs = san_pedro.fetch_list(client, TODAY, backfill=False)
    assert calls == [("2026", "1"), ("2026", "2"), ("2026", "3")]
    assert len(recs) == 7
    assert recs[0]["numero"] == "SAIA-DA-CL-70/2026"  # lo más reciente primero
    calls.clear()
    san_pedro.fetch_list(client, date(2027, 1, 10), backfill=False)
    assert {y for y, _ in calls} == {"2026", "2027"}
    calls.clear()
    san_pedro.fetch_list(client, TODAY, backfill=True)
    assert {y for y, _ in calls} == {"2025", "2026"}


def test_bases_give_scheduled_dates():
    text = (FIX / "san_pedro_bases.txt").read_text(encoding="utf-8")
    assert san_pedro.parse_bases(text) == {
        "aclaraciones": "2026-12-17T12:30:00",
        "apertura": "2027-01-08T12:30:00",
    }


def _client(body: bytes) -> tuple[PoliteClient, list[str]]:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(200, content=body)

    return PoliteClient(min_interval=0, retries=0, transport=httpx.MockTransport(handler)), calls


def test_detail_only_for_open_and_only_missing_dates(monkeypatch):
    text = (FIX / "san_pedro_bases.txt").read_text(encoding="utf-8")
    monkeypatch.setattr(san_pedro, "pdf_text", lambda data: text)
    recs = records()
    client, calls = _client(b"%PDF-1.7 bases")
    assert san_pedro.fetch_detail(client, recs["SAIA-DA-CL-70/2026"]) == {
        "aclaraciones": "2026-12-17T12:30:00",
        "apertura": "2027-01-08T12:30:00",
    }
    # La junta ya salió en el listado (acta): del PDF solo se toma la apertura.
    assert san_pedro.fetch_detail(client, recs["SAIA-DA-CL-69/2026"]) == {
        "apertura": "2027-01-08T12:30:00"
    }
    assert len(calls) == 2
    assert san_pedro.fetch_detail(client, recs["SAIA-DA-CL-66/2026"]) == {}
    assert len(calls) == 2  # lo que no está abierto no se descarga


def test_detail_rejects_non_pdf_and_damaged_pdf():
    rec = records()["SAIA-DA-CL-70/2026"]
    client, _ = _client(b"<html>Not found</html>")
    with pytest.raises(ValueError, match="no son un PDF"):
        san_pedro.fetch_detail(client, rec)
    client, _ = _client(b"%PDF-1.7 roto")
    with pytest.raises(ValueError, match="ilegible"):
        san_pedro.fetch_detail(client, rec)
