"""INE: licitaciones y contrataciones presenciales (WordPress) y convocatoria en Word o PDF."""

from __future__ import annotations

import io
import zipfile
from datetime import date
from html import escape
from pathlib import Path

import httpx
import pytest

from supplysense.http import PoliteClient
from supplysense.sources import ine

FIX = Path(__file__).parent / "fixtures"
TODAY = date(2026, 12, 16)


def records() -> dict[str, dict]:
    page = (FIX / "ine_lista.html").read_text(encoding="utf-8")
    return {r["numero"]: r for r in ine.parse_page(page)}


def test_stage_and_dates_from_published_documents():
    recs = records()
    assert "LP-INE-049-2023" not in recs  # antes de 2025
    assert "LI-INE-CHIS-E-01-2026" not in recs  # enajenación: no es una compra
    open_ = recs["LP-INE-021-2026"]
    assert (open_["estatus"], open_["estatus_fuente"]) == ("abierta", "Sin acta de apertura")
    assert open_["titulo"] == (
        "Servicio de suministro de combustible a través de tarjetas electrónicas para el parque "
        "vehicular propio y arrendado de Órganos Centrales"
    )
    assert (open_["publicado"], open_["aclaraciones"], open_["apertura"]) == (
        "2026-11-25",
        "2026-12-10",
        None,
    )
    assert open_["url"] == "https://www.ine.mx/wp-content/uploads/2026/11/lp-ine-021-2026.docx"
    assert open_["tipo_procedimiento"] == "Licitación pública"
    assert (open_["entidad"], open_["unidad"]) == ("Ciudad de México", "Oficinas Centrales")
    evaluating = recs["LP-INE-020-2026"]
    assert (evaluating["estatus"], evaluating["apertura"]) == ("en_evaluacion", "2026-12-09")
    done = recs["LP-INE-019-2026"]
    assert (done["estatus"], done["fallo"]) == ("concluida", "2026-12-04")
    assert recs["LP-INE-008-2026"]["estatus"] == "cancelada"
    direct = recs["INE-AD-OP-001-2026"]
    assert (direct["estatus"], direct["tipo_procedimiento"]) == (
        "adjudicada",
        "Adjudicación directa",
    )
    assert direct["tipo_contratacion"] == "Obra pública"
    assert direct["url"] == ine.LIST_URL  # sin convocatoria
    assert recs["INE-LPN-SROP-003-2026"]["tipo_contratacion"] == (
        "Servicios relacionados con la obra pública"
    )


def test_delegations_state_and_number_as_written():
    recs = records()
    cdmx = recs["LP-INE-JLEMX- 03-2026"]  # el número tal como lo escribe el INE
    assert cdmx["id"] == "ine:LP-INE-JLEMX-03-2026"
    assert (cdmx["entidad"], cdmx["unidad"]) == ("Ciudad de México", "Órganos delegacionales")
    assert cdmx["estatus"] == "abierta"
    assert recs["I3P-N-INE-BCS-02-2026"]["entidad"] == "Baja California Sur"
    assert recs["I3P-N-INE-BCS-02-2026"]["tipo_procedimiento"] == (
        "Invitación a cuando menos tres personas"
    )
    assert recs["IA3- INE-GT00-06-2026"]["entidad"] == "Guanajuato"  # por la clave GT00
    assert recs["IA3-N-20JDE-INE-001-2026"]["entidad"] is None  # ni el objeto ni la clave
    assert recs["I3P-INE-JLE-VER-002-2026"]["titulo"] == (
        "Vestuario para personal de Módulos de Atención Ciudadana en el Estado de Veracruz "
        "(Segunda Convocatoria)"
    )


def test_convocatoria_calendar_and_publication():
    text = (FIX / "ine_convocatoria.txt").read_text(encoding="utf-8")
    assert ine.parse_text(text) == {
        "publicado": "2026-11-25",
        "aclaraciones": "2026-12-10T10:00:00",
        "apertura": "2026-12-17T10:00:00",
    }


def _docx(text: str) -> bytes:
    body = "".join(f"<w:p><w:r><w:t>{escape(line)}</w:t></w:r></w:p>" for line in text.split("\n"))
    xml = f'<w:document xmlns:w="urn:w"><w:body>{body}</w:body></w:document>'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as docx:
        docx.writestr("word/document.xml", xml)
    return buf.getvalue()


def test_detail_reads_word_and_only_fills_what_the_list_lacks():
    text = (FIX / "ine_convocatoria.txt").read_text(encoding="utf-8")
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(200, content=_docx(text))

    client = PoliteClient(min_interval=0, retries=0, transport=httpx.MockTransport(handler))
    rec = records()["LP-INE-021-2026"]
    with client:
        assert ine.fetch_detail(client, rec) == {"apertura": "2026-12-17T10:00:00"}
        assert calls == [rec["url"]]
        assert ine.fetch_detail(client, records()["LP-INE-019-2026"]) == {}  # concluida
        assert len(calls) == 1


def test_detail_that_is_not_pdf_or_word_is_skipped_not_fatal():
    client = PoliteClient(
        min_interval=0,
        retries=0,
        transport=httpx.MockTransport(lambda r: httpx.Response(200, text="<html>error</html>")),
    )
    rec = {"numero": "N1", "estatus": "abierta", "url": "https://www.ine.mx/x.docx"}
    with client, pytest.raises(ValueError, match="ilegible"):
        ine.fetch_detail(client, rec)
    broken = httpx.MockTransport(lambda r: httpx.Response(200, content=b"PK\x03\x04roto"))
    client = PoliteClient(min_interval=0, retries=0, transport=broken)
    with client, pytest.raises(ValueError, match="ilegible"):
        ine.fetch_detail(client, rec)


def test_fetch_reads_the_single_page():
    page = (FIX / "ine_lista.html").read_text(encoding="utf-8")
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(200, text=page)

    client = PoliteClient(min_interval=0, retries=0, transport=httpx.MockTransport(handler))
    with client:
        recs = ine.fetch_list(client, TODAY, backfill=False)
    assert calls == [ine.LIST_URL]
    assert len(recs) == 11
