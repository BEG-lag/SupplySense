import { gzipSync } from 'node:zlib'
import { describe, expect, it } from 'vitest'
import { gunzipText } from '../src/lib/data.js'

describe('fragmentos .json.gz', () => {
  const json = JSON.stringify({ 'cmx:E-1': { titulo: 'Adquisición de válvulas' } })

  it('descomprime gzip en el navegador', async () => {
    const text = await gunzipText(gzipSync(Buffer.from(json, 'utf8')))
    expect(JSON.parse(text)['cmx:E-1'].titulo).toBe('Adquisición de válvulas')
  })

  it('acepta el texto si el servidor ya lo descomprimió', async () => {
    const text = await gunzipText(new TextEncoder().encode(json).buffer)
    expect(text).toBe(json)
  })
})
