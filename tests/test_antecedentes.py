"""La vez pasada: compras anteriores del mismo comprador con un objeto parecido."""

from __future__ import annotations

from datetime import date

from supplysense.antecedentes import find, tokens

TODAY = date(2026, 12, 14)


def proc(pid, buyer, titulo, publicado, estatus="concluida"):
    return {
        "id": pid,
        "comprador_id": buyer,
        "titulo": titulo,
        "publicado": publicado,
        "estatus": estatus,
        "numero": pid.upper(),
    }


def test_tokens_ignore_generic_words_and_numbers():
    assert tokens("Servicio integral de LIMPIEZA de oficinas centrales 2027") == {
        "limpieza",
        "oficinas",
        "centrales",
    }


def test_previous_purchases_of_the_same_buyer():
    procs = {
        p["id"]: p
        for p in (
            proc("hoy", "imss", "Servicio de limpieza integral de oficinas centrales 2027",
                 "2026-12-01", "abierta"),
            proc("p1", "imss", "Servicio de limpieza de oficinas centrales 2026", "2025-12-05",
                 "adjudicada"),
            proc("p2", "imss", "Limpieza de oficinas centrales 2025", "2024-12-01", "adjudicada"),
            proc("p3", "imss", "Limpieza de oficinas centrales (reprogramada)", "2026-11-25"),
            proc("otro", "issste", "Servicio de limpieza de oficinas centrales", "2025-06-01"),
            proc("viejo", "imss", "Limpieza de oficinas centrales", "2019-01-10"),
            proc("nada", "imss", "Adquisición de medicamentos oncológicos", "2025-05-05"),
        )
    }  # fmt: skip
    awards = [
        {"procedimiento_id": "p1", "ganadores": ["ACME SA DE CV"], "empresas": ["acme"],
         "monto_mxn": 1_000_000.0, "atipico": False},
        {"procedimiento_id": "p2", "ganadores": ["ACME SA DE CV"], "empresas": ["acme"],
         "monto_mxn": 900_000.0, "atipico": False},
    ]  # fmt: skip
    result = find(procs, awards, TODAY)
    assert set(result) == {"hoy"}  # solo convocatorias abiertas
    prev = result["hoy"]
    # p3 es de hace 6 días (la misma compra republicada), "otro" es de otro comprador, "viejo"
    # pasa de 4 años y "nada" no se parece.
    assert prev["veces"] == 2
    assert [u["id"] for u in prev["ultimas"]] == ["p1", "p2"]  # la más reciente primero
    assert prev["desde"] == "2024"
    assert prev["con_ganador"] == 2
    assert prev["ganador_frecuente"] == {
        "id": "acme",
        "nombre": "ACME SA DE CV",
        "veces": 2,
        "de": 2,
    }
    assert prev["ultimas"][0]["ganadores"] == [{"nombre": "ACME SA DE CV", "id": "acme"}]
    assert prev["ultimas"][0]["monto_mxn"] == 1_000_000.0


def test_atypical_amounts_are_not_shown():
    procs = {
        "hoy": proc("hoy", "cfe", "Suministro de transformadores de potencia", "2026-12-01",
                    "abierta"),
        "p1": proc("p1", "cfe", "Suministro de transformadores de potencia", "2025-03-01"),
    }  # fmt: skip
    awards = [{"procedimiento_id": "p1", "ganadores": ["VOLTRAN"], "empresas": ["voltran"],
               "monto_mxn": 9e12, "atipico": True}]  # fmt: skip
    entry = find(procs, awards, TODAY)["hoy"]["ultimas"][0]
    assert entry["ganadores"][0]["nombre"] == "VOLTRAN"
    assert "monto_mxn" not in entry
    assert find(procs, awards, TODAY)["hoy"]["ganador_frecuente"] is None  # una sola vez
