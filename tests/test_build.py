import json
from datetime import date

from supplysense import store
from supplysense.build import build_site, final_status, state_name

TODAY = date(2026, 11, 25)


def _awarded(i, monto, cat_title="SUMINISTRO DE VÁLVULAS DE COMPUERTA"):
    return {
        "id": f"cfe:{i}",
        "fuente": "cfe",
        "numero": f"CFE-0100-CA-{i}-2025",
        "titulo": cat_title,
        "estatus": "adjudicada",
        "publicado": f"2025-0{1 + i % 9}-10T10:00:00",
        "monto": monto,
        "ganadores": [f"EMPRESA {i % 3} SA DE CV"],
        "entidad": "Veracruz de Ignacio de la Llave",
        "tipo_contratacion": "Adquisición por Abastecimientos",
        "primera_vez": "2025-01-10",
    }


def _fixture(root):
    procs = {f"cfe:{i}": _awarded(i, 100_000 * (i + 1)) for i in range(40)}
    procs["cfe:900"] = {
        "id": "cfe:900",
        "fuente": "cfe",
        "numero": "CFE-0100-CA-900-2026",
        "titulo": "SUMINISTRO DE VÁLVULAS DE COMPUERTA PARA SUBESTACIÓN",
        "estatus": "abierta",
        "publicado": "2026-11-24T09:00:00",
        "apertura": "2026-12-04T09:00:00",
        "empresa": "CFE Distribución",
        "entidad": "CAMPECHE",
        "primera_vez": "2026-11-24",
    }
    procs["cfe:901"] = {**procs["cfe:900"], "id": "cfe:901", "apertura": "2026-11-20T09:00:00"}
    procs["pemex:L:1"] = {
        "id": "pemex:L:1",
        "fuente": "pemex",
        "numero": "P-1",
        "titulo": "Tubería de acero",
        "segmento": "Logística",
        "publicado": "2026-11-20T00:00:00",
        "primera_vez": "2026-11-20",
    }
    contracts = {
        "cmx:c:1": {
            "id": "cmx:c:1",
            "fuente": "comprasmx",
            "procedimiento_id": "cmx:E-1",
            "titulo": "Mantenimiento de gasoducto",
            "comprador": "CENTRO NACIONAL DE CONTROL DEL GAS NATURAL",
            "siglas": "CENAGAS",
            "proveedor": "DUCTOS DEL GOLFO SA DE CV",
            "proveedor_rfc": "DGO0101019A1",
            "monto": 100_000,
            "moneda": "USD",
            "firma": "2026-06-01",
            "primera_vez": "2026-06-01",
        },
    }
    store.save("procedimientos", procs, root)
    store.save("contratos", contracts, root)
    store.save_json(root / "externos" / "fix.json", {"2026-05-29": 19.5, "2026-06-01": 19.6})
    store.save_json(root / "estado_fuentes.json", {"cfe": {"ultima_ok": "2026-11-25"}})


def test_build_site_end_to_end(tmp_path):
    root, out = tmp_path / "data", tmp_path / "site"
    _fixture(root)
    summary = build_site(
        root, out, today=TODAY, cache_dir=tmp_path / "cache", raw_dir=tmp_path / "raw"
    )
    assert summary["procedimientos"] == 43
    meta = json.loads((out / "meta.json").read_text())
    fields = meta["indice_campos"]
    abiertas = [
        dict(zip(fields, row, strict=True))
        for row in json.loads((out / "abiertas.json").read_text())
    ]
    ids = {r["id"] for r in abiertas}
    assert "cfe:900" in ids
    assert "pemex:L:1" in ids
    assert "cfe:901" not in ids  # la apertura ya pasó: en evaluación
    cfe900 = next(r for r in abiertas if r["id"] == "cfe:900")
    assert cfe900["entidad"] == "Campeche"
    assert cfe900["comprador_id"] == "cfe-distribucion"
    precios = json.loads((out / "precios" / "valvulas.json").read_text())
    assert precios["n"] == 40
    assert precios["percentiles"]["50"] > 0
    ganadores = json.loads((out / "ganadores.json").read_text())
    usd = next(a for a in ganadores["recientes"] if a["id"] == "cmx:c:1")
    assert usd["monto_mxn"] == 1_960_000.0  # 100,000 USD x FIX del 1 de junio
    assert (out / "feed.xml").read_text().count("<entry>") == 2
    # Detalle, empresas e índice van comprimidos (GitHub Pages admite 1 GB por sitio).
    import gzip

    shards = sorted((out / "detalle").glob("*.json.gz"))
    assert shards
    assert not list((out / "detalle").glob("*.json"))
    detail = {}
    for path in shards:
        detail.update(json.loads(gzip.decompress(path.read_bytes())))
    assert detail["cfe:900"]["tipo"] == "procedimiento"
    assert meta["indice_archivos"]
    for name in meta["indice_archivos"]:
        assert json.loads(gzip.decompress((out / "indice" / f"{name}.json.gz").read_bytes()))
    assert list((out / "empresas").glob("*.json.gz"))


def test_no_personal_rfc_in_outputs(tmp_path):
    root, out = tmp_path / "data", tmp_path / "site"
    _fixture(root)
    build_site(root, out, today=TODAY, cache_dir=tmp_path / "cache", raw_dir=tmp_path / "raw")
    import re

    for path in out.rglob("*.json"):
        assert not re.search(r"\b[A-ZÑ&]{4}\d{6}[A-Z0-9]{3}\b", path.read_text()), path


def test_final_status_rules():
    assert final_status({"fuente": "pemex", "publicado": "2026-11-10T00:00:00"}, TODAY) == (
        "abierta",
        True,
    )
    assert final_status({"fuente": "pemex", "publicado": "2026-09-01T00:00:00"}, TODAY) == (
        "aviso",
        True,
    )
    assert final_status(
        {"fuente": "cfe", "estatus": "abierta", "apertura": "2026-11-01T09:00:00"}, TODAY
    ) == ("en_evaluacion", True)
    assert final_status({"fuente": "cfe", "estatus": "desierta"}, TODAY) == ("desierta", False)


def test_state_names_unified():
    assert state_name("VERACRUZ") == state_name("Veracruz de Ignacio de la Llave") == "Veracruz"
    assert state_name("MÉXICO") == "Estado de México"
    assert state_name("CAMPECHE") == "Campeche"


def test_comprasmx_is_read_from_raw_cache_with_seen_dates(tmp_path):
    from supplysense.build import load_comprasmx

    raw = tmp_path / "raw"
    raw.mkdir()
    header = [
        "Orden de gobierno",
        "Siglas de la Institución",
        "Institución",
        "Nombre de la UC",
        "Código del expediente",
        "Título del expediente",
        "Tipo Procedimiento",
        "Número de procedimiento/proyecto",
        "Tipo de contratación",
        "Entidad Federativa",
        "Fecha publicación",
        "Estatus procedimiento",
        "Fecha apertura",
        "Dirección del anuncio",
    ]
    row = [
        "APF",
        "IMSS",
        "INSTITUTO MEXICANO DEL SEGURO SOCIAL",
        "UC",
        "E-2026-9",
        "ADQUISICIÓN DE MEDICAMENTOS ONCOLÓGICOS",
        "LICITACIÓN PÚBLICA",
        "LA-9",
        "ADQUISICIONES",
        "JALISCO",
        "2026-11-20 10:00:00",
        "VIGENTE",
        "2026-12-01 10:00:00",
        "https://comprasmx.buengobierno.gob.mx/sitiopublico/#/sitiopublico/detalle/"
        "0123456789abcdef0123456789abcdef/procedimiento",
    ]
    text = "\n".join(",".join(f'"{c}"' for c in r) for r in (header, row)) + "\n"
    (raw / "Expedientes_ComprasMX_2026.csv").write_bytes(text.encode("latin-1"))
    procs, contracts, missing = load_comprasmx(raw, {"cmx:E-2026-9": "2026-11-21"}, TODAY)
    assert [p["id"] for p in procs] == ["cmx:E-2026-9"]
    assert procs[0]["primera_vez"] == "2026-11-21"
    assert procs[0]["motivo_alcance"] is None  # no es del sector energía
    assert contracts == []
    assert "Contratos_ComprasMX_2026.csv" in missing


def test_public_record_shrinks_links():
    from supplysense.build import public_record

    rec = {
        "id": "cmx:E-1",
        "fuente": "comprasmx",
        "comprador": "X",
        "comprador_nombre": "X",
        "url": "https://comprasmx.buengobierno.gob.mx/sitiopublico/#/sitiopublico/detalle/"
        "0123456789abcdef0123456789abcdef/procedimiento",
        "estatus_estimado": False,
    }
    out = public_record(rec)
    assert out["anuncio"] == "0123456789abcdef0123456789abcdef"
    assert "url" not in out
    assert "comprador" not in out
    assert "estatus_estimado" not in out


def test_compranet_history_becomes_awarded_procedures(tmp_path):
    from supplysense.build import load_comprasmx

    raw = tmp_path / "raw"
    raw.mkdir()
    header = [
        "Orden de gobierno",
        "Siglas de la Institución",
        "Institución",
        "Nombre de la UC",
        "Código del expediente",
        "Número de procedimiento",
        "Título del expediente",
        "Título del contrato",
        "Tipo Procedimiento",
        "Tipo de contratación",
        "Fecha de publicación",
        "Fecha de fallo",
        "Código del contrato",
        "Proveedor o contratista",
        "RFC",
        "Monto sin imp./maximo",
        "Dirección del anuncio",
    ]
    rows = [
        ["APF", "IMSS", "INSTITUTO MEXICANO DEL SEGURO SOCIAL", "UC", "E-2024-1", "LA-1",
         "SERVICIO DE LIMPIEZA", "LIMPIEZA ZONA NORTE", "LICITACIÓN PÚBLICA", "SERVICIOS",
         "2024-03-01 10:00:00", "2024-04-01 10:00:00", "C-1", "ACME SA DE CV", "ACM010101AAA",
         "1000000", "https://upcp-compranet.funcionpublica.gob.mx/"],
        ["APF", "IMSS", "INSTITUTO MEXICANO DEL SEGURO SOCIAL", "UC", "E-2024-1", "LA-1",
         "SERVICIO DE LIMPIEZA", "LIMPIEZA ZONA SUR", "LICITACIÓN PÚBLICA", "SERVICIOS",
         "2024-03-01 10:00:00", "2024-04-01 10:00:00", "C-2", "OTRA SA DE CV", "OTR010101AAA",
         "500000", "https://upcp-compranet.funcionpublica.gob.mx/"],
        ["APF", "SEP", "SECRETARÍA DE EDUCACIÓN PÚBLICA", "UC", "E-2024-2", "AA-2",
         "COMPRA DE PAPEL", "COMPRA DE PAPEL", "ADJUDICACIÓN DIRECTA", "ADQUISICIONES",
         "", "", "C-3", "PAPELERA SA DE CV", "PAP010101AAA", "20000", ""],
    ]  # fmt: skip
    text = "\n".join(",".join(f'"{c}"' for c in r) for r in (header, *rows)) + "\n"
    (raw / "Contratos_CompraNet2024.csv").write_bytes(text.encode("latin-1"))
    procs, contracts, missing = load_comprasmx(raw, {}, TODAY)
    assert sorted(p["id"] for p in procs) == ["cmx:E-2024-1", "cmx:E-2024-2"]
    first = next(p for p in procs if p["id"] == "cmx:E-2024-1")
    assert first["titulo"] == "SERVICIO DE LIMPIEZA"
    assert first["estatus"] == "adjudicada"
    assert first["historico"] == "CompraNet 2024"
    assert first["primera_vez"] == "2024-03-01"  # nunca cuenta como nueva
    assert "url" not in first  # el anuncio viejo ya no existe
    sin_fecha = next(p for p in procs if p["id"] == "cmx:E-2024-2")
    assert sin_fecha["primera_vez"] == "2024-12-31"
    assert [c["procedimiento_id"] for c in contracts] == ["cmx:E-2024-1"] * 2 + ["cmx:E-2024-2"]
    assert all(c["url"] is None for c in contracts)
    assert "Contratos_CompraNet2023.csv" in missing


def test_raw_files_keep_every_closed_year():
    from supplysense.sources.comprasmx import raw_files, url

    assert raw_files(2027)[:2] == [("historico", 2023), ("historico", 2024)]
    assert ("expedientes", 2025) in raw_files(2027)  # 2025 no se cae del sitio en 2027
    assert url("historico", 2024).endswith("/cnetassets/datos_abiertos_contratos_expedientes/"
                                           "Contratos_CompraNet2024.csv")  # fmt: skip
