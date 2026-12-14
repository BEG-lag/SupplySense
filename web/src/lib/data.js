import { useEffect, useState } from 'react'

const BASE = `${import.meta.env.BASE_URL}data/`
const cache = new Map()

/** Texto de un ``.json.gz``: se descomprime aquí salvo que el servidor ya lo haya hecho (se
 *  revisan los dos primeros bytes de gzip, 1f 8b). */
export async function gunzipText(buffer) {
  const bytes = new Uint8Array(buffer)
  if (bytes[0] !== 0x1f || bytes[1] !== 0x8b) return new TextDecoder().decode(bytes)
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))
  return new Response(stream).text()
}

/** Lee un JSON del sitio una sola vez por sesión. Los fragmentos grandes vienen en gzip. */
export function loadJson(path) {
  if (!cache.has(path)) {
    const promise = fetch(BASE + path).then(async (res) => {
      if (!res.ok) throw new Error(`No se pudo leer ${path} (HTTP ${res.status})`)
      if (!path.endsWith('.gz')) return res.json()
      return JSON.parse(await gunzipText(await res.arrayBuffer()))
    })
    promise.catch(() => cache.delete(path))
    cache.set(path, promise)
  }
  return cache.get(path)
}

/** Hook: { data, error, loading } para uno o varios JSON. */
export function useJson(path) {
  const key = Array.isArray(path) ? path.join('|') : path
  const [state, setState] = useState({ data: null, error: null, loading: Boolean(path) })
  useEffect(() => {
    if (!path) return undefined
    let alive = true
    setState((s) => ({ ...s, loading: true, error: null }))
    const req = Array.isArray(path) ? Promise.all(path.map(loadJson)) : loadJson(path)
    req.then(
      (data) => alive && setState({ data, error: null, loading: false }),
      (error) => alive && setState({ data: null, error, loading: false }),
    )
    return () => { alive = false }
  }, [key]) // eslint-disable-line react-hooks/exhaustive-deps
  return state
}

export const feedUrl = (rel = 'feed.xml') => BASE + rel

/** Fragmento (2 caracteres hex del SHA-1) en el que vive un id, igual que en el build. */
export async function shardOf(id) {
  const bytes = new TextEncoder().encode(id)
  const digest = await crypto.subtle.digest('SHA-1', bytes)
  return [...new Uint8Array(digest).slice(0, 1)].map((b) => b.toString(16).padStart(2, '0')).join('')
}

export async function loadDetail(id) {
  const shard = await shardOf(id)
  const items = await loadJson(`detalle/${shard}.json.gz`)
  return items[id] || null
}

export async function loadCompany(id) {
  const shard = await shardOf(id)
  const items = await loadJson(`empresas/${shard}.json.gz`)
  return items[id] || null
}

/** Filas compactas del índice → objetos con nombre de campo (orden de meta.indice_campos). */
export function toRecords(rows, fields) {
  return rows.map((row) => {
    const rec = {}
    fields.forEach((f, i) => { rec[f] = row[i] })
    rec.estatus_estimado = Boolean(rec.estatus_estimado)
    return rec
  })
}
