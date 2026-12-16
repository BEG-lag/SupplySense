"""Sinaloa, Hidalgo (obra pública) y Morelos, probados con muestras reales recortadas."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import httpx

from supplysense.build import final_status, number_year
from supplysense.http import PoliteClient
from supplysense.sources import hidalgo, morelos, sinaloa

FIXTURES = Path(__file__).parent / "fixtures"
TODAY = date(2026, 12, 14)


def read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_morelos_stage_from_published_minutes():
    lpn = {r["numero"]: r for r in morelos.parse_page(read("morelos_lpn.html"), "LPN")}
    assert "LA-76-T39-917015988-N-8-2026" not in lpn  # federal: ya viene de ComprasMX
    n25 = lpn["EA-N25-2026"]
    assert n25["titulo"].startswith("CONTRATACIÓN DE SERVICIOS PARA EL FORTALECIMIENTO")
    assert n25["tipo_procedimiento"] == "Licitación pública"
    assert n25["publicado"] is None
    assert lpn["EA-N01-2026"]["estatus"] == "concluida"  # ya tiene acta de fallo
    itp = {r["numero"]: r for r in morelos.parse_page(read("morelos_itp.html"), "ITP")}
    i38 = itp["DGCOBS-IE-I38-2026"]
    assert i38["estatus"] == "abierta"  # solo bases: sin acta de apertura
    assert i38["publicado"] == "2026-12-07"
    assert i38["comprador"] == "Secretaría de Administración y Finanzas"
    assert i38["titulo"].startswith("Adquisición de vehículos")
    assert (
        itp["DGCOBS-IE-N36-2026"]["comprador"] == "SECRETARIA DE SEGURIDAD Y PROTECCIÓN CIUDADANA"
    )
    assert number_year(n25) == "2026"


def test_morelos_direct_awards_are_not_open():
    """Las adjudicaciones directas (ADB, ADS) ya están asignadas: entran como adjudicadas."""
    adb = {r["numero"]: r for r in morelos.parse_page(read("morelos_adb.html"), "ADB")}
    assert not any(n.startswith("AA-") for n in adb)  # federal: ya viene de ComprasMX
    ad70 = adb["DGCOBS/CAB/AD70/2026"]
    assert ad70["estatus"] == "adjudicada"
    assert ad70["estatus_fuente"] == "Adjudicación directa"
    assert ad70["tipo_procedimiento"] == "Adjudicación directa"
    assert ad70["comprador"] == "SECRETARÍA DE DESARROLLO AGROPECUARIO"
    assert ad70["titulo"].startswith("ADQUISICIÓN DE MAQUINARIA PARA INFRAESTRUCTURA RURAL")


def test_hidalgo_bundle_links_dates_and_stage():
    recs = {r["numero"]: r for r in hidalgo.parse_bundle(read("hidalgo_main.js"), TODAY)}
    current = recs["EO-SIPDUS-N247-2026"]
    assert current["estatus"] == "abierta"
    assert current["publicado"] == "2026-12-14"
    assert current["registro"] == "2026-12-18"
    assert current["url"].endswith("/digital_files/procedures/2026/Lic/C66/N247/N247.rar")
    assert current["titulo"].startswith("Construcción de la pavimentación hidráulica")
    old = recs["EO-SOPOT-N112-2018"]
    assert old["estatus"] == "concluida"
    assert old["publicado"] == "2018-11-26"
    assert old["comprador"].startswith("Secretaría de Obras Públicas y Ordenamiento Territorial")
    assert old["url"].startswith("https://transparenciadocs.hidalgo.gob.mx/")
    assert recs["EO-SIPDUS-N240-2023"]["publicado"] == "2023-09-11"  # vigencia sin año


def test_hidalgo_sale_period_variants():
    assert hidalgo.sale_period("del 30 de noviembre al 7 de diciembre de 2020") == (
        "2020-11-30",
        "2020-12-07",
    )
    assert hidalgo.sale_period("del 24 de aoctubre al 3 de noviembre de 2022.")[0] == "2022-10-24"
    assert hidalgo.sale_period("del 31 de agosto a 11 de septiembre de 2026")[1] == "2026-09-11"
    assert hidalgo.sale_period("del 20 al 31 de octubre de 2015 de 2025", 2025)[0] == "2025-10-20"
    assert hidalgo.sale_period("del 30 de diciembre al 5 de enero de 2026")[0] == "2025-12-30"


def test_sinaloa_numbers_buyer_and_stage():
    data = sinaloa.props(read("sinaloa_ges.html"))
    slug = "secretaria-de-administracion-y-finanzas-ges"
    recs = {r["numero"]: r for r in sinaloa.parse_page(data, slug, TODAY)}
    assert set(recs) == {"GES 01/2017", "GES 22/2026", "GES 23/2026", "GES 24/2026"}
    assert recs["GES 22/2026"]["estatus"] == "concluida"  # trae acta de fallo
    g24 = recs["GES 24/2026"]
    assert g24["estatus"] == "en_evaluacion"  # trae acta de apertura
    assert g24["publicado"] == "2026-11-30"
    assert g24["comprador"] == "SECRETARÍA DE ADMINISTRACIÓN Y FINANZAS - GES"
    assert g24["url"].startswith("https://compranet.sinaloa.gob.mx/uploads/files/")
    assert g24["orden_gobierno"] == "GEM"
    # Sin acta de apertura y reciente: abierta (estimada).
    lic = next(x for x in data["Licitaciones"] if x["title"].endswith("24/2026"))
    data["Archivos"] = [a for a in data["Archivos"] if a["licitacion"] != lic["_id"]]
    fresh = {r["numero"]: r for r in sinaloa.parse_page(data, slug, date(2026, 12, 5))}
    assert fresh["GES 24/2026"]["estatus"] == "abierta"
    assert final_status(fresh["GES 24/2026"], date(2026, 12, 5)) == ("abierta", True)


def test_sinaloa_reads_daily_set_and_all_on_mondays():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if request.url.path == "/":
            return httpx.Response(200, text=read("sinaloa_inicio.html"))
        return httpx.Response(200, text=read("sinaloa_ges.html"))

    client = PoliteClient(min_interval=0, retries=0, transport=httpx.MockTransport(handler))
    recs = sinaloa.fetch_list(client, TODAY, backfill=False)  # lunes 14-12-2026: todas
    assert len(calls) == 4  # la principal y 3 dependencias, sin repetir
    assert len(recs) == 4
    calls.clear()
    sinaloa.fetch_list(client, date(2026, 12, 15), backfill=False)  # martes: las diarias
    assert calls == ["/", "/secretaria-de-administracion-y-finanzas-ges",
                     "/servicios-de-salud-de-sinaloa-sss-adquisiciones"]  # fmt: skip


def test_sinaloa_direct_awards_are_not_open():
    data = sinaloa.props(read("sinaloa_ges.html"))
    lic = dict(data["Licitaciones"][-1], title="ADJDUICACION DIRECTA ISIFE-ADE/OP-130-2026")
    data["Licitaciones"] = [lic]
    data["Archivos"] = []
    rec = sinaloa.parse_page(data, "secretaria-de-administracion-y-finanzas-ges", TODAY)[0]
    assert rec["numero"] == "ISIFE-ADE/OP-130-2026"
    assert rec["tipo_procedimiento"] == "Adjudicación directa"
    assert rec["estatus"] == "adjudicada"  # sin concurso: no se cuenta como abierta
