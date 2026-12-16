"""Del almacén ``data/`` a los archivos que lee el sitio (``web/public/data``).

* Las reglas (alcance, categorías, correcciones) se aplican aquí, no al descargar: cambiar una
  regla no exige volver a bajar nada.
* Los agregados de precios se calculan con DuckDB (percentiles por categoría, año, comprador).
* Todo es determinista: mismo ``data/`` y misma fecha producen los mismos archivos.

Salida:
  meta.json                 totales, fuentes, catálogos
  abiertas.json             convocatorias abiertas (filas completas para la tabla)
  indice/AAAA.json          índice compacto de búsqueda por año de publicación
  detalle/xx.json           registro completo por id, en 256 fragmentos
  precios.json              resumen por categoría
  precios/<categoria>.json  percentiles, serie anual, ganadores y adjudicaciones recientes
  ganadores.json            adjudicaciones recientes y empresas con más contratos
  empresas.json             índice de empresas; empresas/xx.json, su detalle
  compradores.json          compradores con su resumen
  feed.xml, feeds/*.xml     Atom con las convocatorias nuevas
"""

from __future__ import annotations

import gzip
import hashlib
import json
import math
import re
import shutil
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import duckdb

from . import antecedentes, feeds, fuentes, rules, semantica, store
from .dates import day_of
from .fuentes import FUENTES, POR_CLAVE, PORTALES
from .sources import comprasmx, pemex
from .text import company_key, fold, slug, title_name

RAW_DIR = Path(".cache/raw")
MIN_AMOUNT = 10_000
RECENT_MONTHS = 36
INDEX_FIELDS = (
    "id",
    "numero",
    "titulo",
    "fuente",
    "comprador_id",
    "entidad",
    "categoria",
    "estatus",
    "publicado",
    "apertura",
    "monto",
    "ganador",
    "primera_vez",
    "estatus_estimado",
    "sector",
)
STATUS_LABELS = {
    "abierta": "Abierta",
    "en_evaluacion": "En evaluación",
    "adjudicada": "Adjudicada",
    "desierta": "Desierta",
    "cancelada": "Cancelada",
    "suspendida": "Suspendida",
    "concluida": "Concluida",
    "aviso": "Aviso publicado",
    "otro": "Otro",
}
# Tablas por fuente, derivadas del registro único (fuentes.py).
SOURCE_LABELS = {f.clave: f.nombre for f in FUENTES}
SOURCE_SCOPE = {f.clave: f.ambito for f in FUENTES}
# Portales propios (estados, organismos autónomos y resúmenes del DOF): lo que se compra fuera
# de ComprasMX. Prefijo para el id del comprador.
STATE_SOURCES = {f.clave: f.prefijo_comprador for f in PORTALES.values()}
# Fuentes cuyo estatus de "abierta" viene de la propia fuente (no se estima).
OFFICIAL_STATUS = {f.clave for f in FUENTES if f.estatus_oficial}
# Adjudicaciones con ganador y monto en el propio procedimiento.
AWARD_SOURCES = {f.clave for f in FUENTES if f.adjudicaciones}
# Fuentes que publican el importe con IVA; para comparar se quita [SUPUESTO: 16%].
IVA = 1.16
# Una abierta sin fecha de apertura se da por concluida después de este tiempo [SUPUESTO].
STATE_STALE_DAYS = 60
STALE_DAYS = {f.clave: f.dias_vigencia for f in FUENTES if f.dias_vigencia}
_WORD = re.compile(r"[a-z0-9]{4,}")
_STOP = {
    "para",
    "servicio",
    "servicios",
    "suministro",
    "adquisicion",
    "contratacion",
    "diversos",
    "diversas",
    "material",
    "materiales",
    "equipo",
    "equipos",
    "conforme",
    "anexo",
    "tecnico",
    "partida",
    "partidas",
    "general",
    "trabajos",
    "entre",
    "otros",
    "sobre",
    "segun",
    "durante",
}


# Nombres de estado unificados entre fuentes ("VERACRUZ" y "Veracruz de Ignacio de la Llave"
# son el mismo filtro). "México" en ComprasMX y CFE es el Estado de México.
STATES = {
    fold(name): name
    for name in (
        "Aguascalientes",
        "Baja California",
        "Baja California Sur",
        "Campeche",
        "Chiapas",
        "Chihuahua",
        "Ciudad de México",
        "Coahuila",
        "Colima",
        "Durango",
        "Estado de México",
        "Guanajuato",
        "Guerrero",
        "Hidalgo",
        "Jalisco",
        "Michoacán",
        "Morelos",
        "Nayarit",
        "Nuevo León",
        "Oaxaca",
        "Puebla",
        "Querétaro",
        "Quintana Roo",
        "San Luis Potosí",
        "Sinaloa",
        "Sonora",
        "Tabasco",
        "Tamaulipas",
        "Tlaxcala",
        "Veracruz",
        "Yucatán",
        "Zacatecas",
    )
}
STATE_ALIASES = {
    "mexico": "Estado de México",
    "coahuila de zaragoza": "Coahuila",
    "michoacan de ocampo": "Michoacán",
    "veracruz de ignacio de la llave": "Veracruz",
    "distrito federal": "Ciudad de México",
    "cdmx": "Ciudad de México",
}


def state_name(value: str | None) -> str | None:
    if not value:
        return None
    key = re.sub(r"\s+", " ", fold(value)).strip()
    return STATE_ALIASES.get(key) or STATES.get(key) or value.strip().title()


# ── utilidades ────────────────────────────────────────────────────────────────


def shard(key: str) -> str:
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:2]


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def write_json_gz(path: Path, value: Any) -> None:
    """JSON comprimido (``.json.gz``) para los fragmentos grandes: detalle, empresas e índice.
    GitHub Pages admite hasta 1 GB por sitio; comprimidos pesan una quinta parte. El navegador
    los descomprime (``web/src/lib/data.js``). Sin fecha en la cabecera: salida reproducible."""
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    path.write_bytes(gzip.compress(raw, compresslevel=6, mtime=0))


def fx_rate(fix: dict[str, float], day: str | None) -> float | None:
    if not fix:
        return None
    if day:
        for back in range(0, 15):
            key = (date.fromisoformat(day[:10]) - timedelta(days=back)).isoformat()
            if key in fix:
                return fix[key]
    return fix[max(fix)]


def tokens(text: str | None) -> set[str]:
    return {w for w in _WORD.findall(fold(text)) if w not in _STOP}


def apply_corrections(records: dict[str, dict[str, Any]]) -> list[str]:
    """Aplica ``reglas/correcciones.csv``; devuelve las que ya no coinciden con la fuente."""
    stale = []
    for corr in rules.corrections():
        rec = records.get(corr.id)
        if rec is None:
            continue
        if str(rec.get(corr.campo)) != corr.valor_original:
            stale.append(corr.id)
            continue
        value: Any = corr.valor_corregido
        if isinstance(rec.get(corr.campo), float):
            value = float(value)
        rec[corr.campo] = value
        rec.setdefault("correcciones", []).append(
            {"campo": corr.campo, "original": corr.valor_original, "motivo": corr.motivo}
        )
    return stale


# ── normalización final de registros ─────────────────────────────────────────


def cfe_companies(procs: dict[str, dict[str, Any]]) -> dict[str, str]:
    """Clave de empresa de CFE (``CFE-0100-...``) → nombre, aprendida de los detalles."""
    seen: dict[str, Counter[str]] = defaultdict(Counter)
    for rec in procs.values():
        if rec["fuente"] == "cfe" and rec.get("empresa"):
            code = rec["numero"].split("-")[1] if rec["numero"].count("-") >= 2 else None
            if code:
                seen[code][rec["empresa"]] += 1
    return {code: names.most_common(1)[0][0] for code, names in seen.items()}


def buyer_of(rec: dict[str, Any], cfe_names: dict[str, str]) -> tuple[str, str]:
    """(id, nombre) del comprador para agrupar y mostrar."""
    if rec["fuente"] == "cfe":
        code = rec["numero"].split("-")[1] if rec["numero"].count("-") >= 2 else ""
        name = rec.get("empresa") or cfe_names.get(code) or "CFE"
        name = re.sub(r"\s+-\s+", " ", name)
        if not name.upper().startswith("CFE"):
            name = f"CFE {name}"
        return slug(name), name
    if rec["fuente"] == "pemex":
        name = f"PEMEX {rec.get('segmento', '')}".strip()
        return slug(name), name
    if rec["fuente"] in STATE_SOURCES:
        name = title_name(rec.get("comprador")) or SOURCE_LABELS[rec["fuente"]]
        entidad = PORTALES[rec["fuente"]].entidad
        label = f"{name} ({entidad})" if entidad and fold(entidad) not in fold(name) else name
        return f"{STATE_SOURCES[rec['fuente']]}-{slug(name)}", label
    siglas = rec.get("siglas") or ""
    buyer = rules.match_buyer(rec.get("comprador"), siglas)
    if buyer:
        return slug(buyer.siglas), buyer.nombre
    name = title_name(rec.get("comprador")) or siglas or "Sin comprador"
    return slug(siglas or name), name


def number_key(numero: str | None) -> str:
    """Número de procedimiento comparable entre fuentes: sin espacios ni signos."""
    return re.sub(r"[^a-z0-9]", "", fold(numero))


def final_status(rec: dict[str, Any], today: date) -> tuple[str, bool]:
    """Estatus para el sitio y si es estimado. PEMEX no publica estatus: un aviso se trata
    como abierto ``pemex.OPEN_DAYS`` días tras su publicación. Una convocatoria abierta cuya
    apertura de propuestas ya pasó se muestra en evaluación."""
    if rec["fuente"] == "pemex":
        published = day_of(rec.get("publicado"))
        if published and (today - date.fromisoformat(published)).days <= pemex.OPEN_DAYS:
            return "abierta", True
        return "aviso", True
    status = rec.get("estatus") or "otro"
    iso = today.isoformat()
    if rec["fuente"] in STATE_SOURCES and status == "en_evaluacion":
        # En evaluación sin novedad por meses: el procedimiento ya terminó.
        last = day_of(rec.get("apertura") or rec.get("publicado") or rec.get("primera_vez"))
        if last and (today - date.fromisoformat(last)).days > STATE_STALE_DAYS:
            return "concluida", True
        year = re.search(r"(20\d{2})\b", rec.get("numero") or "")
        if not rec.get("apertura") and year and int(year.group(1)) < today.year:
            return "concluida", True
        return status, rec["fuente"] not in OFFICIAL_STATUS and not rec.get("estatus_oficial")
    if rec["fuente"] in STATE_SOURCES and status == "abierta":
        # Los portales propios solo muestran lo vigente: el estatus sale de las fechas.
        official = rec["fuente"] in OFFICIAL_STATUS or bool(rec.get("estatus_oficial"))
        estimated = not official
        if rec.get("fallo") and rec["fallo"][:10] < iso:
            return "concluida", True
        if rec.get("apertura") and rec["apertura"][:10] < iso:
            # La fuente nunca lo cerró (Periódico Oficial): pasado el plazo, concluida.
            days = (today - date.fromisoformat(rec["apertura"][:10])).days
            return ("concluida" if days > STATE_STALE_DAYS else "en_evaluacion"), True
        if rec.get("apertura"):
            return "abierta", estimated
        if official:  # la fuente dice que está vigente y no da fecha de apertura
            published = day_of(rec.get("publicado"))
            limit = STALE_DAYS.get(rec["fuente"], STATE_STALE_DAYS)
            if published and (today - date.fromisoformat(published)).days > limit:
                return "concluida", True  # la fuente dejó de actualizarse o no lo cerró
            return "abierta", False
        published = day_of(rec.get("publicado"))
        if published:
            stale_days = STALE_DAYS.get(rec["fuente"], STATE_STALE_DAYS)
            if (today - date.fromisoformat(published)).days > stale_days:
                return "concluida", True
            return "abierta", estimated
        # Sin ninguna fecha: si el año del número ya pasó, concluida; si no, solo un aviso.
        year = re.search(r"(20\d{2})", rec.get("numero") or "")
        if year and int(year.group(1)) < today.year:
            return "concluida", True
        return "aviso", True
    if status == "abierta" and rec.get("apertura") and rec["apertura"][:10] < iso:
        return "en_evaluacion", True
    return status, False


# ── construcción ─────────────────────────────────────────────────────────────


def load_comprasmx(
    cache_dir: Path, seen: dict[str, str], today: date
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    """Lee de la caché el histórico de CompraNet (2023 y 2024) y todos los años de ComprasMX,
    del más viejo al más nuevo: si un expediente aparece en dos archivos, gana el más nuevo.
    Devuelve expedientes, contratos y los archivos que faltaban."""
    from .pipeline import first_seen, raw_path

    procs: list[dict[str, Any]] = []
    contracts: list[dict[str, Any]] = []
    missing: list[str] = []
    for kind, year in comprasmx.raw_files(today.year):
        path = raw_path(cache_dir, kind, year)
        if not path.exists():
            missing.append(path.name)
            continue
        if kind == "historico":
            hist_procs, hist_contracts = comprasmx.parse_history(path, year)
            # Nunca cuentan como "nuevas": sin fecha, se fechan al cierre de su año.
            for rec in (*hist_procs, *hist_contracts):
                rec["primera_vez"] = (
                    seen.get(rec["id"]) or day_of(rec.get("publicado")) or (f"{year}-12-31")
                )
            procs += hist_procs
            contracts += hist_contracts
            continue
        target = procs if kind == "expedientes" else contracts
        for rec in comprasmx.parse_file(path, kind):
            rec["primera_vez"] = seen.get(rec["id"]) or first_seen(None, rec, today)
            target.append(rec)
    return procs, contracts, missing


def prepare(root: Path, today: date, cache_dir: Path = RAW_DIR) -> dict[str, Any]:
    procs = store.load("procedimientos", root)
    contracts = store.load("contratos", root)
    seen = store.load_seen(root)
    cmx_procs, cmx_contracts, missing = load_comprasmx(cache_dir, seen, today)
    procs.update({r["id"]: r for r in cmx_procs})
    contracts.update({r["id"]: r for r in cmx_contracts})
    # Lo que un portal propio publica con número federal ya viene en ComprasMX, y lo que el DOF
    # resume de un portal que ya leemos (Banxico, OAJ…) tampoco se repite.
    federal_numbers = {number_key(r.get("numero")) for r in cmx_procs if r.get("numero")}
    portal_numbers = {
        number_key(r.get("numero"))
        for r in procs.values()
        if r["fuente"] in STATE_SOURCES and r["fuente"] != "dof" and r.get("numero")
    }
    federal_numbers.discard("")
    portal_numbers.discard("")
    duplicates = [
        k
        for k, r in procs.items()
        if r["fuente"] in STATE_SOURCES
        and (
            number_key(r.get("numero")) in federal_numbers
            or (r["fuente"] == "dof" and number_key(r.get("numero")) in portal_numbers)
        )
    ]
    for key in duplicates:
        del procs[key]
    stale = apply_corrections(procs) + apply_corrections(contracts)

    # Categorías y sector con las reglas vigentes.
    for collection in (procs, contracts):
        for rec in collection.values():
            text = f"{rec.get('titulo') or ''} {rec.get('descripcion') or ''}"
            if rec["fuente"] not in ("cfe", "pemex"):
                rec["motivo_alcance"] = rules.scope_reason(
                    rec.get("comprador"), rec.get("siglas"), text
                )
            rec["sector"] = rules.sector_of(rec.get("motivo_alcance"))
            rec["categoria"] = rules.categorize(text, rec.get("tipo_contratacion"))
            rec["entidad"] = state_name(rec.get("entidad"))

    cfe_names = cfe_companies(procs)
    buyers: dict[str, str] = {}
    for collection in (procs, contracts):
        for rec in collection.values():
            bid, bname = buyer_of(rec, cfe_names)
            rec["comprador_id"], rec["comprador_nombre"] = bid, bname
            buyers.setdefault(bid, bname)
    for rec in procs.values():
        rec["estatus"], rec["estatus_estimado"] = final_status(rec, today)

    fix = {k: float(v) for k, v in store.load_json(root / "externos" / "fix.json", {}).items()}
    awards = build_awards(procs, contracts, fix)
    return {
        "procs": procs,
        "contracts": contracts,
        "awards": awards,
        "buyers": buyers,
        "fix": fix,
        "stale_corrections": stale,
        "comprasmx_faltantes": missing,
        "duplicados_estatales": len(duplicates),
        "estado": store.load_json(root / "estado_fuentes.json", {}),
    }


def build_awards(
    procs: dict[str, dict[str, Any]], contracts: dict[str, dict[str, Any]], fix: dict[str, float]
) -> list[dict[str, Any]]:
    """Adjudicaciones con monto en pesos: procedimientos adjudicados de CFE (un monto por
    procedimiento) y contratos de ComprasMX (un monto por contrato, en dólares → FIX)."""
    awards: list[dict[str, Any]] = []
    for rec in procs.values():
        if (
            rec["fuente"] not in AWARD_SOURCES
            or rec.get("estatus") != "adjudicada"
            or not rec.get("monto")
        ):
            continue
        awards.append(
            {
                "id": rec["id"],
                "procedimiento_id": rec["id"],
                "fuente": rec["fuente"],
                "titulo": rec["titulo"],
                "numero": rec["numero"],
                "categoria": rec["categoria"],
                "sector": rec["sector"],
                "comprador_id": rec["comprador_id"],
                "entidad": rec.get("entidad"),
                "tipo_contratacion": rec.get("tipo_contratacion"),
                "tipo_procedimiento": rec.get("tipo_procedimiento"),
                "fecha": day_of(rec.get("fallo") or rec.get("publicado")),
                "monto_mxn": round(rec["monto"] / IVA, 2)
                if POR_CLAVE[rec["fuente"]].iva_incluido or rec.get("monto_nota") == "con IVA"
                else rec["monto"],
                "moneda": "MXN",
                "ganadores": rec.get("ganadores") or [],
            }
        )
    for rec in contracts.values():
        if not rec.get("monto"):
            continue
        fecha = day_of(rec.get("firma") or rec.get("fallo") or rec.get("publicado"))
        moneda = (rec.get("moneda") or "MXN").upper()
        if moneda == "MXN":
            mxn = rec["monto"]
        elif moneda == "USD" and (rate := fx_rate(fix, fecha)):
            mxn = round(rec["monto"] * rate, 2)
        else:
            continue
        awards.append(
            {
                "id": rec["id"],
                "procedimiento_id": rec.get("procedimiento_id"),
                "fuente": "comprasmx",
                "titulo": rec["titulo"],
                "numero": rec.get("numero_contrato") or rec.get("numero_procedimiento"),
                "categoria": rec["categoria"],
                "sector": rec["sector"],
                "comprador_id": rec["comprador_id"],
                "entidad": rec.get("entidad"),
                "tipo_contratacion": rec.get("tipo_contratacion"),
                "tipo_procedimiento": rec.get("tipo_procedimiento"),
                "fecha": fecha,
                "monto_mxn": mxn,
                "moneda": moneda,
                "monto_original": rec["monto"],
                "ganadores": [rec["proveedor"]] if rec.get("proveedor") else [],
                "proveedor_rfc": rec.get("proveedor_rfc"),
            }
        )
    # Montos atípicos: arriba del P99 de su categoría o debajo del mínimo útil.
    by_cat: dict[str, list[float]] = defaultdict(list)
    for a in awards:
        by_cat[a["categoria"]].append(a["monto_mxn"])
    p99 = {}
    for cat, values in by_cat.items():
        values.sort()
        p99[cat] = values[min(len(values) - 1, math.floor(0.99 * len(values)))]
    for a in awards:
        a["atipico"] = a["monto_mxn"] < MIN_AMOUNT or a["monto_mxn"] > p99[a["categoria"]]
        a["empresas"] = [k for k in (company_key(g) for g in a["ganadores"]) if k]
    awards.sort(key=lambda a: (a["fecha"] or "", a["id"]), reverse=True)
    return awards


def price_tables(awards: list[dict[str, Any]], today: date, cache: Path) -> dict[str, Any]:
    """Percentiles por categoría (recientes), serie anual y por tipo, con DuckDB."""
    cache.mkdir(parents=True, exist_ok=True)
    rows = cache / "adjudicaciones.jsonl"
    with rows.open("w", encoding="utf-8") as fh:
        for a in awards:
            if not a["atipico"] and a["fecha"]:
                fh.write(
                    json.dumps(
                        {
                            "categoria": a["categoria"],
                            "fecha": a["fecha"],
                            "monto": a["monto_mxn"],
                            "tipo": a.get("tipo_contratacion") or "Sin dato",
                            "comprador": a["comprador_id"],
                            "fuente": a["fuente"],
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
    since = (today.replace(day=1) - timedelta(days=RECENT_MONTHS * 30)).isoformat()
    con = duckdb.connect()
    con.execute(
        "CREATE TABLE adj AS SELECT categoria, CAST(fecha AS DATE) AS fecha,"
        " monto::DOUBLE AS monto, tipo, comprador, fuente"
        " FROM read_json(?, format='newline_delimited',"
        " columns={categoria:'VARCHAR', fecha:'VARCHAR', monto:'DOUBLE', tipo:'VARCHAR',"
        " comprador:'VARCHAR', fuente:'VARCHAR'})",
        [str(rows)],
    )
    qs = [round(x / 100, 2) for x in range(5, 100, 5)]
    recent = con.execute(
        "SELECT categoria, count(*), quantile_cont(monto, ?), avg(monto), min(fecha), max(fecha)"
        " FROM adj WHERE fecha >= ? GROUP BY 1",
        [qs, since],
    ).fetchall()
    yearly = con.execute(
        "SELECT categoria, year(fecha) AS anio, count(*),"
        " quantile_cont(monto, [0.25, 0.5, 0.75]) FROM adj GROUP BY 1, 2 ORDER BY 1, 2"
    ).fetchall()
    by_type = con.execute(
        "SELECT categoria, tipo, count(*), quantile_cont(monto, [0.25, 0.5, 0.75])"
        " FROM adj WHERE fecha >= ? GROUP BY 1, 2 HAVING count(*) >= 10 ORDER BY 1, 3 DESC",
        [since],
    ).fetchall()
    con.close()
    out: dict[str, Any] = defaultdict(lambda: {"anual": [], "por_tipo": []})
    for cat, n, qvals, mean, first, last in recent:
        out[cat].update(
            {
                "n": n,
                "percentiles": {
                    str(int(q * 100)): round(v, 2) for q, v in zip(qs, qvals, strict=True)
                },
                "promedio": round(mean, 2),
                "desde": str(first),
                "hasta": str(last),
            }
        )
    for cat, anio, n, q in yearly:
        out[cat]["anual"].append(
            {
                "anio": anio,
                "n": n,
                "p25": round(q[0], 2),
                "p50": round(q[1], 2),
                "p75": round(q[2], 2),
            }
        )
    for cat, tipo, n, q in by_type:
        out[cat]["por_tipo"].append(
            {
                "tipo": tipo,
                "n": n,
                "p25": round(q[0], 2),
                "p50": round(q[1], 2),
                "p75": round(q[2], 2),
            }
        )
    return dict(out)


def hhi(shares: list[float]) -> int:
    total = sum(shares)
    return round(sum((s / total * 100) ** 2 for s in shares)) if total else 0


def similar_awards(
    procs: dict[str, dict[str, Any]], awards: list[dict[str, Any]], today: date
) -> dict[str, list[dict[str, Any]]]:
    """Para cada convocatoria abierta, hasta 5 adjudicaciones parecidas de los últimos 5 años
    (misma categoría y palabras en común, ponderadas por rareza)."""
    since = (today - timedelta(days=5 * 365)).isoformat()
    pool = [a for a in awards if (a["fecha"] or "") >= since and not a["atipico"]]
    postings: dict[str, list[int]] = defaultdict(list)
    for i, a in enumerate(pool):
        for t in tokens(a["titulo"]):
            postings[t].append(i)
    n = len(pool) or 1
    idf = {t: math.log(n / len(ids)) for t, ids in postings.items() if len(ids) <= 1500}
    result: dict[str, list[dict[str, Any]]] = {}
    for rec in procs.values():
        if rec["estatus"] not in ("abierta", "en_evaluacion"):
            continue
        scores: Counter[int] = Counter()
        for t in tokens(rec["titulo"]):
            weight = idf.get(t)
            if weight:
                for i in postings[t]:
                    scores[i] += weight
        best = []
        for i, score in scores.most_common(60):
            a = pool[i]
            if a["procedimiento_id"] == rec["id"]:
                continue
            bonus = 1.5 if a["categoria"] == rec["categoria"] else 1.0
            best.append((score * bonus, i))
        best.sort(reverse=True)
        if best and best[0][0] >= 4:
            result[rec["id"]] = [
                {
                    k: pool[i][k]
                    for k in (
                        "id",
                        "procedimiento_id",
                        "titulo",
                        "fecha",
                        "monto_mxn",
                        "ganadores",
                        "comprador_id",
                        "fuente",
                    )
                }
                for score, i in best[:5]
                if score >= 3
            ]
    return result


def number_year(rec: dict[str, Any]) -> str:
    """Año al final del número (``…-2026``, ``…/2025``); si no hay, ``0000``."""
    m = re.search(r"(20\d{2})\W*$", rec.get("numero") or "")
    return m.group(1) if m else "0000"


def compact_row(rec: dict[str, Any]) -> list[Any]:
    return [
        rec["id"],
        rec.get("numero"),
        (rec.get("titulo") or "")[:140],
        rec["fuente"],
        rec["comprador_id"],
        rec.get("entidad"),
        rec["categoria"],
        rec["estatus"],
        day_of(rec.get("publicado")),
        day_of(rec.get("apertura")),
        rec.get("monto"),
        _short((rec.get("ganadores") or [None])[0], 60),
        rec.get("primera_vez"),
        1 if rec.get("estatus_estimado") else 0,
        rec.get("sector"),
    ]


PUBLIC_DROP = {
    "archivo",
    "detalle_leido",
    "campos_detalle",
    "fuente_id",
    "siglas",
    "convocatoria_archivo",
    "actas",
    "documentos",
}
CONTRACT_FIELDS = (
    "id",
    "numero_contrato",
    "proveedor",
    "proveedor_rfc",
    "proveedor_tipo",
    "estratificacion",
    "monto",
    "monto_min",
    "moneda",
    "firma",
    "inicio",
    "fin",
    "estatus_contrato",
)
MAX_EMBEDDED_CONTRACTS = 20
_ANUNCIO = re.compile(r"/detalle/([0-9a-f]{20,40})/")
MAX_DESCRIPTION = 700


def _short(text: str | None, limit: int) -> str | None:
    if not text or len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def public_record(rec: dict[str, Any]) -> dict[str, Any]:
    """Registro para el detalle del sitio, sin campos internos ni repetidos. La liga de
    ComprasMX se reduce a su identificador y la de CFE (siempre la misma) se omite."""
    out = {
        k: v for k, v in rec.items() if k not in PUBLIC_DROP and v not in (None, "", [], {}, False)
    }
    if out.get("comprador_nombre"):
        out.pop("comprador", None)
    if rec["fuente"] == "comprasmx" and rec.get("url"):
        m = _ANUNCIO.search(rec["url"])
        if m:
            out["anuncio"] = m.group(1)
            out.pop("url", None)
    elif rec["fuente"] == "cfe":
        out.pop("url", None)
    if out.get("descripcion"):
        out["descripcion"] = _short(out["descripcion"], MAX_DESCRIPTION)
    if rec.get("ganadores"):
        out["ganadores_ids"] = [company_key(g) for g in rec["ganadores"]]
    if rec.get("proveedor"):
        out["proveedor_id"] = company_key(rec["proveedor"])
    return out


def contract_summary(rec: dict[str, Any]) -> dict[str, Any]:
    """Contrato dentro del detalle de su procedimiento: solo lo propio del contrato."""
    out = {k: rec[k] for k in CONTRACT_FIELDS if rec.get(k) not in (None, "", [], {})}
    if rec.get("proveedor"):
        out["proveedor_id"] = company_key(rec["proveedor"])
    return out


def build_site(
    root: Path,
    out: Path,
    *,
    today: date,
    cache_dir: Path = Path(".cache/build"),
    raw_dir: Path = RAW_DIR,
) -> dict[str, Any]:
    data = prepare(root, today, raw_dir)
    procs, contracts, awards = data["procs"], data["contracts"], data["awards"]
    buyers, estado = data["buyers"], data["estado"]
    names = rules.category_names()
    groups = rules.category_groups()

    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    # Abiertas y similares.
    similar = similar_awards(procs, awards, today)
    previous = antecedentes.find(procs, awards, today)
    open_recs = sorted(
        (r for r in procs.values() if r["estatus"] == "abierta"),
        key=lambda r: (r.get("publicado") or "", r["id"]),
        reverse=True,
    )
    write_json(out / "abiertas.json", [compact_row(r) for r in open_recs])

    # Índice por año y sector: buscar en energía solo baja la parte de energía.
    by_year: dict[tuple[str, str], list[list[Any]]] = defaultdict(list)
    for rec in sorted(
        procs.values(), key=lambda r: (r.get("publicado") or "", r["id"]), reverse=True
    ):
        # Sin fecha de publicación (SEAPAL, Colima, Nuevo León…), el año de la apertura o el
        # del número ("EA-N25-2026", "ADA-926088944-001-2025").
        year = (rec.get("publicado") or rec.get("apertura") or "")[:4] or number_year(rec)
        by_year[(year, rec.get("sector") or "general")].append(compact_row(rec))
    for (year, sector), rows in by_year.items():
        write_json_gz(out / "indice" / f"{year}-{sector}.json.gz", rows)
    years_index = sorted({year for year, _ in by_year}, reverse=True)

    # Detalle por fragmentos (procedimientos y contratos).
    contracts_by_proc: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for c in contracts.values():
        if c.get("procedimiento_id"):
            contracts_by_proc[c["procedimiento_id"]].append(contract_summary(c))
    shards: dict[str, dict[str, Any]] = defaultdict(dict)
    for rec in procs.values():
        item = public_record(rec)
        item["tipo"] = "procedimiento"
        if rec["id"] in similar:
            item["similares"] = similar[rec["id"]]
        if rec["id"] in previous:
            item["la_vez_pasada"] = previous[rec["id"]]
        if rec["id"] in contracts_by_proc:
            linked = sorted(
                contracts_by_proc[rec["id"]], key=lambda c: (-(c.get("monto") or 0), c["id"])
            )
            item["contratos"] = linked[:MAX_EMBEDDED_CONTRACTS]
            if len(linked) > MAX_EMBEDDED_CONTRACTS:
                item["contratos_total"] = len(linked)
                item["contratos_monto_total"] = round(sum(c.get("monto") or 0 for c in linked), 2)
        shards[shard(rec["id"])][rec["id"]] = item
    for c in contracts.values():
        if c.get("procedimiento_id") in procs:
            continue  # ya va dentro del detalle de su procedimiento
        item = public_record(c)
        item["tipo"] = "contrato"
        shards[shard(c["id"])][c["id"]] = item
    for key, items in shards.items():
        write_json_gz(out / "detalle" / f"{key}.json.gz", items)

    # Precios.
    tables = price_tables(awards, today, cache_dir)
    awards_by_cat: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for a in awards:
        awards_by_cat[a["categoria"]].append(a)
    resumen = []
    since_recent = (today - timedelta(days=RECENT_MONTHS * 30)).isoformat()
    for cat, table in sorted(tables.items()):
        if "n" not in table:
            continue
        cat_awards = [a for a in awards_by_cat[cat] if not a["atipico"]]
        recent = [a for a in cat_awards if (a["fecha"] or "") >= since_recent]
        winners: Counter[str] = Counter()
        winner_names: dict[str, str] = {}
        for a in recent:
            for key, name in zip(a["empresas"], a["ganadores"], strict=False):
                winners[key] += a["monto_mxn"] / max(len(a["empresas"]), 1)
                winner_names.setdefault(key, name)
        top = [
            {"id": k, "nombre": winner_names[k], "monto": round(v, 2)}
            for k, v in winners.most_common(15)
        ]
        detail = {
            "codigo": cat,
            "nombre": names.get(cat, cat),
            "grupo": groups.get(cat, "general"),
            **table,
            "concentracion_hhi": hhi(list(winners.values())),
            "ganadores": top,
            "recientes": [
                {
                    k: a[k]
                    for k in (
                        "id",
                        "procedimiento_id",
                        "titulo",
                        "fecha",
                        "monto_mxn",
                        "ganadores",
                        "comprador_id",
                        "fuente",
                    )
                }
                for a in cat_awards[:60]
            ],
        }
        write_json(out / "precios" / f"{cat}.json", detail)
        resumen.append(
            {
                "codigo": cat,
                "nombre": names.get(cat, cat),
                "grupo": groups.get(cat, "general"),
                "n": table["n"],
                "p25": table["percentiles"]["25"],
                "p50": table["percentiles"]["50"],
                "p75": table["percentiles"]["75"],
            }
        )
    write_json(out / "precios.json", resumen)

    # Empresas.
    companies: dict[str, dict[str, Any]] = {}
    for a in awards:
        share = a["monto_mxn"] / max(len(a["empresas"]), 1)
        for key, name in zip(a["empresas"], a["ganadores"], strict=False):
            c = companies.setdefault(
                key,
                {
                    "id": key,
                    "nombres": Counter(),
                    "n": 0,
                    "monto": 0.0,
                    "categorias": Counter(),
                    "compradores": Counter(),
                    "adjudicaciones": [],
                    "rfc": None,
                },
            )
            c["nombres"][name] += 1
            c["n"] += 1
            c["monto"] += share
            c["categorias"][a["categoria"]] += 1
            c["compradores"][a["comprador_id"]] += 1
            if a.get("proveedor_rfc"):
                c["rfc"] = a["proveedor_rfc"]
            if len(c["adjudicaciones"]) < 15:
                c["adjudicaciones"].append(
                    {
                        k: a[k]
                        for k in (
                            "id",
                            "procedimiento_id",
                            "titulo",
                            "fecha",
                            "monto_mxn",
                            "comprador_id",
                            "fuente",
                            "categoria",
                        )
                    }
                    | {"compartida": len(a["empresas"]) > 1}
                )
    company_index = []
    company_shards: dict[str, dict[str, Any]] = defaultdict(dict)
    for key, c in companies.items():
        nombre = c["nombres"].most_common(1)[0][0]
        fechas = [x["fecha"] for x in c["adjudicaciones"] if x["fecha"]]
        company_index.append(
            [
                key,
                nombre,
                c["n"],
                round(c["monto"], 2),
                c["categorias"].most_common(1)[0][0],
                fechas[0] if fechas else None,
            ]
        )
        company_shards[shard(key)][key] = {
            "id": key,
            "nombre": nombre,
            "otros_nombres": [n for n, _ in c["nombres"].most_common(5)][1:],
            "rfc": c["rfc"],
            "n": c["n"],
            "monto": round(c["monto"], 2),
            "categorias": c["categorias"].most_common(8),
            "compradores": c["compradores"].most_common(8),
            "adjudicaciones": c["adjudicaciones"],
        }
    company_index.sort(key=lambda r: (-r[3], r[0]))
    write_json(out / "empresas.json", company_index)
    for key, items in company_shards.items():
        write_json_gz(out / "empresas" / f"{key}.json.gz", items)

    # Compradores.
    buyer_stats: dict[str, dict[str, Any]] = {
        bid: {
            "id": bid,
            "nombre": name,
            "procedimientos": 0,
            "abiertas": 0,
            "adjudicado": 0.0,
            "categorias": Counter(),
            "proveedores": Counter(),
            "entidades": Counter(),
            "energia": 0,
        }
        for bid, name in buyers.items()
    }
    for rec in procs.values():
        b = buyer_stats[rec["comprador_id"]]
        b["procedimientos"] += 1
        b["abiertas"] += rec["estatus"] == "abierta"
        b["energia"] += rec.get("sector") == "energia"
        b["categorias"][rec["categoria"]] += 1
        if rec.get("entidad"):
            b["entidades"][rec["entidad"]] += 1
    for a in awards:
        b = buyer_stats[a["comprador_id"]]
        b["adjudicado"] += a["monto_mxn"]
        for key in a["empresas"]:
            b["proveedores"][key] += 1
    company_names = {row[0]: row[1] for row in company_index}
    buyer_list = []
    for b in sorted(buyer_stats.values(), key=lambda x: -x["procedimientos"]):
        buyer_list.append(
            {
                "id": b["id"],
                "nombre": b["nombre"],
                "procedimientos": b["procedimientos"],
                "abiertas": b["abiertas"],
                "adjudicado": round(b["adjudicado"], 2),
                "sector": "energia" if b["energia"] * 2 > b["procedimientos"] else "general",
                "categorias": b["categorias"].most_common(6),
                "proveedores": [
                    (k, company_names.get(k, k), n) for k, n in b["proveedores"].most_common(10)
                ],
                "entidades": b["entidades"].most_common(6),
            }
        )
    write_json(out / "compradores.json", buyer_list)

    # Ganadores recientes.
    recientes = [a for a in awards if a["ganadores"]][:600]
    recientes_energia = [a for a in awards if a["ganadores"] and a["sector"] == "energia"][:300]
    recientes += [a for a in recientes_energia if a not in recientes]
    since_year = (today - timedelta(days=365)).isoformat()
    top_year: Counter[str] = Counter()
    top_year_energy: Counter[str] = Counter()
    for a in awards:
        if (a["fecha"] or "") >= since_year and not a["atipico"]:
            for key in a["empresas"]:
                top_year[key] += a["monto_mxn"] / max(len(a["empresas"]), 1)
                if a["sector"] == "energia":
                    top_year_energy[key] += a["monto_mxn"] / max(len(a["empresas"]), 1)
    write_json(
        out / "ganadores.json",
        {
            "recientes": [
                {
                    k: a[k]
                    for k in (
                        "id",
                        "procedimiento_id",
                        "titulo",
                        "fecha",
                        "monto_mxn",
                        "ganadores",
                        "empresas",
                        "comprador_id",
                        "fuente",
                        "categoria",
                        "entidad",
                        "sector",
                    )
                }
                for a in recientes
            ],
            "top_anual": [
                {"id": k, "nombre": company_names.get(k, k), "monto": round(v, 2)}
                for k, v in top_year.most_common(25)
            ],
            "top_anual_energia": [
                {"id": k, "nombre": company_names.get(k, k), "monto": round(v, 2)}
                for k, v in top_year_energy.most_common(25)
            ],
        },
    )

    # Búsqueda por significado: vectores entrenados con todos los títulos del corpus.
    texts = [
        f"{r.get('titulo') or ''} {r.get('descripcion') or ''}"
        for coll in (procs, contracts)
        for r in coll.values()
    ]
    write_json(out / "semantica.json", semantica.export(texts, open_recs))
    del texts

    # Feeds.
    for rel, xml in feeds.all_feeds(open_recs, names, buyers).items():
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        (out / rel).write_text(xml, encoding="utf-8")

    # Meta.
    counts = Counter(r["fuente"] for r in procs.values())
    open_by_cat = Counter(r["categoria"] for r in open_recs)
    open_counts = Counter(r["fuente"] for r in open_recs)
    # "Nuevas desde ayer" y no "nuevas hoy": la corrida no tiene hora fija (GitHub la retrasa) y la
    # fecha de primera vez es por día, así que un solo día de calendario da cifras engañosas.
    since = (today - timedelta(days=1)).isoformat()
    new_recent = sum(1 for r in open_recs if (r.get("primera_vez") or "") >= since)
    closing = sum(
        1
        for r in open_recs
        if r.get("apertura")
        and today.isoformat() <= r["apertura"][:10] <= (today + timedelta(days=2)).isoformat()
    )
    fix_last = max(data["fix"]) if data["fix"] else None
    meta = {
        "generado": today.isoformat(),
        "totales": {
            "procedimientos": len(procs),
            "contratos": len(contracts),
            "adjudicaciones": len(awards),
            "abiertas": len(open_recs),
            # Abiertas que el mismo comprador ya compró antes (y de cuántas se sabe quién ganó).
            "con_antecedente": sum(1 for r in open_recs if r["id"] in previous),
            "con_ganador_previo": sum(
                1 for r in open_recs if previous.get(r["id"], {}).get("con_ganador")
            ),
            "nuevas_desde_ayer": new_recent,
            "cierran_48h": closing,
            "empresas": len(company_index),
            "compradores": len(buyer_list),
            "monto_adjudicado_12m": round(
                sum(
                    a["monto_mxn"]
                    for a in awards
                    if (a["fecha"] or "") >= since_year and not a["atipico"]
                ),
                2,
            ),
        },
        "fuentes": {
            f: {
                **info,
                "procedimientos": counts.get(f, 0),
                "abiertas": open_counts.get(f, 0),
                "ultima_ok": (estado.get(f) or {}).get("ultima_ok"),
                "falla_desde": (estado.get(f) or {}).get("falla_desde"),
            }
            for f, info in fuentes.para_meta().items()
        },
        "categorias": [
            {
                "codigo": c,
                "nombre": n,
                "grupo": groups.get(c, "general"),
                "abiertas": open_by_cat.get(c, 0),
            }
            for c, n in names.items()
        ],
        "sectores": {
            "energia": {
                "abiertas": sum(1 for r in open_recs if r.get("sector") == "energia"),
                "procedimientos": sum(1 for r in procs.values() if r.get("sector") == "energia"),
            },
            "todos": {"abiertas": len(open_recs), "procedimientos": len(procs)},
        },
        "comprasmx_faltantes": data["comprasmx_faltantes"],
        "duplicados_estatales": data["duplicados_estatales"],
        "compradores": {b["id"]: b["nombre"] for b in buyer_list},
        # Mismas reglas que el build, para clasificar en el navegador lo que alguien busca.
        "giros": [
            {
                "codigo": c.codigo,
                "incluir": c.incluir.pattern,
                "excluir": c.excluir.pattern if c.excluir else None,
            }
            for c in rules.categories()
        ],
        "sinonimos": rules.synonyms(),
        "estatus": STATUS_LABELS,
        "anios": years_index,
        "indice_archivos": sorted(f"{y}-{sec}" for y, sec in by_year),
        "entidades": sorted({r["entidad"] for r in procs.values() if r.get("entidad")}),
        "fix": {"fecha": fix_last, "valor": data["fix"].get(fix_last)} if fix_last else None,
        "pemex_dias_abierta": pemex.OPEN_DAYS,
        "indice_campos": list(INDEX_FIELDS),
        "correcciones_viejas": data["stale_corrections"],
    }
    write_json(out / "meta.json", meta)
    return {
        k: meta["totales"][k] for k in ("procedimientos", "abiertas", "adjudicaciones", "empresas")
    }
