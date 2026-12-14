"""La vez pasada: para cada convocatoria abierta, las compras anteriores del mismo comprador con un
objeto parecido, con quién ganó y por cuánto cuando se sabe.

Muchas compras públicas se repiten cada año (limpieza, vigilancia, combustible, medicamentos). Si el
mismo comprador ya compró algo con casi las mismas palabras, esa es la referencia más útil para
quien va a participar: quién lo ganó, a qué precio y si siempre gana el mismo.

La coincidencia es por comprador y por palabras del objeto (índice de Jaccard sobre palabras de
cuatro letras o más, sin las genéricas ni los números): es una estimación y el sitio lo dice.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import date, timedelta
from typing import Any

from .dates import day_of
from .text import fold

MIN_SIMILITUD = 0.5
MAX_MOSTRADAS = 3
ANIOS = 4
DIAS_ANTES = 20  # una compra anterior se publicó al menos estos días antes
MAX_POSTINGS = 4000  # palabras más comunes que esto en un comprador no sirven para buscar
_WORD = re.compile(r"[a-zñ]{4,}")
_STOP = {
    "para", "servicio", "servicios", "suministro", "adquisicion", "adquisiciones", "contratacion",
    "diversos", "diversas", "ejercicio", "fiscal", "partir", "mediante", "entre", "sobre", "este",
    "esta", "estos", "estas", "otros", "otras", "conforme", "anexo", "tecnico", "partida",
    "partidas", "general", "trabajos", "segun", "durante", "requeridos", "requeridas", "necesarios",
    "dependencias", "diferentes", "varias", "varios", "relativa", "relativo", "integral",
    "materiales", "material", "equipo", "equipos", "bienes", "licitacion", "publica", "nacional",
    "estatal", "electronica", "presencial", "procedimiento", "convocatoria", "gobierno", "estado",
}  # fmt: skip
OPEN = ("abierta", "en_evaluacion")


def tokens(text: str | None) -> frozenset[str]:
    return frozenset(w for w in _WORD.findall(fold(text)) if w not in _STOP)


def _awards_by_procedure(awards: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Ganadores (nombre e id de empresa) y monto total por procedimiento."""
    out: dict[str, dict[str, Any]] = {}
    for a in awards:
        pid = a.get("procedimiento_id")
        if not pid:
            continue
        entry = out.setdefault(pid, {"monto_mxn": 0.0, "ganadores": [], "atipico": False})
        entry["monto_mxn"] += a.get("monto_mxn") or 0
        entry["atipico"] = entry["atipico"] or bool(a.get("atipico"))
        for name, key in zip(a.get("ganadores") or [], a.get("empresas") or [], strict=False):
            if all(g["id"] != key for g in entry["ganadores"]):
                entry["ganadores"].append({"nombre": name, "id": key})
    return out


def find(
    procs: dict[str, dict[str, Any]], awards: list[dict[str, Any]], today: date
) -> dict[str, dict[str, Any]]:
    """{id de convocatoria abierta: {veces, con_ganador, ganador_frecuente, ultimas}}."""
    since = (today - timedelta(days=ANIOS * 365)).isoformat()
    won = _awards_by_procedure(awards)
    # Compras anteriores por comprador, con índice invertido de palabras.
    pool: dict[str, list[tuple[str, frozenset[str], str]]] = defaultdict(list)
    postings: dict[tuple[str, str], list[int]] = defaultdict(list)
    for rec in procs.values():
        day = day_of(rec.get("publicado"))
        buyer = rec.get("comprador_id")
        if not day or not buyer or day < since or rec.get("estatus") == "abierta":
            continue
        words = tokens(rec.get("titulo"))
        if len(words) < 2:
            continue
        i = len(pool[buyer])
        pool[buyer].append((rec["id"], words, day))
        for w in words:
            postings[(buyer, w)].append(i)

    result: dict[str, dict[str, Any]] = {}
    for rec in procs.values():
        if rec.get("estatus") not in OPEN:
            continue
        buyer = rec.get("comprador_id")
        words = tokens(rec.get("titulo"))
        day = day_of(rec.get("publicado")) or today.isoformat()
        if not buyer or len(words) < 2:
            continue
        cutoff = (date.fromisoformat(day) - timedelta(days=DIAS_ANTES)).isoformat()
        shared: Counter[int] = Counter()
        for w in words:
            ids = postings.get((buyer, w), [])
            if len(ids) <= MAX_POSTINGS:
                shared.update(ids)
        matches = []
        for i, common in shared.most_common(300):
            pid, other, other_day = pool[buyer][i]
            if pid == rec["id"] or other_day > cutoff:
                continue
            similarity = len(words & other) / len(words | other)
            if common and similarity >= MIN_SIMILITUD:
                matches.append((other_day, similarity, pid))
        if not matches:
            continue
        matches.sort(reverse=True)  # la más reciente primero
        winners: Counter[str] = Counter()
        names: dict[str, str] = {}
        with_winner = 0
        for _, _, pid in matches:
            entry = won.get(pid)
            if entry and entry["ganadores"]:
                with_winner += 1
                for g in entry["ganadores"]:
                    winners[g["id"]] += 1
                    names.setdefault(g["id"], g["nombre"])
        frequent = None
        if winners:
            key, times = winners.most_common(1)[0]
            if times >= 2:
                frequent = {"id": key, "nombre": names[key], "veces": times, "de": with_winner}
        result[rec["id"]] = {
            "veces": len(matches),
            "desde": min(d for d, _, _ in matches)[:4],
            "con_ganador": with_winner,
            "ganador_frecuente": frequent,
            "ultimas": [
                _entry(procs[pid], won.get(pid), sim) for _, sim, pid in matches[:MAX_MOSTRADAS]
            ],
        }
    return result


def _entry(rec: dict[str, Any], award: dict[str, Any] | None, similarity: float) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": rec["id"],
        "numero": rec.get("numero"),
        "titulo": rec.get("titulo"),
        "fecha": day_of(rec.get("publicado")),
        "estatus": rec.get("estatus"),
        "similitud": round(similarity, 2),
    }
    if award and award["ganadores"]:
        out["ganadores"] = award["ganadores"][:3]
        if award["monto_mxn"] and not award["atipico"]:
            out["monto_mxn"] = round(award["monto_mxn"], 2)
    elif rec.get("ganadores"):
        out["ganadores"] = [{"nombre": g, "id": None} for g in rec["ganadores"][:3]]
    return out
