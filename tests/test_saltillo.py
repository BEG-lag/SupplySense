"""Saltillo: listado de WordPress y convocatoria en PDF."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import httpx
import pytest

from supplysense.http import PoliteClient
from supplysense.sources import saltillo

FIX = Path(__file__).parent / "fixtures"
TODAY = date(2026, 12, 16)


def read(name: str) -> str:
    return (FIX / name).read_text(encoding="utf-8")


def records() -> dict[str, dict]:
    return {r["numero"]: r for r in saltillo.parse_page(read("saltillo_lista.html"))}


def test_list_skips_notices_and_names_the_convener():
    recs = records()
    assert set(recs) == {
        "IMMUS-002-2026",
        "MSC-TM-033-2026",
        "EO-805030989-N7-2026",
        "SDIFSC/001/2026",
        "MSC-TM-001-2026",
    }  # sin "MSC-TM-014-2026 – FE DE ERRATAS" ni "MSC-TM-010-2026 – MODIFICACIÓN"
    tm = recs["MSC-TM-033-2026"]
    assert tm["id"] == "salt:MSC-TM-033-2026"
    assert tm["titulo"] == (
        "Servicio de Atención de Diagnóstico y Tratamiento para Enfermedades del Corazón."
    )
    assert tm["publicado"] == "2026-12-03"
    assert tm["url"] == "https://saltillo.gob.mx/licitaciones/msc-tm-033-2026/"
    assert (tm["estatus"], tm["estatus_fuente"]) == ("abierta", "Sin actas publicadas")
    assert tm["comprador"] == "Municipio de Saltillo"
    assert (tm["entidad"], tm["orden_gobierno"]) == ("Coahuila", "Municipal")
    assert recs["IMMUS-002-2026"]["comprador"].startswith("Instituto Municipal de Movilidad")
    assert recs["SDIFSC/001/2026"]["comprador"].startswith("Sistema para el Desarrollo Integral")
    obra = recs["EO-805030989-N7-2026"]
    assert (obra["tipo_contratacion"], obra["publicado"]) == ("Obra pública", "2026-08-07")


def test_cancellation_notice_cancels_its_procedure():
    # Hipotético: el mismo renglón de la fe de erratas, pero como aviso de cancelación.
    page = read("saltillo_lista.html").replace(
        "MSC-TM-014-2026 &#8211; FE DE ERRATAS", "MSC-TM-033-2026 &#8211; CANCELACIÓN"
    )
    recs = {r["numero"]: r for r in saltillo.parse_page(page)}
    assert len(recs) == 5
    tm = recs["MSC-TM-033-2026"]
    assert (tm["estatus"], tm["estatus_fuente"]) == ("cancelada", "Aviso de cancelación")


def test_fetch_reads_previous_year_page_only_early_in_the_year():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if request.url.path == "/licitaciones/":
            return httpx.Response(200, text=read("saltillo_lista.html"))
        return httpx.Response(404, text="no existe")

    client = PoliteClient(min_interval=0, retries=0, transport=httpx.MockTransport(handler))
    recs = saltillo.fetch_list(client, TODAY, backfill=False)
    assert calls == ["/licitaciones/"]
    assert recs[0]["numero"] == "IMMUS-002-2026"  # lo más reciente primero
    calls.clear()
    # En enero la página del año anterior puede no existir todavía: no es un error.
    assert len(saltillo.fetch_list(client, date(2027, 1, 12), backfill=False)) == 5
    assert calls == ["/licitaciones/", "/licitaciones-2026/"]
    calls.clear()
    saltillo.fetch_list(client, TODAY, backfill=True)
    assert calls == ["/licitaciones/", "/licitaciones-2025/"]


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        (  # tabla de la Tesorería: la fecha límite de bases no lleva hora
            "saltillo_convocatoria_tm.txt",
            {
                "aclaraciones": "2026-12-10T14:00:00",
                "apertura": "2026-12-15T14:00:00",
                "fallo": "2026-12-17T14:00:00",
            },
        ),
        (
            "saltillo_convocatoria_immus.txt",
            {
                "aclaraciones": "2026-12-14T14:00:00",
                "apertura": "2026-12-21T14:00:00",
                "fallo": "2026-12-23T14:00:00",
            },
        ),
        (
            "saltillo_convocatoria_dif.txt",
            {
                "aclaraciones": "2026-03-31T13:00:00",
                "apertura": "2026-04-07T13:00:00",
                "fallo": "2026-04-10T13:00:00",
            },
        ),
        (  # obra: la visita va antes de la junta y no hay fecha de fallo
            "saltillo_convocatoria_obra.txt",
            {"aclaraciones": "2026-08-11T12:00:00", "apertura": "2026-08-21T11:00:00"},
        ),
    ],
)
def test_convocatoria_dates(name, expected):
    assert saltillo.parse_convocatoria(read(name)) == expected


def test_convocatoria_without_schedule_gives_nothing():
    assert saltillo.parse_convocatoria("Fe de erratas. Se modifica el anexo técnico.") == {}


def _client(pdf: bytes) -> tuple[PoliteClient, list[str]]:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if request.url.path.endswith(".pdf"):
            return httpx.Response(200, content=pdf)
        return httpx.Response(200, text=read("saltillo_licitacion.html"))

    return PoliteClient(min_interval=0, retries=0, transport=httpx.MockTransport(handler)), calls


def test_detail_follows_page_to_pdf(monkeypatch):
    monkeypatch.setattr(saltillo, "pdf_text", lambda data: read("saltillo_convocatoria_tm.txt"))
    client, calls = _client(b"%PDF-1.7 convocatoria")
    detail = saltillo.fetch_detail(client, records()["MSC-TM-033-2026"])
    assert detail["apertura"] == "2026-12-15T14:00:00"
    assert calls == [
        "https://saltillo.gob.mx/licitaciones/msc-tm-033-2026/",
        "https://saltillo.gob.mx/wp-content/uploads/2026/12/MSC-TM-033-2026.pdf",
    ]


def test_detail_rejects_non_pdf():
    client, _ = _client(b"<html>Error</html>")
    with pytest.raises(ValueError, match="no es un PDF"):
        saltillo.fetch_detail(client, records()["MSC-TM-033-2026"])
    client, calls = _client(b"%PDF")
    assert saltillo.fetch_detail(client, {"numero": "X", "url": saltillo.LIST_URL}) == {}
    assert calls == []
