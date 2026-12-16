"""CNDH: tablas de licitaciones e invitaciones (ASP en cp1252) y convocatoria en PDF."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import httpx
import pytest

from supplysense.http import PoliteClient
from supplysense.sources import cndh
from supplysense.text import decode_mixed

FIX = Path(__file__).parent / "fixtures"
TODAY = date(2026, 12, 16)
LIC = "act_adqLicitacion.asp"
INV = "act_adqInvitacion.asp"


def page(name: str) -> str:
    return decode_mixed((FIX / name).read_bytes())


def test_stage_comes_from_published_minutes():
    recs = {r["numero"]: r for r in cndh.parse_list(page("cndh_licitaciones.html"), LIC)}
    assert list(recs) == ["LPN-CNDH-11-27", "LPN-CNDH-06-27", "LPN-CNDH-04-27"]
    open_ = recs["LPN-CNDH-11-27"]  # convocatoria y junta, sin recepción de ofertas
    assert (open_["estatus"], open_["estatus_fuente"]) == (
        "abierta",
        "Sin acta de recepción de ofertas",
    )
    assert open_["titulo"] == "CONTRATACIÓN DE LA PÓLIZA MÚLTIPLE EMPRESARIAL DE LA CNDH"
    assert open_["tipo_procedimiento"] == "Licitación pública"
    assert open_["ejercicio"] == 2027
    assert open_["url"] == (
        "https://appweb.cndh.org.mx/contrataciones/archivos/adquisiciones/licitacion/"
        "convocatorias/6.%20%20CONVOCATORIA%20-%20LPN-CNDH-11-27-%20SEGURO%20PATRIMONIAL_VF.pdf"
    )
    assert recs["LPN-CNDH-06-27"]["estatus"] == "en_evaluacion"  # acta de recepción
    assert recs["LPN-CNDH-04-27"]["estatus"] == "concluida"  # acta de fallo
    assert open_["entidad"] == "Ciudad de México"
    assert open_["orden_gobierno"] == "Autónomo"


def test_related_documents_and_invitations():
    p2 = {r["numero"]: r for r in cndh.parse_list(page("cndh_licitaciones_p2.html"), LIC)}
    # Un acta de corrección del fallo no cambia la etapa.
    assert p2["LPN-CNDH-10-26"]["estatus"] == "concluida"
    assert p2["00442002-19-25"]["titulo"] == "ALMACENAMIENTO DE RESPALDOS PARA LA CNDH"
    p3 = {r["numero"]: r for r in cndh.parse_list(page("cndh_licitaciones_p3.html"), LIC)}
    # Comillas sueltas alrededor de la descripción.
    assert p3["00442002-016-24"]["titulo"].startswith("ADQUISICIÓN DE VALES DE DESPENSA")
    inv = {r["numero"]: r for r in cndh.parse_list(page("cndh_invitaciones.html"), INV)}
    assert inv["IN3P-CNDH-01-26"]["estatus"] == "en_evaluacion"
    assert inv["IN3P-CNDH-01-26"]["tipo_procedimiento"] == (
        "Invitación a cuando menos tres personas"
    )
    assert inv["IN3P-CNDH-02-26"]["estatus"] == "concluida"


def _client(calls: list[tuple[str, str | None]]) -> PoliteClient:
    def handler(request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[-1]
        offset = request.url.params.get("offset")
        calls.append((name, offset))
        pages = {
            (LIC, None): "cndh_licitaciones.html",
            (LIC, "25"): "cndh_licitaciones_p2.html",
            (LIC, "50"): "cndh_licitaciones_p3.html",
            (INV, None): "cndh_invitaciones.html",
        }
        if (name, offset) not in pages:
            return httpx.Response(200, content=b"<html><body>Sin registros</body></html>")
        return httpx.Response(200, content=(FIX / pages[name, offset]).read_bytes())

    return PoliteClient(min_interval=0, retries=0, transport=httpx.MockTransport(handler))


def test_daily_reads_two_pages_of_tenders_and_one_of_invitations():
    calls: list[tuple[str, str | None]] = []
    with _client(calls) as client:
        recs = {r["numero"]: r for r in cndh.fetch_list(client, TODAY, backfill=False)}
    assert calls == [(LIC, None), (LIC, "25"), (INV, None)]
    assert len(recs) == 7
    assert "ejercicio" not in recs["LPN-CNDH-11-27"]


def test_backfill_stops_at_2024():
    calls: list[tuple[str, str | None]] = []
    with _client(calls) as client:
        recs = {r["numero"] for r in cndh.fetch_list(client, TODAY, backfill=True)}
    assert calls == [(LIC, None), (LIC, "25"), (LIC, "50"), (INV, None), (INV, "25")]
    assert "00442002-05-25" in recs
    assert "00442002-016-24" not in recs  # antes de 2025


def test_convocatoria_gives_minutes_schedule():
    text = (FIX / "cndh_convocatoria.txt").read_text(encoding="utf-8")
    assert cndh.parse_text(text) == {
        "aclaraciones": "2026-12-15T17:00:00",
        "apertura": "2026-12-22T16:30:00",
        "fallo": "2026-12-24T12:00:00",
    }
    # pypdf a veces parte "el" en dos.
    split = (
        "3.2. JUNTA DE ACLARACIÓN AL CONTENIDO DE LA CONVOCATORIA. La junta se llevará a cabo "
        "e l día 15 de diciembre de 2026 a las 15:30 horas, en el domicilio de la “Convocante”"
    )
    assert cndh.parse_text(split) == {"aclaraciones": "2026-12-15T15:30:00"}


def test_detail_skips_finished_and_rejects_non_pdf():
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(200, text="<html>error</html>")

    client = PoliteClient(min_interval=0, retries=0, transport=httpx.MockTransport(handler))
    url = "https://appweb.cndh.org.mx/contrataciones/archivos/x.pdf"
    with client:
        done = {"numero": "N1", "estatus": "concluida", "url": url}
        assert cndh.fetch_detail(client, done) == {}
        assert calls == []  # lo concluido no se descarga
        with pytest.raises(ValueError, match="no es un PDF"):
            cndh.fetch_detail(client, {"numero": "N2", "estatus": "abierta", "url": url})
