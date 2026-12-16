"""Actualización diaria: lee cada fuente, la une con lo guardado y escribe ``data/``.

Cada fuente corre aislada: si falla, se registra en ``data/estado_fuentes.json`` y lo que ya
estaba guardado queda intacto. Un freno evita sustituir datos buenos por una respuesta
recortada: si una fuente trae menos del 70% de los registros que ya teníamos, se rechaza.
"""

from __future__ import annotations

import importlib
import logging
import time
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from . import store
from .dates import day_of, recent_years
from .fuentes import FUENTES
from .http import FetchError, PoliteClient
from .sources import (
    banxico,
    campeche,
    cdmx,
    cfe,
    chihuahua,
    comprasmx,
    dof,
    edomex,
    fix,
    guanajuato,
    jalisco,
    nuevo_leon,
    oaj,
    pemex,
    puebla,
    tabasco,
)

log = logging.getLogger(__name__)

CACHE_DIR = Path(".cache/raw")
# Tope de tiempo por fuente (segundos): un portal lento no consume la corrida de las demás.
SOURCE_BUDGET = 12 * 60
# Fuentes guardadas en data/procedimientos (ComprasMX vive en la caché) y orden de lectura.
# Fuentes guardadas en data/procedimientos (todas menos ComprasMX, que vive en la caché).
PORTAL_SOURCES = tuple(f.clave for f in FUENTES if f.clave != "comprasmx")
SOURCES = ("cfe", "pemex", "comprasmx", *PORTAL_SOURCES[2:], "fix")
# Portales con lector genérico (``fetch_list`` y opcional ``fetch_detail``): ver update_portal.
GENERIC_PORTALS = (
    "oaxaca",
    "durango",
    "zacatecas",
    "colima",
    "bcs",
    "baja_california",
    "yucatan",
    "michoacan",
    "sonora",
    "zapopan",
    "seapal",
    "sinaloa",
    "hidalgo",
    "hidalgo_om",
    "morelos",
    "chiapas",
    "slp",
    "aguascalientes",
    "nayarit",
    "tlaxcala",
    "queretaro",
    "coahuila",
    "tamaulipas",
    "veracruz",
    "guerrero",
    "quintana_roo",
    "san_pedro",
    "tlajomulco",
    "puebla_capital",
    "tijuana",
    "leon",
    "saltillo",
    "cespt",
    "pjcdmx",
    "cndh",
    "ine",
)
MIN_RATIO = 0.7
# Campos que solo trae el detalle de CFE: si la lista no los trae, se conservan.
KEEP_FROM_PREVIOUS = (
    "empresa",
    "unidad",
    "apertura",
    "apertura_economica",
    "fallo",
    "detalle_leido",
)


@dataclass
class Report:
    ok: list[str] = field(default_factory=list)
    failed: dict[str, str] = field(default_factory=dict)
    changed: list[str] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)

    def run(self, name: str, func: Any, *args: Any, **kwargs: Any) -> Any:
        """Corre una fuente aislada: si falla o se pasa de ``SOURCE_BUDGET`` segundos, se anota y
        la corrida sigue con las demás."""
        client = next((a for a in args if isinstance(a, PoliteClient)), None)
        if client is not None:
            client.deadline = time.monotonic() + SOURCE_BUDGET
        try:
            result = func(*args, **kwargs)
        except (FetchError, ValueError, KeyError) as exc:
            log.warning("%s falló: %s", name, exc)
            self.failed[name] = str(exc)[:300]
            return None
        except Exception as exc:  # las pilas de red lanzan muchos tipos; nunca abortar la corrida
            log.warning("%s falló inesperadamente: %r", name, exc)
            self.failed[name] = repr(exc)[:300]
            return None
        finally:
            if client is not None:
                client.deadline = None
        self.ok.append(name)
        return result


def first_seen(prev: dict[str, Any] | None, rec: dict[str, Any], today: date) -> str:
    if prev and prev.get("primera_vez"):
        return prev["primera_vez"]
    published = day_of(rec.get("publicado"))
    return min(published, today.isoformat()) if published else today.isoformat()


def merge(
    stored: dict[str, dict[str, Any]],
    fresh: list[dict[str, Any]],
    *,
    scope: Any,
    today: date,
    keep: tuple[str, ...] = (),
) -> dict[str, dict[str, Any]]:
    """Sustituye los registros guardados que cumplen ``scope`` por ``fresh``, conservando
    ``primera_vez`` y los campos de ``keep`` cuando la versión nueva no los trae."""
    previous = {k: v for k, v in stored.items() if scope(v)}
    old_n, new_n = len(previous), len(fresh)
    if old_n >= 50 and new_n < old_n * MIN_RATIO:
        raise ValueError(f"freno: llegaron {new_n} registros y había {old_n}")
    result = {k: v for k, v in stored.items() if not scope(v)}
    for rec in fresh:
        prev = previous.get(rec["id"])
        if prev:
            for key in keep:
                if rec.get(key) in (None, "") and prev.get(key) not in (None, ""):
                    rec[key] = prev[key]
        rec["primera_vez"] = first_seen(prev, rec, today)
        result[rec["id"]] = rec
    return result


def update_cfe(
    client: PoliteClient, procs: dict[str, dict[str, Any]], today: date, max_details: int
) -> dict[str, dict[str, Any]]:
    session = cfe.Session(client)
    fresh = cfe.parse_list(session.search())
    merged = merge(
        procs, fresh, scope=lambda r: r["fuente"] == "cfe", today=today, keep=KEEP_FROM_PREVIOUS
    )
    pending = [
        r
        for r in merged.values()
        if r["fuente"] == "cfe" and r.get("estatus") == "abierta" and not r.get("detalle_leido")
    ]
    pending.sort(key=lambda r: r.get("publicado") or "", reverse=True)
    for rec in pending[:max_details]:
        try:
            detail = cfe.parse_detail(session.detail(rec["fuente_id"]))
        except FetchError as exc:
            log.warning("CFE detalle %s: %s", rec["numero"], exc)
            continue
        for key, value in detail.items():
            if value:
                rec[key] = value
        rec["detalle_leido"] = today.isoformat()
    return merged


def update_pemex(
    client: PoliteClient, procs: dict[str, dict[str, Any]], today: date
) -> dict[str, dict[str, Any]]:
    return merge(procs, pemex.fetch(client), scope=lambda r: r["fuente"] == "pemex", today=today)


def upsert(
    procs: dict[str, dict[str, Any]],
    fresh: list[dict[str, Any]],
    today: date,
    keep: tuple[str, ...] = (),
) -> None:
    """Agrega o actualiza sin borrar: lo que sale de un listado estatal se conserva con su
    último estado (los portales estatales solo muestran lo vigente)."""
    for rec in fresh:
        prev = procs.get(rec["id"])
        if prev:
            for key in keep:
                if rec.get(key) in (None, "") and prev.get(key) not in (None, ""):
                    rec[key] = prev[key]
        rec["primera_vez"] = first_seen(prev, rec, today)
        procs[rec["id"]] = rec


STATE_KEEP = ("aclaraciones", "apertura", "fallo", "detalle_leido")


def update_jalisco(
    client: PoliteClient, procs: dict[str, dict[str, Any]], today: date, max_details: int = 120
) -> dict[str, dict[str, Any]]:
    fresh = jalisco.fetch_list(client)
    if not fresh:
        raise ValueError("Jalisco: el listado vino vacío")
    upsert(procs, fresh, today, STATE_KEEP)
    stale = (today - timedelta(days=7)).isoformat()
    pending = [
        procs[r["id"]]
        for r in fresh
        if r["estatus"] in ("abierta", "en_evaluacion")
        and (procs[r["id"]].get("detalle_leido") or "") < stale
    ]
    for rec in pending[:max_details]:
        rec.update(
            {k: v for k, v in jalisco.parse_detail(client.get_ok(rec["url"]).text).items() if v}
        )
        rec["detalle_leido"] = today.isoformat()
    return procs


def update_cdmx(
    client: PoliteClient, procs: dict[str, dict[str, Any]], today: date, backfill: int = 0
) -> dict[str, dict[str, Any]]:
    listed = cdmx.list_ids(client.get_ok(cdmx.LIST_URL).text)
    known = {r["fuente_id"] for r in procs.values() if r["fuente"] == "cdmx"}
    top = max([*known, *listed, 0])
    wanted = list(listed)  # las vigentes se releen: sus fechas pueden cambiar
    wanted += [n for n in range(max(1, top - backfill), top) if n not in known]
    misses, n = 0, top + 1
    while misses < 3 and n <= top + 60:  # ids consecutivos: avanzar hasta dejar de encontrar
        page = cdmx.fetch_detail(client, n)
        if page and (rec := cdmx.parse_detail(page, n)):
            upsert(procs, [rec], today, STATE_KEEP)
            misses = 0
        else:
            misses += 1
        n += 1
    for n in sorted(set(wanted)):
        page = cdmx.fetch_detail(client, n)
        if page and (rec := cdmx.parse_detail(page, n)):
            upsert(procs, [rec], today, STATE_KEEP)
    return procs


def update_campeche(
    client: PoliteClient, procs: dict[str, dict[str, Any]], today: date, max_new: int = 100
) -> dict[str, dict[str, Any]]:
    items = campeche.fetch_list(client)
    if not items:
        raise ValueError("Campeche: el listado vino vacío")
    known = {str(r["fuente_id"]) for r in procs.values() if r["fuente"] == "campeche"}
    new = sorted((i for i in items if i["id"] not in known), key=lambda i: -int(i["id"]))
    for item in new[:max_new]:
        text = campeche.pdf_text(campeche.fetch_pdf(client, item))
        rec = campeche.parse_text(text, item["id"], item["titulo"], item["href"])
        if rec:
            upsert(procs, [rec], today)
    return procs


NL_KEEP = (
    *STATE_KEEP,
    "estatus_fuente",
    "ganadores",
    "monto",
    "moneda",
    "precio_base",
    "participantes",
)


def update_nuevo_leon(
    client: PoliteClient, procs: dict[str, dict[str, Any]], today: date, backfill: int = 0
) -> dict[str, dict[str, Any]]:
    """Subastas: la lista completa cada día; el detalle (estatus, ganador, participantes) de las
    recientes que no han terminado, o de todas en la carga inicial."""
    fresh = nuevo_leon.fetch_list(client)
    if not fresh:
        raise ValueError("Nuevo León: el listado de subastas vino vacío")
    upsert(procs, fresh, today, NL_KEEP)
    recent = (today - timedelta(days=45)).isoformat()
    for rec in (procs[r["id"]] for r in fresh):
        done = rec.get("ganadores") or rec.get("estatus_fuente", "").lower().startswith("cerr")
        if (backfill and not rec.get("detalle_leido")) or (
            not done and (rec.get("apertura") or "") >= recent
        ):
            rec.update(nuevo_leon.fetch_detail(client, rec["fuente_id"]))
            rec["detalle_leido"] = today.isoformat()
        rec["estatus"] = nuevo_leon.status(rec)
    return procs


GTO_KEEP = (*STATE_KEEP, "registro", "ley", "recursos")


def update_guanajuato(
    client: PoliteClient,
    procs: dict[str, dict[str, Any]],
    today: date,
    backfill: int = 0,
    max_pdfs: int = 30,
) -> dict[str, dict[str, Any]]:
    """Lista JSON (la página más reciente; todo el histórico en la carga inicial) y fechas de la
    convocatoria de las que siguen sin acta de apertura ni fallo."""
    fresh = guanajuato.fetch_list(client, pages=8 if backfill else 1)
    if not fresh:
        raise ValueError("Guanajuato: el listado vino vacío")
    upsert(procs, fresh, today, GTO_KEEP)
    recent = (today - timedelta(days=45)).isoformat()
    pending = [
        procs[r["id"]]
        for r in fresh
        if r["estatus"] == "abierta"
        and (r.get("publicado") or "") >= recent
        and not procs[r["id"]].get("detalle_leido")
    ]
    for rec in pending[:max_pdfs]:
        rec["detalle_leido"] = today.isoformat()
        try:
            data = guanajuato.fetch_convocatoria(client, rec)
        except FetchError:
            continue
        if data:
            rec.update(guanajuato.parse_text(guanajuato.pdf_text(data)))
    # Con recursos federales el procedimiento también está en ComprasMX.
    for key in [
        k
        for k, r in procs.items()
        if r["fuente"] == "guanajuato" and r.get("recursos") == "Federal"
    ]:
        del procs[key]
    return procs


def update_banxico(
    client: PoliteClient, procs: dict[str, dict[str, Any]], today: date
) -> dict[str, dict[str, Any]]:
    fresh = banxico.fetch_list(client)
    if not fresh:
        raise ValueError("Banxico: el listado vino vacío")
    upsert(procs, fresh, today, STATE_KEEP)
    stale = (today - timedelta(days=3)).isoformat()
    for rec in (procs[r["id"]] for r in fresh if r["estatus"] in ("abierta", "en_evaluacion")):
        if (rec.get("detalle_leido") or "") < stale:
            rec.update(banxico.fetch_stages(client, rec["fuente_id"]))
            rec["detalle_leido"] = today.isoformat()
    return procs


def update_oaj(
    client: PoliteClient, procs: dict[str, dict[str, Any]], today: date, backfill: int = 0
) -> dict[str, dict[str, Any]]:
    first = 2018 if backfill else today.year - 1
    fresh = oaj.fetch_list(client, tuple(range(first, today.year + 2)))
    if not fresh:
        raise ValueError("OAJ: el listado vino vacío")
    upsert(procs, fresh, today, STATE_KEEP)
    return procs


def update_dof(
    client: PoliteClient, procs: dict[str, dict[str, Any]], today: date, backfill: int = 0
) -> dict[str, dict[str, Any]]:
    """Resúmenes de convocatoria de los últimos días (o ``backfill`` días hacia atrás)."""
    known = {r["fuente_id"] for r in procs.values() if r["fuente"] == "dof"}
    for day in dof.days_back(today, max(3, backfill)):
        upsert(procs, dof.fetch_day(client, day, known), today, STATE_KEEP)
    return procs


# Lo que solo sale de la convocatoria en PDF: se conserva entre corridas.
TAB_FROM_PDF = (
    "titulo",
    "ley",
    "caracter",
    "registro",
    "aclaraciones",
    "apertura",
    "apertura_economica",
    "fallo",
    "detalle_leido",
    "publicado",
    "periodico_oficial",
)


def update_tabasco(
    client: PoliteClient,
    procs: dict[str, dict[str, Any]],
    today: date,
    backfill: int = 0,
    max_pdfs: int = 40,
) -> dict[str, dict[str, Any]]:
    """Seguimiento, vigentes y contratos del año (y del anterior en la carga inicial); el objeto
    y las fechas, de la convocatoria de cada procedimiento nuevo."""
    fresh = tabasco.fetch_all(client)
    if backfill or len(recent_years(today)) > 1:
        fresh += tabasco.fetch_all(client, today.year - 1)
    if not fresh:
        raise ValueError("Tabasco: el listado vino vacío")
    for rec in fresh:
        prev = procs.get(rec["id"])
        if prev and prev.get("detalle_leido"):
            rec.update({k: prev[k] for k in TAB_FROM_PDF if prev.get(k)})
    upsert(procs, fresh, today, STATE_KEEP)
    pending = [procs[r["id"]] for r in fresh if not procs[r["id"]].get("detalle_leido")]
    for rec in pending[:max_pdfs]:
        rec["detalle_leido"] = today.isoformat()
        if not rec.get("url"):
            continue
        try:
            text = tabasco.pdf_text(client.get_ok(rec["url"]).content)
        except (FetchError, ValueError):
            continue
        year = int(rec["numero"][-4:]) if rec["numero"][-4:].isdigit() else None
        rec.update(tabasco.parse_text(text, year))
    # Objeto y publicación del Periódico Oficial (la mayoría de las convocatorias son escaneos).
    try:
        poe = tabasco.fetch_poe(client, pages=16 if backfill else 2)
    except FetchError:
        poe = []
    tabasco.enrich([r for r in procs.values() if r["fuente"] == "tabasco"], poe)
    return procs


def update_edomex(
    client: PoliteClient, procs: dict[str, dict[str, Any]], today: date
) -> dict[str, dict[str, Any]]:
    """COMPRAMEX: unas 24 peticiones con pausas (el portal bloquea por volumen)."""
    fresh = [rec for year in recent_years(today) for rec in edomex.fetch_all(client, year)]
    if not fresh:
        raise ValueError("Estado de México: el listado vino vacío")
    upsert(procs, fresh, today, STATE_KEEP)
    return procs


def update_chihuahua(
    client: PoliteClient, procs: dict[str, dict[str, Any]], today: date, backfill: int = 0
) -> dict[str, dict[str, Any]]:
    start, end = chihuahua.window(today, bool(backfill))
    fresh = chihuahua.fetch(client, start, end)
    if not fresh:
        raise ValueError("Chihuahua: la exportación vino vacía")
    upsert(procs, fresh, today, STATE_KEEP)
    return procs


def update_puebla(
    client: PoliteClient,
    procs: dict[str, dict[str, Any]],
    today: date,
    backfill: int = 0,
    max_pdfs: int = 40,
) -> dict[str, dict[str, Any]]:
    """Adquisiciones y obra estatales; el objeto de cada obra, de su convocatoria en PDF, una sola
    vez por procedimiento."""
    fresh = puebla.fetch(client, today, bool(backfill))
    if not fresh:
        raise ValueError("Puebla: el listado vino vacío")
    for rec in fresh:
        prev = procs.get(rec["id"]) or {}
        puebla.with_hours(rec, prev)
        if rec["titulo"].startswith("Obra pública ") and prev.get("titulo"):
            rec["titulo"] = prev["titulo"]
    upsert(procs, fresh, today)
    # Las ligas del portal anterior (antes del rediseño de diciembre de 2026) ya no existen.
    for rec in procs.values():
        if rec["fuente"] == "puebla" and puebla.BASE + "/images/" in rec["url"]:
            obra = rec["tipo_contratacion"] == "Obra pública"
            rec["url"] = puebla.OBRA_URL if obra else puebla.ADQ_URL
    pending = [
        procs[r["id"]]
        for r in fresh
        if r["titulo"].startswith("Obra pública ") and r.get("convocatoria_archivo")
    ]
    for rec in pending[:max_pdfs]:
        try:
            text = puebla.pdf_text(client.get_ok(rec["convocatoria_archivo"]).content)
        except (FetchError, ValueError):
            continue
        detail = puebla.parse_obra_pdf(text, rec["numero"])
        rec["titulo"] = detail.get("titulo") or rec["titulo"]
        puebla.with_hours(rec, detail)
    return procs


def update_portal(
    module: Any,
    client: PoliteClient,
    procs: dict[str, dict[str, Any]],
    today: date,
    backfill: int = 0,
    max_details: int = 40,
) -> dict[str, dict[str, Any]]:
    """Portal genérico: ``module.fetch_list`` y, si existe, ``module.fetch_detail`` una sola vez
    por registro publicado en los últimos ``module.DETAIL_DAYS`` días (todos en la carga
    inicial). Lo que salió del detalle se conserva entre corridas."""
    fresh = module.fetch_list(client, today, bool(backfill))
    if not fresh:
        raise ValueError(f"{module.__name__.rsplit('.', 1)[-1]}: el listado vino vacío")
    for rec in fresh:
        prev = procs.get(rec["id"]) or {}
        for key in prev.get("campos_detalle") or []:
            if prev.get(key) not in (None, ""):
                rec[key] = prev[key]
        for key in ("campos_detalle", "detalle_leido"):
            if prev.get(key):
                rec[key] = prev[key]
    upsert(procs, fresh, today, STATE_KEEP)
    if not hasattr(module, "fetch_detail"):
        return procs
    # En la carga inicial también solo lo reciente (120 días), con tope, para no cargar al portal.
    days = 120 if backfill else getattr(module, "DETAIL_DAYS", 45)
    since = (today - timedelta(days=days)).isoformat()
    # Con DETAIL_UNDATED, lo que la lista no fecha también se lee (una vez): la fecha sale del
    # detalle (Aguascalientes).
    undated = getattr(module, "DETAIL_UNDATED", False)
    pending = [
        procs[r["id"]]
        for r in fresh
        if not procs[r["id"]].get("detalle_leido")
        and (
            (r.get("publicado") or r.get("apertura") or "") >= since
            or (undated and not (r.get("publicado") or r.get("apertura")))
        )
    ]
    for rec in pending[: 150 if backfill else max_details]:
        rec["detalle_leido"] = today.isoformat()
        try:
            detail = {k: v for k, v in module.fetch_detail(client, rec).items() if v}
        except (FetchError, ValueError):
            continue
        rec.update(detail)
        rec["campos_detalle"] = sorted(detail)
    return procs


def raw_path(cache_dir: Path, kind: str, year: int) -> Path:
    return cache_dir / comprasmx.FILES[kind].format(year=year)


def update_comprasmx(
    client: PoliteClient,
    seen: dict[str, str],
    counts: dict[str, int],
    today: date,
    year: int,
    kind: str,
    cache_dir: Path,
) -> int:
    """Baja el archivo del año, lo valida (columnas y volumen) y solo entonces sustituye al
    anterior en la caché. Registra en ``seen`` los ids que no habíamos visto."""
    dest = raw_path(cache_dir, kind, year)
    tmp = dest.with_name(dest.name + ".nuevo")
    try:
        client.download(comprasmx.url(kind, year), tmp)
    except FetchError as exc:
        if new_year_pending(exc, kind, year, today, dest):
            log.info("%s todavía no se publica", dest.name)
            return 0
        raise
    try:
        records = comprasmx.parse_file(tmp, kind)
        previous = counts.get(dest.name, 0)
        if previous >= 1000 and len(records) < previous * MIN_RATIO:
            raise ValueError(f"freno: {dest.name} trae {len(records)} registros y había {previous}")
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    tmp.replace(dest)
    for rec in records:
        if rec["id"] not in seen:
            seen[rec["id"]] = first_seen(None, rec, today)
    counts[dest.name] = len(records)
    return len(records)


def new_year_pending(exc: FetchError, kind: str, year: int, today: date, dest: Path) -> bool:
    """En enero ComprasMX tarda en publicar el archivo del año nuevo: un 404 de ese archivo, si
    nunca lo hemos tenido, no es una falla de la fuente."""
    return (
        exc.status == 404
        and kind != "historico"
        and year == today.year
        and today.month == 1
        and not dest.exists()
    )


def ensure_raw(client: PoliteClient, today: date, cache_dir: Path) -> list[str]:
    """Descarga los archivos de ComprasMX y del histórico de CompraNet que falten en la caché
    (para el build). Los años cerrados se bajan una sola vez y se quedan en la caché."""
    got = []
    for kind, year in comprasmx.raw_files(today.year):
        dest = raw_path(cache_dir, kind, year)
        if not dest.exists():
            try:
                client.download(comprasmx.url(kind, year), dest)
            except FetchError as exc:
                if new_year_pending(exc, kind, year, today, dest):
                    continue
                raise
            got.append(dest.name)
    return got


def update(
    today: date,
    *,
    root: Path = store.DATA_DIR,
    cache_dir: Path = CACHE_DIR,
    client: PoliteClient | None = None,
    sources: tuple[str, ...] = SOURCES,
    years: tuple[int, ...] | None = None,
    max_details: int = 150,
    backfill: int = 0,
) -> Report:
    report = Report()
    own_client = client is None
    client = client or PoliteClient()
    procs = store.load("procedimientos", root)
    contracts = store.load("contratos", root)
    seen = store.load_seen(root)
    # Migración: ComprasMX ya no se guarda completo; se conserva su primera_vez en "vistos".
    for collection in (procs, contracts):
        for key in [k for k, r in collection.items() if r["fuente"] == "comprasmx"]:
            seen.setdefault(key, collection.pop(key).get("primera_vez") or today.isoformat())
    estado_path = root / "estado_fuentes.json"
    estado: dict[str, Any] = store.load_json(estado_path, {})
    estado.pop("_validadores", None)
    cmx_state = estado.setdefault("comprasmx", {})
    counts: dict[str, int] = cmx_state.setdefault("archivos", {})
    if not years:
        # El año anterior casi no cambia: se relee los lunes, si falta en la caché y, a diario,
        # en enero y la primera mitad de febrero (lo publicado en diciembre sigue vivo).
        previous_cached = all(
            raw_path(cache_dir, kind, today.year - 1).exists()
            for kind in ("expedientes", "contratos")
        )
        weekly = today.weekday() == 0 or not previous_cached or len(recent_years(today)) > 1
        years = (today.year - 1, today.year) if weekly else (today.year,)
    try:
        if "cfe" in sources:
            result = report.run("cfe", update_cfe, client, procs, today, max_details)
            if result is not None:
                procs = result
        if "pemex" in sources:
            result = report.run("pemex", update_pemex, client, procs, today)
            if result is not None:
                procs = result
        if "comprasmx" in sources:
            for year in years:
                for kind in ("expedientes", "contratos"):
                    report.run(
                        f"comprasmx:{kind}:{year}",
                        update_comprasmx,
                        client,
                        seen,
                        counts,
                        today,
                        year,
                        kind,
                        cache_dir,
                    )
        for name, func, extra in (
            ("jalisco", update_jalisco, {}),
            ("cdmx", update_cdmx, {"backfill": backfill}),
            ("campeche", update_campeche, {"max_new": max(100, backfill)}),
            ("guanajuato", update_guanajuato, {"backfill": backfill}),
            ("nuevo_leon", update_nuevo_leon, {"backfill": backfill}),
            ("banxico", update_banxico, {}),
            ("oaj", update_oaj, {"backfill": backfill}),
            ("dof", update_dof, {"backfill": backfill}),
            ("tabasco", update_tabasco, {"backfill": backfill}),
            ("edomex", update_edomex, {}),
            ("chihuahua", update_chihuahua, {"backfill": backfill}),
            ("puebla", update_puebla, {"backfill": backfill}),
        ):
            if name in sources:
                result = report.run(name, func, client, procs, today, **extra)
                if result is not None:
                    procs = result
        for name in GENERIC_PORTALS:
            if name in sources:
                module = importlib.import_module(f".sources.{name}", __package__)
                result = report.run(
                    name, update_portal, module, client, procs, today, backfill=backfill
                )
                if result is not None:
                    procs = result
        if "fix" in sources:
            series = report.run("fix", fix.fetch, client)
            if series and store.save_json(root / "externos" / "fix.json", series):
                report.changed.append("externos/fix.json")
    finally:
        if own_client:
            client.close()

    report.changed += store.save("procedimientos", procs, root)
    report.changed += store.save("contratos", contracts, root)
    report.changed += store.save_seen(seen, root)

    for name in {n.split(":")[0] for n in (*report.ok, *report.failed)}:
        entry = estado.setdefault(name, {})
        errors = {k: v for k, v in report.failed.items() if k.split(":")[0] == name}
        if errors:
            entry.setdefault("falla_desde", today.isoformat())
            entry["error"] = "; ".join(f"{k}: {v}" for k, v in errors.items())[:500]
        else:
            entry.pop("falla_desde", None)
            entry.pop("error", None)
            entry["ultima_ok"] = today.isoformat()
    for fuente in PORTAL_SOURCES:
        report.counts[fuente] = sum(1 for r in procs.values() if r["fuente"] == fuente)
        estado.setdefault(fuente, {})["registros"] = report.counts[fuente]
    report.counts["comprasmx"] = sum(counts.values())
    cmx_state.pop("registros", None)
    cmx_state.pop("contratos", None)
    if store.save_json(estado_path, estado):
        report.changed.append("estado_fuentes.json")
    return report


def stale_sources(root: Path, today: date, days: int = 3) -> list[str]:
    """Fuentes que llevan ``days`` días o más fallando (para que el workflow avise)."""
    estado = store.load_json(root / "estado_fuentes.json", {})
    out = []
    for name, entry in estado.items():
        since = entry.get("falla_desde") if isinstance(entry, dict) else None
        if since and (today - date.fromisoformat(since)).days >= days:
            out.append(name)
    return out
