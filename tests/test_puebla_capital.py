"""Puebla capital: tarjetas del Comité Municipal de Adjudicaciones y fechas del RSS."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import httpx

from supplysense.http import PoliteClient
from supplysense.sources import puebla_capital

FIX = Path(__file__).parent / "fixtures"
TODAY = date(2026, 12, 16)


def read(name: str) -> str:
    return (FIX / name).read_text(encoding="utf-8")


def test_cards_give_number_object_and_documents():
    recs = {r["numero"]: r for r in puebla_capital.parse_page(read("puebla_capital_lista.html"))}
    assert set(recs) == {"069/2026", "062/2026", "061/2026"}  # "062-2026" con guion
    cleaning = recs["069/2026"]
    assert cleaning["id"] == "pbc:069/2026"
    assert cleaning["fuente_id"] == 3907
    assert cleaning["titulo"] == (
        "SERVICIO DE GESTIÓN INTEGRAL DE LIMPIEZA URBANA (EN LA MODALIDAD DE CONTRATO ABIERTO)"
    )
    assert cleaning["url"] == "https://go.pueblacapital.gob.mx/j5W0m"  # acortador oficial
    assert cleaning["tipo_procedimiento"] == "Licitación pública"
    assert (cleaning["estatus"], cleaning["comprador"]) == ("abierta", "Municipio de Puebla")
    assert (cleaning["entidad"], cleaning["orden_gobierno"]) == ("Puebla", "Municipal")
    events = recs["062/2026"]
    assert events["titulo"].startswith("NÚMERO CMA-LP-SECATI-491-2026 PARA LA CONTRATACIÓN")
    assert events["unidad"] == "SECRETARÍA DE ADMINISTRACIÓN Y TECNOLOGÍAS DE LA INFORMACIÓN"
    tools = recs["061/2026"]
    assert tools["url"] == (
        "https://pueblacapital.gob.mx/media/com_dpattachments/attachments/"
        "com_content.article/Convocatoria-No-061-2026.pdf"
    )
    assert tools["tipo_contratacion"] == "Adquisiciones"


def test_rss_gives_publication_dates():
    assert puebla_capital.parse_rss(read("puebla_capital_rss.xml")) == {
        "069/2026": "2026-12-07",
        "062/2026": "2026-10-19",
        "061/2026": "2026-10-14",
    }


def test_fetch_pairs_cards_and_feed_page_by_page(monkeypatch):
    monkeypatch.setattr(puebla_capital, "PAGE", 3)  # el fixture trae 3 tarjetas por página
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        calls.append(params)
        name = "puebla_capital_rss.xml" if "format" in params else "puebla_capital_lista.html"
        text = read(name)
        if params.get("start") == "6":  # la tercera página ya es de 2024
            text = text.replace("/2026", "/2024").replace("062-2026", "062-2024")
        return httpx.Response(200, text=text)

    client = PoliteClient(min_interval=0, retries=0, transport=httpx.MockTransport(handler))
    with client:
        recs = puebla_capital.fetch_list(client, TODAY, backfill=False)
        assert calls == [
            {},
            {"format": "feed", "type": "rss"},
            {"start": "3"},
            {"format": "feed", "type": "rss", "start": "3"},
        ]
        assert {r["numero"]: r["publicado"] for r in recs} == {
            "069/2026": "2026-12-07",
            "062/2026": "2026-10-19",
            "061/2026": "2026-10-14",
        }
        calls.clear()
        recs = puebla_capital.fetch_list(client, TODAY, backfill=True)
    # La carga inicial se detiene en la primera página sin nada de 2025 en adelante.
    assert [c.get("start") for c in calls] == [None, None, "3", "3", "6", "6"]
    assert {r["numero"] for r in recs} == {"069/2026", "062/2026", "061/2026"}
