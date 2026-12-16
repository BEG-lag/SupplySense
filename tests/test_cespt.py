"""CESPT Tijuana: adquisiciones, invitaciones y obra pública; calendario de las bases."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import httpx
import pytest

from supplysense.http import PoliteClient
from supplysense.sources import cespt

FIX = Path(__file__).parent / "fixtures"
TODAY = date(2026, 12, 16)

# Fragmentos de las bases de ADQ-SER-CESPT-160726-84 (pypdf parte palabras: "T ijuana").
BASES = (
    "El acto de Junta de Aclaraciones se llevará a cabo el día 04 de agosto de 2026 a las 12:00 "
    "horas en la sala de juntas del Departamento de Servicios y Servicios de la Comisión Estatal "
    "de Servicios Públicos de T ijuana. “La convocante” realizará el acto de presentación y "
    "apertura de proposiciones en su primera etapa a las 11:30 horas del día 11 de agosto de "
    "2026 en la sala de juntas. El acto de presentación y apertura de proposiciones segunda etapa "
    "tendrá verificativo a las 11:30 horas del día 13 de agosto de 2026 en la en la sala de "
    "juntas. 13. FALLO DE LA LICITACIÓN: 13.1 El Fallo de la Licitación se dará a conocer en "
    "junta pública el día 14 de agosto de 2026 a las 11:30 horas en la que se dará a conocer el "
    "resultado de la evaluación de las propuestas"
)


def read(name: str) -> str:
    return (FIX / name).read_text(encoding="utf-8")


def client_for(handler) -> PoliteClient:
    return PoliteClient(min_interval=0, retries=0, transport=httpx.MockTransport(handler))


def test_adquisiciones_skip_state_om_and_non_procedures():
    recs = {
        r["numero"]: r for r in cespt.parse_adquisiciones(read("cespt_adquisiciones.html"), 1, "L")
    }
    # OM-CESPT-… viene de la Oficialía Mayor del Estado (fuente baja_california); la
    # "SUFICIENCIA PRESUPUESTAL" no es un procedimiento.
    assert set(recs) == {
        "ADQ-SER-CESPT-160726-84",
        "ADQ-SUM-CESPT-070526-68 BIS",
        "ADQ-SER-CESPT-010626-74",
    }
    done = recs["ADQ-SER-CESPT-160726-84"]
    assert done["id"] == "cespt:ADQ-SER-CESPT-160726-84"
    assert (done["estatus"], done["estatus_fuente"]) == ("concluida", "Con acta de fallo")
    assert done["publicado"] == "2026-07-31"
    assert done["tipo_procedimiento"] == "Licitación pública"
    assert (done["tipo_contratacion"], done["caracter"]) == ("Servicios", "Regional")
    assert done["titulo"] == "SERVICIO DE 12 CAJEROS AUTOMÁTICOS PARA COBRO DE RECIBOS CESPT"
    assert done["url"].endswith("/lic_docs/2026/ADQ-SER-CESPT-160726-84_CONVOCATORIA.pdf")
    assert done["comprador"] == "Comisión Estatal de Servicios Públicos de Tijuana"
    assert recs["ADQ-SER-CESPT-010626-74"]["estatus"] == "desierta"
    assert recs["ADQ-SUM-CESPT-070526-68 BIS"]["tipo_contratacion"] == "Adquisiciones"
    assert all("ganador" not in r and "monto" not in r for r in recs.values())


def test_invitation_without_minutes_is_open():
    (rec,) = cespt.parse_adquisiciones(read("cespt_invitaciones.html"), 2, "L")
    assert rec["numero"] == "OM-INV-ADQ-CESPT-016-2026"
    assert rec["tipo_procedimiento"] == "Invitación a cuando menos tres personas"
    assert (rec["estatus"], rec["estatus_fuente"]) == ("abierta", "Sin acta de apertura")
    assert rec["url"].endswith("OM-INV-ADQ-CESPT-016-2026_BASES.pdf")  # no hay convocatoria


def test_obra_stage_from_minutes():
    recs = {r["numero"]: r for r in cespt.parse_obra(read("cespt_obra.html"), "O")}
    assert "5D-NP-057-2026" not in recs  # adjudicación directa
    assert recs["5CS-NP-024-2026"]["estatus"] == "desierta"
    assert recs["5CS-NP-024-2026"]["url"] == "O"  # sin convocatoria publicada
    federal = recs["LO-61-O04-902027971-N-12-2026"]
    assert (federal["estatus"], federal["caracter"]) == ("concluida", "Federal")
    assert federal["tipo_procedimiento"] == "Licitación pública"
    assert federal["publicado"] == "2026-11-06"
    assert recs["LO-61-O04-902027971-N-27-2026"]["estatus"] == "en_evaluacion"
    invitation = recs["5CS-NP-088-2026"]
    assert invitation["tipo_procedimiento"] == "Invitación a cuando menos tres personas"
    assert invitation["estatus"] == "abierta"
    assert invitation["url"].endswith("/invitaciones/estatal/2026/5CS-NP-088-2026_INVITACION.pdf")
    new = recs["5C-NA-090-2026"]
    assert (new["estatus"], new["publicado"]) == ("abierta", "2026-12-11")
    assert new["tipo_contratacion"] == "Obra pública"
    assert new["titulo"].startswith("CONEXIÓN DE LA RED DE ALCANTARILLADO SANITARIO")
    assert new["url"].endswith("5C-NA-090-2026_CONVOCATORIA%20PUBLICA.pdf")


def test_fetch_reads_three_lists_per_year():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        calls.append((request.url.path.rsplit("/", 1)[-1], params["anio"], params["stipo"]))
        if request.url.path.endswith("obrapublica.aspx"):
            return httpx.Response(200, text=read("cespt_obra.html"))
        name = "cespt_adquisiciones.html" if params["stipo"] == "1" else "cespt_invitaciones.html"
        return httpx.Response(200, text=read(name))

    with client_for(handler) as client:
        recs = cespt.fetch_list(client, TODAY, backfill=False)
        assert calls == [
            ("Licitaciones.aspx", "2026", "1"),
            ("Licitaciones.aspx", "2026", "2"),
            ("obrapublica.aspx", "2026", "0"),
        ]
        assert len(recs) == 3 + 1 + 5
        assert recs[0]["publicado"] == "2026-12-11"  # lo más reciente primero
        calls.clear()
        cespt.fetch_list(client, date(2027, 1, 20), backfill=False)
        assert [c[1] for c in calls] == ["2026"] * 3 + ["2027"] * 3
        calls.clear()
        cespt.fetch_list(client, TODAY, backfill=True)
        assert [c[1] for c in calls] == ["2025"] * 3 + ["2026"] * 3


def test_bases_give_calendar():
    assert cespt.parse_bases(BASES) == {
        "aclaraciones": "2026-08-04T12:00:00",
        "apertura": "2026-08-11T11:30:00",
        "apertura_economica": "2026-08-13T11:30:00",
        "fallo": "2026-08-14T11:30:00",
    }


def test_detail_reads_adquisiciones_bases_only():
    obra = {
        "numero": "5C-NA-090-2026",
        "url": "https://www.cespt.gob.mx/Documentos/ObraPublica/x.pdf",
    }
    with client_for(lambda r: pytest.fail("la obra no se lee")) as client:
        assert cespt.fetch_detail(client, obra) == {}
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return httpx.Response(200, text="<html>error</html>")

    rec = cespt.parse_adquisiciones(read("cespt_adquisiciones.html"), 1, "L")[1]
    with client_for(handler) as client, pytest.raises(ValueError, match="no son un PDF"):
        cespt.fetch_detail(client, rec)
    assert calls == ["/Documentos/Licitaciones/lic_docs/2026/ADQ-SUM-CESPT-070526-68 BIS_BASES.pdf"]
