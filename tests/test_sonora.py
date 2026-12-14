"""Sonora (CompraNet Sonora v2) y la verificación de nombre para hosts con guion bajo."""

from __future__ import annotations

import json
import ssl
from datetime import date
from pathlib import Path

import httpx

from supplysense.http import (
    UNDERSCORE_HOSTS,
    PoliteClient,
    _UnderscoreSocket,
    underscore_context,
    wildcard_matches,
)
from supplysense.sources import sonora

FIXTURES = Path(__file__).parent / "fixtures"
TODAY = date(2026, 12, 14)
CERT = {"subjectAltName": (("DNS", "*.sonora.gob.mx"), ("DNS", "sonora.gob.mx"))}


def read(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_wildcard_accepts_underscore_but_nothing_else():
    assert wildcard_matches("compranetv2_2.sonora.gob.mx", CERT)
    assert wildcard_matches("sonora.gob.mx", CERT)
    assert not wildcard_matches("a.b.sonora.gob.mx", CERT)  # el comodín cubre una etiqueta
    assert not wildcard_matches("compranetv2_2.sonora.gob.mx.evil.mx", CERT)
    assert not wildcard_matches("compranet.otro.gob.mx", CERT)
    assert not wildcard_matches("x.mx", {"subjectAltName": (("DNS", "*.mx"),)})  # nunca un TLD
    assert not wildcard_matches("compranetv2_2.sonora.gob.mx", {})


def test_underscore_context_still_verifies_the_chain():
    context = underscore_context()
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.sslsocket_class is _UnderscoreSocket
    assert {"compranetv2_2.sonora.gob.mx"} == UNDERSCORE_HOSTS


def test_list_statuses_order_and_test_records():
    recs = {r["id"]: r for r in sonora.parse_list(read("sonora_lista.json")["datos"]["data"])}
    assert "son:9232" not in recs  # "Unidad de Prueba"
    assert recs["son:9274"]["estatus"] == "abierta"
    assert recs["son:9274"]["tipo_procedimiento"] == "Licitación pública"
    assert recs["son:9274"]["publicado"] == "2026-12-14"
    assert recs["son:9017"]["estatus"] == "en_evaluacion"
    assert recs["son:9017"]["tipo_contratacion"] == "Obra pública"
    direct = recs["son:215"]
    assert direct["tipo_procedimiento"] == "Adjudicación directa"
    assert direct["publicado"] is None
    assert direct["estatus"] == "adjudicada"
    assert recs["son:8865"]["orden_gobierno"] == "Municipal"
    assert recs["son:8865"]["comprador"] == "GOBIERNO MUNICIPAL DE AGUA PRIETA"
    assert recs["son:8950"]["estatus"] == "desierta"
    assert recs["son:9269"]["estatus"] == "cancelada"
    assert all(r["entidad"] == "Sonora" for r in recs.values())


def test_detail_dates_prefer_the_new_ones():
    detail = sonora.parse_detail(read("sonora_detalle.json"))
    assert detail["aclaraciones"] == "2026-11-18T14:07:37"  # la junta se movió
    assert detail["apertura"] == "2026-11-24T11:00:00"
    assert detail["fallo"] == "2026-11-27T14:00:00"
    assert detail["registro"] == "2026-11-23T23:59:59"


def test_fetch_list_pages_and_detail_only_for_open():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if request.url.path.endswith("obtenerProcedimientos"):
            return httpx.Response(200, json=read("sonora_lista.json"))
        return httpx.Response(200, json=read("sonora_detalle.json"))

    client = PoliteClient(min_interval=0, retries=0, transport=httpx.MockTransport(handler))
    recs = {r["id"]: r for r in sonora.fetch_list(client, TODAY, False)}
    assert len(recs) == 6
    assert calls == ["/api/proveedores/obtenerProcedimientos"]
    assert sonora.fetch_detail(client, recs["son:8950"]) == {}  # desierta: no se pide
    assert sonora.fetch_detail(client, recs["son:9274"])["apertura"] == "2026-11-24T11:00:00"
    assert calls[-1] == "/api/proveedores/detalleProcedimiento"
