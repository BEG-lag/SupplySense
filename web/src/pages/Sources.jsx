import { Link } from 'react-router-dom'
import { formatDate, formatNumber } from '../lib/format.js'
import { capabilities } from '../lib/capabilities.js'
import { municipalSources, statesWithPortal, useMeta } from '../lib/meta.jsx'
import { Card, Loading, PageHeader, Section } from '../ui/index.jsx'

const DOT = { si: 'var(--open)', parte: 'var(--warn)', no: 'var(--danger)' }

export default function Sources() {
  const { data: meta } = useMeta()
  if (!meta) return <Loading />
  return (
    <>
      <PageHeader eyebrow="Fuentes y método" title="De dónde sale cada dato">
        SupplySense no inventa ni estima convocatorias: reúne lo que publican ComprasMX, CFE, PEMEX,
        los portales de compras o periódicos oficiales de {statesWithPortal(meta).length} estados ({statesWithPortal(meta).join(', ')}),
        {municipalSources(meta).length > 0 && <> los de {municipalSources(meta).join(' y ')},{' '}</>}
        Banxico, el Poder Judicial, la CNDH, el INE y la sección de concursos del DOF, lo ordena y lo
        cruza. Cada registro liga a su fuente oficial.
      </PageHeader>

      <Section title="Qué puede y qué no puede hacer" className="mt-8">
        <div className="grid items-start gap-4 lg:grid-cols-3">
          {capabilities(meta).map((group) => (
            <Card key={group.key} className="p-5">
              <h3 className="flex items-center gap-2 text-base font-semibold">
                <span aria-hidden className="h-2 w-2 rounded-full" style={{ background: DOT[group.key] }} />
                {group.title}
              </h3>
              <dl className="mt-4 space-y-4">
                {group.items.map(([title, detail]) => (
                  <div key={title}>
                    <dt className="text-sm font-medium">{title}</dt>
                    <dd className="mt-1 text-sm leading-relaxed text-ink-3">{detail}</dd>
                  </div>
                ))}
              </dl>
            </Card>
          ))}
        </div>
      </Section>

      <Section title={`Las ${Object.keys(meta.fuentes).length} fuentes`}>
      <div className="grid gap-4">
        {Object.entries(meta.fuentes).map(([key, f]) => {
          return (
            <Card key={key} className="p-5">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <a href={f.portal} target="_blank" rel="noreferrer" className="text-lg font-semibold hover:text-accent">{f.nombre}</a>
                <span className="text-sm" style={{ color: f.falla_desde ? 'var(--danger)' : 'var(--open)' }}>
                  {f.falla_desde ? `Falla desde ${formatDate(f.falla_desde)}` : `Leída el ${formatDate(f.ultima_ok)}`}
                </span>
              </div>
              <p className="mt-2 text-sm leading-relaxed text-ink-2">{f.que}</p>
              <p className="mt-2 text-sm leading-relaxed text-ink-3">{f.limites}</p>
              <p className="num mt-3 text-[13px] text-ink-2">
                {formatNumber(f.procedimientos)} procedimientos · {formatNumber(f.abiertas)} abiertos hoy
              </p>
            </Card>
          )
        })}
      </div>
      </Section>

      <p className="mt-4 text-sm leading-relaxed text-ink-3">
        El Tribunal Electoral, el Senado y algunos municipios protegen sus sitios con verificación
        anti-robots: no se leen, y lo que publican en el DOF o con dinero federal puede aparecer por esa vía.
      </p>

      <Section title="Cómo se arma">
        <ol className="list-decimal space-y-2 pl-5 text-[15px] leading-relaxed text-ink-2">
          <li>Tres veces al día, un proceso automático (GitHub Actions) lee todas las fuentes. Si una falla, se conserva lo último bueno y aquí mismo se ve desde cuándo.</li>
          <li>Los registros se guardan en archivos de texto versionados: cada cambio de una fuente queda en el historial público del repositorio.</li>
          <li>Las reglas son archivos legibles: compradores del sector, palabras de contexto, categorías y correcciones manuales.</li>
          <li>Cada registro lleva una de {meta.categorias.length} categorías, en tres grupos: energía y O&amp;G, salud y general. La vertical de energía reúne a CFE, PEMEX, las dependencias del sector y lo que menciona gasoductos, hidrocarburos o refinerías.</li>
          <li>La búsqueda por significado usa vectores de palabras entrenados cada día con los títulos de unas 530 mil compras públicas (co-ocurrencias, PPMI y SVD). El modelo pesa alrededor de 1.5 MB, es un archivo del propio sitio y la comparación se hace en tu navegador: no se envía lo que buscas a ningún servicio.</li>
          <li>«La vez pasada» busca, para cada convocatoria abierta, las compras de los últimos cuatro años del mismo comprador con un objeto parecido (al menos la mitad de las palabras en común, sin las genéricas ni los números) y muestra quién ganó y por cuánto cuando la fuente lo publica. Es una coincidencia estimada: conviene revisar que sea la misma compra.</li>
          <li>Los precios son percentiles del monto adjudicado por contrato (ComprasMX) o por procedimiento (CFE), en pesos. Los contratos en dólares se convierten con el tipo de cambio FIX del día de firma. Montos atípicos (arriba del percentil 99 de su categoría o debajo de $10,000) se excluyen.</li>
          <li>Los ganadores son públicos por ley y así se publican. El RFC solo se muestra para personas morales; el de personas físicas contiene su fecha de nacimiento y no se publica. Tampoco se guardan los nombres ni correos de los servidores públicos que operan los anuncios.</li>
        </ol>
      </Section>

      <Section title="Límites">
        <ul className="list-disc space-y-2 pl-5 text-[15px] leading-relaxed text-ink-2">
          <li>La clasificación por categoría es por palabras clave: es buena para orientarse, no infalible. Lo que no encaja queda en “Otros”.</li>
          <li>Un monto adjudicado por procedimiento puede cubrir varias partidas o ganadores; compárese con cuidado.</li>
          <li>Estados y municipios: aparecen sus compras con dinero federal (ComprasMX), sus licitaciones públicas resumidas en el DOF y, en {statesWithPortal(meta).length} estados, las de su portal propio o su periódico oficial. Varias de esas fuentes cubren solo una parte: cada una dice sus límites abajo.</li>
        </ul>
      </Section>

      <Section title="Aviso">
        <Card className="p-5 text-sm leading-relaxed text-ink-2">
          Este sitio no constituye opinión legal ni asesoría fiscal. Antes de participar en un
          procedimiento, valida bases, fechas, requisitos y el estado vigente en la fuente oficial y,
          si hace falta, con la autoridad o un asesor.
        </Card>
      </Section>
      <p className="mt-6 text-sm text-ink-3">Más detalle técnico en el <a className="text-accent hover:underline" href="https://github.com/BEG-lag/SupplySense/blob/main/docs/fuentes.md" target="_blank" rel="noreferrer">documento de fuentes</a>. <Link className="text-accent hover:underline" to="/">Volver al inicio</Link></p>
    </>
  )
}
