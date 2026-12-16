"""Cambio de año: en enero se sigue leyendo el año anterior (lo publicado en diciembre sigue
vivo) y el archivo nuevo de ComprasMX puede no existir todavía sin que eso sea una falla."""

from __future__ import annotations

import time
from datetime import date
from urllib.parse import parse_qs

import httpx
import pytest

from supplysense import pipeline
from supplysense.dates import recent_years
from supplysense.http import FetchError, PoliteClient
from supplysense.sources import chiapas, comprasmx, morelos, queretaro, tlaxcala

ENERO = date(2027, 1, 5)


def test_recent_years_covers_december_until_mid_february():
    assert recent_years(date(2026, 12, 16)) == (2026,)
    assert recent_years(date(2027, 1, 1)) == (2026, 2027)
    assert recent_years(date(2027, 2, 14)) == (2026, 2027)
    assert recent_years(date(2027, 2, 15)) == (2027,)


def _years_requested(module) -> set[str]:
    """Años que pide ``module.fetch_list`` en enero, en la URL o en el formulario."""
    years: set[str] = set()

    def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        params.update({k: v[0] for k, v in parse_qs(request.content.decode()).items()})
        for key in ("year", "anio", "Anios", "valor1", "ejercicio"):
            if key in params:
                years.add(params[key])
        if "busqueda" in request.url.path:
            return httpx.Response(200, json={"html": ""})
        if "controller.php" in request.url.path:
            return httpx.Response(200, json=[])
        return httpx.Response(200, text="")

    client = PoliteClient(min_interval=0, retries=0, transport=httpx.MockTransport(handler))
    with client:
        module.fetch_list(client, ENERO, False)
    return years


@pytest.mark.parametrize("module", [morelos, tlaxcala, queretaro, chiapas])
def test_state_portals_read_last_year_in_january(module):
    assert _years_requested(module) == {"2026", "2027"}


def _comprasmx_client(calls: list[str]) -> PoliteClient:
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path.rsplit("/", 1)[-1])
        return httpx.Response(404, text="no existe")

    return PoliteClient(min_interval=0, retries=3, transport=httpx.MockTransport(handler))


def test_new_comprasmx_file_missing_in_january_is_not_a_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda s: None)
    calls: list[str] = []
    with _comprasmx_client(calls) as client:
        got = pipeline.update_comprasmx(client, {}, {}, ENERO, 2027, "expedientes", tmp_path)
        assert got == 0
        assert calls == ["Expedientes_ComprasMX_2027.csv"]  # un 404 no se reintenta
        # En marzo, o si es el año anterior, el mismo 404 sí es falla.
        with pytest.raises(FetchError):
            pipeline.update_comprasmx(
                client, {}, {}, date(2027, 3, 2), 2027, "expedientes", tmp_path
            )
        with pytest.raises(FetchError):
            pipeline.update_comprasmx(client, {}, {}, ENERO, 2026, "expedientes", tmp_path)


def test_ensure_raw_skips_the_unpublished_new_year(tmp_path):
    for kind, year in comprasmx.raw_files(2026):
        pipeline.raw_path(tmp_path, kind, year).write_text("ya estaba")
    calls: list[str] = []
    with _comprasmx_client(calls) as client:
        assert pipeline.ensure_raw(client, ENERO, tmp_path) == []
    assert sorted(calls) == ["Contratos_ComprasMX_2027.csv", "Expedientes_ComprasMX_2027.csv"]


def test_daily_update_rereads_last_year_in_january(tmp_path, monkeypatch):
    """Un martes de enero, con el año anterior ya en caché, se vuelve a bajar ese año."""
    monkeypatch.setattr(time, "sleep", lambda s: None)
    cache = tmp_path / "raw"
    cache.mkdir()
    for kind in ("expedientes", "contratos"):
        pipeline.raw_path(cache, kind, 2026).write_text("ya estaba")
    calls: list[str] = []
    with _comprasmx_client(calls) as client:
        report = pipeline.update(
            ENERO, root=tmp_path / "data", cache_dir=cache, client=client, sources=("comprasmx",)
        )
    assert "Expedientes_ComprasMX_2026.csv" in calls
    assert "Expedientes_ComprasMX_2027.csv" in calls
    assert "comprasmx:expedientes:2027" in report.ok
    assert "comprasmx:expedientes:2026" in report.failed
