"""El cliente HTTP no deja que un portal caído o lento consuma la corrida."""

from __future__ import annotations

import time

import httpx
import pytest

from supplysense.http import FetchError, PoliteClient
from supplysense.pipeline import Report


def _client(handler) -> PoliteClient:
    return PoliteClient(min_interval=0, retries=3, transport=httpx.MockTransport(handler))


def test_dead_host_is_skipped_for_the_rest_of_the_run(monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda s: None)
    calls = []

    def handler(request):
        calls.append(request.url.host)
        if request.url.host == "lento.gob.mx":
            raise httpx.ConnectTimeout("sin respuesta")
        return httpx.Response(200, text="ok")

    with _client(handler) as client:
        with pytest.raises(FetchError, match="no responde"):
            client.get_ok("https://lento.gob.mx/a")
        assert calls.count("lento.gob.mx") == 2  # dos intentos, no cuatro
        with pytest.raises(FetchError, match="no responde"):
            client.get_ok("https://lento.gob.mx/b")
        assert calls.count("lento.gob.mx") == 2  # ya ni lo intenta
        assert client.get_ok("https://bien.gob.mx/").text == "ok"


def test_source_budget_stops_a_slow_source(monkeypatch):
    monkeypatch.setattr("supplysense.pipeline.SOURCE_BUDGET", -1)

    def handler(request):
        return httpx.Response(200, text="ok")

    def source(client):
        return client.get_ok("https://portal.gob.mx/").text

    with _client(handler) as client:
        report = Report()
        assert report.run("portal", source, client) is None
        assert "tiempo" in report.failed["portal"]
        assert client.deadline is None  # el tope no se queda para la siguiente fuente
        assert client.get_ok("https://portal.gob.mx/").text == "ok"


def test_certificate_error_is_named(monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda s: None)

    def handler(request):
        raise httpx.ConnectError("[SSL: CERTIFICATE_VERIFY_FAILED] unable to get local issuer")

    with _client(handler) as client, pytest.raises(FetchError, match="certificado"):
        client.get_ok("https://sin-intermedio.gob.mx/")
