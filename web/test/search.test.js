import { describe, expect, it } from 'vitest'
import { shiftDays } from '../src/lib/dates.js'
import { applyFilters, describeFilters } from '../src/lib/search.js'

describe('shiftDays', () => {
  it('cruza meses y años', () => {
    expect(shiftDays('2027-01-01', -1)).toBe('2026-12-31')
    expect(shiftDays('2026-03-01', -1)).toBe('2026-02-28')
    expect(shiftDays('2026-12-16', 2)).toBe('2026-12-18')
  })
})

describe('filtro de nuevas', () => {
  const records = [
    { id: 'a', primera_vez: '2026-12-16' },
    { id: 'b', primera_vez: '2026-12-15' },
    { id: 'c', primera_vez: '2026-12-14' },
    { id: 'd' },
  ]

  it('deja solo las vistas ayer u hoy', () => {
    const got = applyFilters(records, { nuevas: '1' }, { today: '2026-12-16' })
    expect(got.map((r) => r.id)).toEqual(['a', 'b'])
  })

  it('sin el filtro no quita nada', () => {
    expect(applyFilters(records, {}, { today: '2026-12-16' })).toHaveLength(4)
  })

  it('se describe en el título de la búsqueda', () => {
    expect(describeFilters({ estatus: 'abierta', nuevas: '1' }, { estatus: { abierta: 'Abierta' } })).toBe('Abierta · Nuevas desde ayer')
  })
})
