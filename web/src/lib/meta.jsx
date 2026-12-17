import { createContext, useContext } from 'react'
import { useJson } from './data.js'

const MetaContext = createContext(null)

/** meta.json (catálogos, totales, fuentes) se lee una vez y lo comparten todas las páginas. */
export function MetaProvider({ children }) {
  const state = useJson('meta.json')
  return <MetaContext.Provider value={state}>{children}</MetaContext.Provider>
}

export function useMeta() {
  return useContext(MetaContext)
}

export function categoryName(meta, code) {
  return meta?.categorias?.find((c) => c.codigo === code)?.nombre || code
}

export function buyerName(meta, id) {
  return meta?.compradores?.[id] || id
}

// Las fuentes vienen de meta.json (registro único en src/supplysense/fuentes.py).
export function sourceName(meta, key) {
  return meta?.fuentes?.[key]?.nombre || key
}

export function sourceInfo(meta, key) {
  return meta?.fuentes?.[key] || {}
}

/** Estados con su portal de compras integrado (una vez cada uno: Hidalgo y Baja California tienen dos fuentes). */
export function statesWithPortal(meta) {
  const states = Object.values(meta?.fuentes || {}).filter((f) => f.ambito === 'estatal' && f.entidad).map((f) => f.entidad)
  return [...new Set(states)]
}

/** Municipios y organismos municipales con su portal integrado. */
export function municipalSources(meta) {
  return Object.values(meta?.fuentes || {}).filter((f) => f.ambito === 'municipal').map((f) => f.nombre)
}
