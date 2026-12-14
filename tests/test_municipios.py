"""Fuentes municipales de Jalisco: Zapopan (Portal de Proveedores) y SEAPAL Vallarta."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import httpx

from supplysense.build import final_status
from supplysense.http import PoliteClient
from supplysense.sources import seapal, zapopan

FIXTURES = Path(__file__).parent / "fixtures"
TODAY = date(2026, 12, 14)


def read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_zapopan_active_and_history():
    active = zapopan.parse_list(json.loads(read("zapopan_activas.json")), TODAY, active=True)
    rec = next(r for r in active if r["numero"] == "202601756-00")
    assert rec["estatus"] == "abierta"
    assert rec["publicado"] == "2026-12-08T12:38:12"  # sin milisegundos
    assert rec["apertura"] == "2026-12-15T10:00:00"
    assert rec["descripcion"] == "Convocatoria 932, ronda 1"
    assert rec["url"] == "https://pagos.zapopan.gob.mx/Anexos/Requisitores/2026/1_24650_1.pdf"
    assert rec["orden_gobierno"] == "Municipal"
    history = {
        r["numero"]: r
        for r in zapopan.parse_list(json.loads(read("zapopan_historico.json")), TODAY, False)
    }
    old = history["201704073-00"]
    assert old["estatus"] == "en_evaluacion"
    # Cerró hace años: el build la da por concluida.
    assert final_status(old, TODAY)[0] == "concluida"
    assert history["202601695-00"]["descripcion"].endswith("ronda 2")


def test_zapopan_fetch_reads_window_and_active():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.url.path, dict(request.url.params)))
        name = (
            "zapopan_historico.json" if "listFallos" in request.url.path else "zapopan_activas.json"
        )
        return httpx.Response(200, json=json.loads(read(name)))

    client = PoliteClient(min_interval=0, retries=0, transport=httpx.MockTransport(handler))
    recs = zapopan.fetch_list(client, TODAY, backfill=False)
    assert len(recs) == 5
    assert calls[0][1] == {"fecha_inicio": "2026-06-17", "fecha_fin": "2026-12-14"}
    zapopan.fetch_list(client, TODAY, backfill=True)  # carga inicial: desde 2017
    assert calls[-2][1]["fecha_inicio"] == "2017-01-01"


def test_seapal_active_and_expired():
    recs = {r["id"]: r for r in seapal.parse_page(read("seapal_lista.html"), TODAY)}
    assert set(recs) == {"seapal:701", "seapal:702", "seapal:686", "seapal:315"}
    active = recs["seapal:701"]
    assert active["numero"] == "LPLCC/05/3309/2026"
    assert active["titulo"] == "TARJETAS DE DESPENSA PARA EL PERSONAL, AÑO 2027"
    assert active["estatus"] == "abierta"
    assert active["apertura"] == "2026-12-21"
    assert active["url"].startswith("https://www.seapal.gob.mx/docs/licitaciones/05%20CONVOCATORIA")
    expired = recs["seapal:315"]
    assert expired["numero"].startswith("SEAPAL LPLCC/")
    assert expired["tipo_procedimiento"] == "Licitación pública"
    assert expired["estatus"] == "en_evaluacion"
    assert final_status(expired, TODAY)[0] == "concluida"
    assert final_status(recs["seapal:686"], TODAY)[0] == "en_evaluacion"  # cerró el 19-11
