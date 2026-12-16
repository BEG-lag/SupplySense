"""Aguascalientes, Nayarit, Tlaxcala, Querétaro, Coahuila, Tamaulipas, Veracruz, Guerrero y
Quintana Roo, probados con muestras reales recortadas (o extractos de sus PDF)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from supplysense.build import final_status
from supplysense.sources import (
    aguascalientes,
    coahuila,
    guerrero,
    nayarit,
    queretaro,
    quintana_roo,
    tamaulipas,
    tlaxcala,
    veracruz,
)

FIXTURES = Path(__file__).parent / "fixtures"
TODAY = date(2026, 12, 16)


def read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_aguascalientes_lists_and_calendar():
    lp = {r["numero"]: r for r in aguascalientes.parse_lp(read("ags_licitaciones.html"))}
    assert lp["DGAD-LEA-N061-2026"]["estatus"] == "en_evaluacion"  # ya tiene actas
    n062 = lp["DGAD-LEA-N062-2026"]
    assert n062["estatus"] == "abierta"
    assert n062["titulo"] == "SERVICIO-PROFESIONAL-SSP"
    assert n062["url"].endswith(
        "/OFMA/062-2026%20CONVOCATORIA%20DGAD-LEA-N062-2026%20SERVICIO-PROFESIONAL-SSP.pdf"
    )
    im = {r["numero"]: r for r in aguascalientes.parse_im(read("ags_invitaciones.html"))}
    assert im["DGAD-IM-061-2026"]["estatus"] == "concluida"  # trae fallo
    assert im["DGAD-IM-064-2026"]["estatus"] == "abierta"
    assert im["DGAD-IM-064-2026"]["url"].endswith("DGAD-IM-064-2026-C.pdf")
    cal = aguascalientes.parse_convocatoria(read("ags_convocatoria.txt"))
    assert cal["publicado"] == "2026-12-11"
    assert cal["aclaraciones"] == "2026-12-17"
    assert cal["apertura"] == "2026-12-21"
    assert cal["titulo"].startswith("CONTRATACIÓN DEL SERVICIO PROFESIONAL ESPECIALIZADO")
    assert "REQUERIDO" not in cal["titulo"]
    assert cal["unidad"] == "SECRETARIA DE SEGURIDAD PÚBLICA DEL ESTADO DE AGUASCALIENTES"


def test_nayarit_numbers_from_sumario_and_pdf():
    recs = {
        r["numero"]: r
        for r in nayarit.parse_results(json.loads(read("nayarit_busqueda.json"))["resultados"])
    }
    assert "L.P.E.-INAAPS-237/2026" in recs
    assert not any(n.startswith(("C.E.", "C.N.")) for n in recs)
    bahia = recs["CAAS-BDB-XII-LP-DIC-01/2026"]
    assert bahia["orden_gobierno"] == "Municipal"
    assert bahia["comprador"].startswith("H. XII AYUNTAMIENTO CONSTITUCIONAL DE BAH")
    assert bahia["publicado"] == "2026-12-03"
    detail = nayarit.parse_pdf_text(read("nayarit_convocatoria.txt"), "L.P.N.-INAAPS-104/2026")
    assert detail["titulo"].startswith("Adquisición de equipo de cribado para maíz")
    assert detail["unidad"] == "Secretaría de Desarrollo Rural"
    assert detail["aclaraciones"] == "2026-12-04"
    assert detail["apertura"] == "2026-12-10"


def test_tlaxcala_index_and_pdf():
    recs = {r["numero"]: r for r in tlaxcala.parse_index(read("tlaxcala_listado.html"))}
    assert set(recs) == {"OAJE/LPN/009-2026", "OAJEL/LPN/001-2026", "OAJEL/LPN/002-2026"}
    assert recs["OAJE/LPN/009-2026"]["publicado"] == "2026-09-17"  # la primera de 3 ediciones
    assert recs["OAJE/LPN/009-2026"]["comprador"].startswith("Órgano de Administración Judicial")
    detail = tlaxcala.parse_pdf_text(read("tlaxcala_convocatoria.txt"), "OAJE/LPN/009-2026")
    assert detail["titulo"].startswith("CONTRATACIÓN DE PÓLIZA DE SEGURO DE VIDA")
    assert detail == detail | {
        "aclaraciones": "2026-09-25",
        "apertura": "2026-10-01",
        "fallo": "2026-10-09",
    }


def test_queretaro_cei_skips_non_pdf_links():
    obra = queretaro.parse_obra(json.loads(read("qro_obra.json")))
    assert all(r["url"].endswith(".pdf") for r in obra)
    assert len(obra) == 2  # la liga .php no se sigue
    assert all("usuario" not in r for r in obra)
    detail = queretaro.parse_obra_pdf(read("qro_obra_convocatoria.txt"))
    assert detail["titulo"].startswith("MEJORAMIENTO DE CAMINO PUERTO DE DERRAMADERO")
    assert detail["registro"] == "2026-12-17"
    assert detail["aclaraciones"] == "2026-12-10"
    assert detail["apertura"] == "2026-12-18"
    assert detail["fallo"] == "2026-12-22"
    assert detail["publicado"] == "2026-12-04"
    adq = queretaro.parse_adquisiciones(json.loads(read("qro_adquisiciones.json")), TODAY)
    lp = next(r for r in adq if r["numero"] == "CEI-LP-01/2026")
    assert lp["titulo"].startswith("ADQUISICIÓN DE COMBUSTIBLES")
    assert next(r for r in adq if r["numero"] == "CEI-IR-01/2026")["tipo_procedimiento"] == (
        "Invitación restringida"
    )


def test_coahuila_index_row():
    recs = coahuila.parse_index(read("coahuila_indice.html"))
    assert recs
    assert all(r["entidad"] == "Coahuila" and r["publicado"] for r in recs)
    assert not any(r["numero"].startswith(("LO-", "LA-")) for r in recs)


def test_tamaulipas_summary_entries():
    recs = {r["numero"]: r for r in tamaulipas.parse_summary(read("tamaulipas_sumario.txt"), "u")}
    assert {"DA-REY-RFE-001-2026-LP", "DA-REY-RFI-002-2026-LP"} <= set(recs)
    first = recs["DA-REY-RFE-001-2026-LP"]
    assert first["comprador"] == "R. AYUNTAMIENTO REYNOSA, TAM."
    assert first["orden_gobierno"] == "Municipal"
    assert first["publicado"] == "2026-12-09"
    assert recs["DA-REY-RFI-002-2026-LP"]["titulo"].startswith("Adquisición de: Pólizas de Seguros")
    assert "CONTIN" not in recs["DA-REY-RFI-002-2026-LP"]["titulo"]


def test_veracruz_sumarios_and_pdf():
    recs = {
        r["numero"]: r
        for r in veracruz.parse_sumarios(json.loads(read("veracruz_sumarios.json"))["data"])
    }
    salud = recs["LPN-103T00000-002-2026"]
    assert salud["titulo"].startswith("SERVICIO DE DISPERSIÓN ELECTRÓNICA")
    assert salud["comprador"] == "Secretaría de Salud"
    detail = veracruz.parse_pdf_text(read("veracruz_convocatoria.txt"), "LPN-103T00000-002-2026")
    assert detail == detail | {
        "aclaraciones": "2026-12-02",
        "apertura": "2026-12-04",
        "fallo": "2026-12-07",
    }


def test_guerrero_grid_rows():
    recs = guerrero.parse_page(read("guerrero_pagina.html"))
    assert len(recs) == 4
    first = recs[0]
    assert first["estatus"] == "abierta"
    assert first["publicado"].startswith("2026-12-")
    assert first["comprador"] != "Gobierno del Estado de Guerrero"  # nombre del catálogo
    old = dict(first, publicado="2020-05-07T13:11:00")
    assert final_status(old, TODAY)[0] == "concluida"  # "Vigente" de hace años


def test_quintana_roo_sefiplan():
    recs = quintana_roo.parse_page(read("qroo_sefiplan.html"), TODAY)
    assert [r["numero"] for r in recs] == ["LPNSEFIPLAN012019", "LPN-SEFIPLAN-01-2024"]
    assert recs[-1]["registro"] == "2024-03-21"
    assert all(r["estatus"] == "concluida" for r in recs)
