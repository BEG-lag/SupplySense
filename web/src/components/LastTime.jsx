// La vez pasada: compras anteriores del mismo comprador con un objeto parecido, con quién ganó y
// por cuánto cuando se sabe. La coincidencia es estimada (comprador y palabras del objeto).
import { Link } from 'react-router-dom'
import { formatDate, formatMXNShort } from '../lib/format.js'
import { displayTitle } from '../lib/text.js'
import { Card, Section } from '../ui/index.jsx'

function Winner({ g }) {
  return g.id
    ? <Link to={`/empresa/${g.id}`} className="font-medium hover:text-accent">{g.nombre}</Link>
    : <span className="font-medium">{g.nombre}</span>
}

function Summary({ data }) {
  const { veces, desde, ganador_frecuente: top, ultimas } = data
  const last = ultimas.find((u) => u.ganadores?.length)
  return (
    <p className="text-[15px] leading-relaxed">
      Este comprador ya hizo{' '}
      <strong>{veces === 1 ? 'una compra parecida' : `${veces} compras parecidas`}</strong> desde {desde}.
      {last && (
        <>
          {' '}La más reciente con ganador ({formatDate(last.fecha)}) la ganó <Winner g={last.ganadores[0]} />
          {last.ganadores.length > 1 ? ` y ${last.ganadores.length - 1} más` : ''}
          {last.monto_mxn ? <> por <span className="num">{formatMXNShort(last.monto_mxn)}</span></> : null}.
        </>
      )}
      {top && last?.ganadores[0]?.id === top.id && (
        <> Esa empresa ganó {top.veces} de las {top.de} con ganador conocido.</>
      )}
      {top && last?.ganadores[0]?.id !== top.id && (
        <>
          {' '}<Winner g={top} /> ganó {top.veces} de las {top.de} con ganador conocido.
        </>
      )}
    </p>
  )
}

export default function LastTime({ data, meta }) {
  if (!data?.ultimas?.length) return null
  return (
    <Section title="La vez pasada" aside={<span className="eyebrow">Mismo comprador · objeto parecido</span>}>
      <Card className="p-5">
        <Summary data={data} />
        <ul className="mt-4 divide-y divide-line border-t border-line">
          {data.ultimas.map((u) => (
            <li key={u.id} className="flex flex-col gap-1 py-3 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
              <div className="min-w-0 [overflow-wrap:anywhere]">
                <Link to={`/licitacion/${encodeURIComponent(u.id)}`} className="text-sm font-medium hover:text-accent">
                  {displayTitle(u.titulo)}
                </Link>
                <div className="mt-0.5 text-xs text-ink-2">
                  {formatDate(u.fecha)} ·{' '}
                  {u.ganadores?.length
                    ? u.ganadores.map((g) => g.nombre).join(', ')
                    : meta?.estatus?.[u.estatus] || 'Sin ganador publicado'}
                </div>
              </div>
              <div className="num shrink-0 text-sm font-medium">{u.monto_mxn ? formatMXNShort(u.monto_mxn) : ''}</div>
            </li>
          ))}
        </ul>
        <p className="mt-3 text-xs leading-relaxed text-ink-3">
          Coincidencia estimada por comprador y palabras del objeto: revisa que se trate de la misma
          compra. Montos en pesos, como los publica cada fuente.
        </p>
      </Card>
    </Section>
  )
}
