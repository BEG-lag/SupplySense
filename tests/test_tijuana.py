"""Tijuana, Oficialía Mayor: tabla de licitaciones y calendario de las bases."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import httpx
import pytest

from supplysense.http import PoliteClient
from supplysense.sources import tijuana

FIX = Path(__file__).parent / "fixtures"
TODAY = date(2026, 12, 16)

# Fragmento del texto de las bases de ADQ-2026-LP-021-XXV (pypdf).
BASES = (
    "3.3.- Que adquieran oportunamente las bases de licitación en el domicilio del convocante ya "
    "señalado en el numeral 1; La venta de bases se iniciará a partir del día de la publicación "
    "de la convocatoria (09 de diciembre de 2026) y concluirá tres días hábiles anteriores al de "
    "celebración del acto de presentación y apertura de propuestas (17 de diciembre de 2026). "
    "3.6.- CALENDARIO DE EVENTOS: ACTO FECHA Y HORA LUGAR JUNTA DE ACLARACIONES 21/12/2026, "
    "11:00 HORAS Sala de juntas de Tesorería Municipal PRESENTACION Y APERTURA DE PROPOSICIONES "
    "TECNICAS Y Y ECONOMICAS 22/12/2026, 11:00 HORAS Sala de juntas de Tesorería Municipal "
    "ASIGNACION DE CONTRATO /FALLO 23/12/2026, 11:00 HORAS Sala de juntas de Tesorería Municipal"
)


def page() -> str:
    return (FIX / "tijuana_lista.html").read_text(encoding="utf-8")


def client_for(handler) -> PoliteClient:
    return PoliteClient(min_interval=0, retries=0, transport=httpx.MockTransport(handler))


def test_table_gives_status_opening_and_documents():
    recs = {r["numero"]: r for r in tijuana.parse_page(page())}
    # 2024 y 2021 quedan fuera de la carga desde 2025.
    assert set(recs) == {
        "ADQ-2026-LP-021-XXV",
        "ADQ-2026-LP-020-XXV",
        "ADQ-2026-LP-001-XXV-FORTAMUN",
        "ADQ-2025-LP-017-XXV",
    }
    open_ = recs["ADQ-2026-LP-021-XXV"]
    assert open_["id"] == "tij:ADQ-2026-LP-021-XXV"
    # La etiqueta "activa" comentada en cada renglón no cuenta: solo la visible.
    assert (open_["estatus"], open_["estatus_fuente"]) == ("abierta", "Activa")
    assert open_["apertura"] == "2026-12-22T11:00:00"
    assert open_["titulo"].startswith("Adquisición de 01 tractor de Bulldozer")
    assert open_["unidad"] == "Dirección de Obras e Infraestructura Urbana Municipal"
    assert open_["tipo_procedimiento"] == "Licitación pública"
    assert open_["tipo_contratacion"] == "Adquisiciones"
    assert open_["url"] == (
        "https://www.tijuana.gob.mx/dependencias/OM/licitaciones/convocatorias/XXV/2026/"
        "ADQ-2026-LP-021-2-XXV.pdf"
    )
    assert (open_["entidad"], open_["orden_gobierno"]) == ("Baja California", "Municipal")
    assert recs["ADQ-2026-LP-020-XXV"]["estatus"] == "concluida"
    # "recepción a partir de las 13:30 hrs, apertura 14:00 hrs": vale la apertura.
    assert recs["ADQ-2025-LP-017-XXV"]["apertura"].endswith("T14:00:00")


def test_older_years_and_other_labels():
    recs = {r["numero"]: r for r in tijuana.parse_page(page(), min_year=2011)}
    # "12 de Diciembre del 2024, a partir de las 13:00 horas"
    assert recs["ADQ-2024-LP-004-XXV"]["apertura"] == "2024-12-12T13:00:00"
    assert recs["ADQ-2021-LP-017"]["estatus"] == "desierta"


def test_daily_reads_current_year_and_backfill_from_2025():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(200, text=page())

    with client_for(handler) as client:
        daily = tijuana.fetch_list(client, TODAY, backfill=False)
        january = tijuana.fetch_list(client, date(2027, 1, 10), backfill=False)
        backfill = tijuana.fetch_list(client, TODAY, backfill=True)
    assert calls == [tijuana.LIST_URL] * 3  # una sola página
    assert {r["numero"][4:8] for r in daily} == {"2026"}
    assert {r["numero"][4:8] for r in january} == {"2026"}  # el año anterior sigue en enero
    assert {r["numero"][4:8] for r in backfill} == {"2025", "2026"}


def test_bases_give_publication_and_calendar():
    assert tijuana.parse_bases(BASES) == {
        "publicado": "2026-12-09",
        "aclaraciones": "2026-12-21T11:00:00",
        "apertura": "2026-12-22T11:00:00",
        "fallo": "2026-12-23T11:00:00",
    }
    assert tijuana.parse_bases("Bases de Licitación") == {}


def test_detail_reads_small_bases_only():
    rec = tijuana.parse_page(page())[0]
    calls = []

    def big(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.path))
        return httpx.Response(200, headers={"Content-Length": "20279337"})

    with client_for(big) as client:
        assert tijuana.fetch_detail(client, rec) == {}
    # Un escaneo de 20 MB no se baja: solo se pregunta su tamaño, en la carpeta de bases.
    assert calls == [
        ("HEAD", "/dependencias/OM/licitaciones/bases/XXV/2026/ADQ-2026-LP-021-2-XXV.pdf")
    ]

    def not_pdf(request: httpx.Request) -> httpx.Response:
        if request.method == "HEAD":
            return httpx.Response(200, headers={"Content-Length": "5000"})
        return httpx.Response(200, text="<html>error</html>")

    with client_for(not_pdf) as client, pytest.raises(ValueError, match="no son un PDF"):
        tijuana.fetch_detail(client, rec)
