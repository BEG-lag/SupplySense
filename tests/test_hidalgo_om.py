"""Hidalgo, Oficialía Mayor (SIOM): árbol de licitaciones y convocatoria en PDF."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from supplysense.http import PoliteClient
from supplysense.sources import hidalgo_om

FIX = Path(__file__).parent / "fixtures"

# Fragmento del texto de la convocatoria EA-913003989-N0981-2026 (pypdf parte algunas palabras).
CONVOCATORIA = (
    "Con el objeto de participar en la Licitación Pública Nacional No. EA-913003989-N0981-2026, "
    "para la contratación de Mantenimiento de Maquinaria y Equipo, solicitado por la Dirección "
    "General de Servicios Generales de la Oficialía Mayor del Poder Ejecutivo del Estado de "
    "Hidalgo , conforme a la siguiente Convocatoria a la Licitación Pública. 1.7. Junta de "
    "aclaraciones. La junta de aclaraciones se llevará a cabo el día 07 de diciembre de 2026, a "
    "las 17:00 horas, en la sala de juntas, ubicada en Calle Belisario Domínguez número 901, Col. "
    "Centro Pachuca de Soto, H idalgo. 1.8. Plazo y lugar para la presentación y apertura de "
    "proposiciones. El acto de presentación y apertura de proposiciones se llevará a cabo en forma "
    "presencial el día 10 de diciembre de 2026, a las 11:30 horas, en la sala de juntas."
)


def test_tree_gives_stage_from_minutes_and_pdf_link():
    recs = {r["numero"]: r for r in hidalgo_om.parse_tree((FIX / "hidalgo_siom.html").read_text())}
    n981 = recs["EA-913003989-N0981-2026"]
    assert n981["estatus"] == "abierta"  # sin actas todavía
    assert n981["publicado"] == "2026-12-02"
    assert n981["url"].endswith("/Recursos/Temporal/993_7153_0.pdf")
    assert recs["EA-913003989-N0982-2026"]["estatus"] == "en_evaluacion"  # acta de apertura
    n983 = recs["EA-913003989-N0983-2026"]
    assert (n983["estatus"], n983["fallo"]) == ("concluida", "2026-12-11")
    assert recs["EA-913003989-N001-2026"]["publicado"] == "2026-01-07"
    # La más reciente primero, para que el detalle lea primero lo nuevo.
    assert next(iter(recs.values()))["publicado"] >= n983["publicado"]


def test_convocatoria_text_gives_object_area_and_dates():
    assert hidalgo_om.parse_text(CONVOCATORIA) == {
        "titulo": "Contratación de Mantenimiento de Maquinaria y Equipo",
        "unidad": "Dirección General de Servicios Generales de la Oficialía Mayor del Poder "
        "Ejecutivo del Estado de Hidalgo",
        "aclaraciones": "2026-12-07T17:00:00",
        "apertura": "2026-12-10T11:30:00",
    }


def test_second_procedure_and_spaces_before_commas():
    text = (
        "participar en la Licitación Pública Nacional No. EA-913003989-N1068-2026 SEGUNDO "
        "PROCEDIMIENTO , para la adquisición de Equipamiento y Mobiliario de la Casa de La Mujer "
        "Indígena , solicitados por la Comisión Estatal para el Desarrollo Sostenible de los "
        "Pueblos Indígenas , conforme a la siguiente Convocatoria"
    )
    out = hidalgo_om.parse_text(text)
    assert out["titulo"] == (
        "Adquisición de Equipamiento y Mobiliario de la Casa de La Mujer Indígena "
        "(segundo procedimiento)"
    )
    assert out["unidad"] == (
        "Comisión Estatal para el Desarrollo Sostenible de los Pueblos Indígenas"
    )


def test_detail_that_is_not_a_pdf_is_skipped_not_fatal():
    client = PoliteClient(
        min_interval=0,
        retries=0,
        transport=httpx.MockTransport(lambda r: httpx.Response(200, text="<html>error</html>")),
    )
    with client, pytest.raises(ValueError, match="no es un PDF"):
        hidalgo_om.fetch_detail(client, {"numero": "N1", "url": "https://siom.hidalgo.gob.mx/x"})
