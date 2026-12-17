import { describe, expect, it } from 'vitest'
import { capabilities } from '../src/lib/capabilities.js'

const meta = {
  totales: { abiertas: 2192, adjudicaciones: 629446, con_antecedente: 1276, empresas: 90588, compradores: 2833 },
  categorias: [{ codigo: 'a' }, { codigo: 'b' }],
  fuentes: {
    comprasmx: { nombre: 'ComprasMX', ambito: 'federal' },
    hidalgo: { nombre: 'Hidalgo', ambito: 'estatal', entidad: 'Hidalgo' },
    hidalgo_om: { nombre: 'Hidalgo, Oficialía Mayor', ambito: 'estatal', entidad: 'Hidalgo', falla_desde: '2026-12-16' },
    zapopan: { nombre: 'Zapopan', ambito: 'municipal', entidad: 'Jalisco' },
  },
}

describe('qué puede y qué no', () => {
  const groups = capabilities(meta)

  it('trae los tres grupos', () => {
    expect(groups.map((g) => g.key)).toEqual(['si', 'parte', 'no'])
    expect(groups.every((g) => g.items.length > 0)).toBe(true)
  })

  it('toma las cifras de meta.json y cuenta cada estado una vez', () => {
    const [, detail] = groups[0].items[0]
    expect(detail).toContain('2,192 abiertas hoy de 4 fuentes oficiales')
    expect(detail).toContain('federal, 1 entidades, 1 municipios')
    expect(groups[0].items[2][1]).toContain('2 categorías con 629,446 adjudicaciones')
  })

  it('dice qué fuentes no respondieron', () => {
    const portales = groups[1].items.find(([t]) => t.startsWith('Portales'))[1]
    expect(portales).toContain('no respondieron: Hidalgo, Oficialía Mayor.')
  })
})
