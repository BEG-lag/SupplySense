"""Poder Judicial de la Ciudad de México: tarjetas de licitación del portal (Elementor)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import httpx

from supplysense.http import PoliteClient
from supplysense.sources import pjcdmx

FIX = Path(__file__).parent / "fixtures"
TODAY = date(2026, 12, 16)
PDF = "https://poderjudicialcdmx.gob.mx/wp-content/uploads/2026/11/Convocatoria_02_2026.pdf"


def read() -> str:
    return (FIX / "pjcdmx_lista.html").read_text(encoding="utf-8")


def test_cards_give_number_object_date_and_convocatoria():
    recs = {r["numero"]: r for r in pjcdmx.parse_page(read())}
    # El encabezado "Licitaciones" de la página no es un procedimiento.
    assert list(recs) == ["PJCDMX/LPN-001/2027", "PJCDMX/LPN-002/2027", "PJCDMX/LPN-003/2027"]
    first = recs["PJCDMX/LPN-001/2027"]
    assert first["id"] == "pjcdmx:PJCDMX/LPN-001/2027"
    assert first["titulo"] == (
        "Adquisición de Materiales, Útiles y Equipos Menores de Oficina para el Poder Judicial "
        "de la Ciudad de México"
    )
    assert first["publicado"] == "2026-11-25"
    assert first["url"] == PDF
    assert first["tipo_procedimiento"] == "Licitación pública"
    assert (first["estatus"], first["estatus_fuente"]) == (
        "abierta",
        "Publicada en el portal, sin actas",
    )
    assert (first["entidad"], first["orden_gobierno"]) == ("Ciudad de México", "Autónomo")
    assert first["comprador"] == "Poder Judicial de la Ciudad de México"
    # Comillas de pulgadas escritas como entidades HTML.
    assert '8.5 x 11" (216 x 279mm)' in recs["PJCDMX/LPN-002/2027"]["titulo"]
    assert recs["PJCDMX/LPN-003/2027"]["titulo"] == "Elaboración de formatos impresos"


def test_fetch_reads_the_single_page():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(200, text=read())

    client = PoliteClient(min_interval=0, retries=0, transport=httpx.MockTransport(handler))
    with client:
        recs = pjcdmx.fetch_list(client, TODAY, backfill=True)
    assert len(recs) == 3
    assert calls == ["https://poderjudicialcdmx.gob.mx/licitaciones/"]
