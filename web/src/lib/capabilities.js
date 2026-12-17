import { formatNumber } from './format.js'

/**
 * Qué puede y qué no puede hacer SupplySense, en tres grupos. Las cifras salen de meta.json para
 * que el texto no envejezca; lo demás es el mismo contenido de la sección 2 del README.
 */
export function capabilities(meta) {
  const fuentes = Object.values(meta?.fuentes || {})
  const t = meta?.totales || {}
  const estados = new Set(fuentes.filter((f) => f.ambito === 'estatal' && f.entidad).map((f) => f.entidad))
  const municipios = fuentes.filter((f) => f.ambito === 'municipal').map((f) => f.nombre)
  const caidas = fuentes.filter((f) => f.falla_desde).map((f) => f.nombre)
  const n = (v) => formatNumber(v || 0)

  return [
    {
      key: 'si',
      title: 'Sí puede',
      items: [
        [
          'Ver en un solo lugar las convocatorias abiertas del día',
          `${n(t.abiertas)} abiertas hoy de ${fuentes.length} fuentes oficiales: federal, ${estados.size} entidades, ` +
            `${municipios.length} municipios u organismos municipales, organismos autónomos y el DOF. Se actualiza tres veces al día.`,
        ],
        ['Buscar por lo que vendes, no solo por la palabra exacta', 'Por giro y por significado, sin importar acentos. La búsqueda corre en tu navegador.'],
        [
          'Saber cuánto se ha pagado antes por lo mismo',
          `Percentiles de ${(meta?.categorias || []).length} categorías con ${n(t.adjudicaciones)} adjudicaciones con monto, y un comparador para ubicar tu precio.`,
        ],
        [
          'Ver qué compró antes ese comprador y quién ganó',
          `En cada convocatoria abierta con antecedente (hoy ${n(t.con_antecedente)}), con el ganador cuando la fuente lo publica.`,
        ],
        ['Perfiles de empresas y compradores', `${n(t.empresas)} empresas con historial y ${n(t.compradores)} compradores.`],
        ['Seguir búsquedas, empresas, compradores y licitaciones', 'En tu navegador y sin cuenta: filtro de nuevas desde ayer, feeds Atom y calendario .ics.'],
        ['Ir a la fuente oficial', 'Cada registro liga a su fuente, y abajo cada fuente dice qué cubre y qué no.'],
        ['Nota del marco legal y calendario', 'Ley aplicable, tipo de procedimiento y fechas clave. Es informativa, no opinión legal.'],
        ['Usarlo gratis y revisar cómo funciona', 'Sin cuenta ni pago, con el código abierto en GitHub.'],
      ],
    },
    {
      key: 'parte',
      title: 'En parte',
      items: [
        ['Estatus de cada procedimiento', 'Oficial en ComprasMX, CFE y los portales que lo publican; en el resto se estima por fechas y lleva asterisco.'],
        ['Fechas de junta, apertura y fallo', 'Faltan cuando la fuente solo las trae en PDF escaneado (Michoacán, Morelos).'],
        ['Ganador y monto', 'De ComprasMX, CFE, Chihuahua, Tabasco y las subastas de Nuevo León; casi ningún portal estatal o municipal los publica como dato.'],
        [
          'Compras de los estados con recursos propios',
          'Todas las entidades tienen fuente, con huecos: Jalisco sin Guadalajara, Tlaxcala solo Poder Judicial, Quintana Roo hasta 2024, Coahuila y Tamaulipas solo por su Periódico Oficial.',
        ],
        [
          'Municipios',
          `${municipios.length} con portal propio${municipios.length ? ` (${municipios.join(', ')})` : ''}; los demás, solo cuando usan dinero federal o publican en el DOF o en el periódico oficial.`,
        ],
        [
          'Portales que bloquean o no responden',
          'Algunos rechazan o no responden a los servidores de GitHub: se conserva lo último leído y sus abiertas caducan por antigüedad.' +
            (caidas.length ? ` En la última lectura no respondieron: ${caidas.join(', ')}.` : ''),
        ],
        ['Invitaciones y adjudicaciones directas', 'Sí en ComprasMX y en los portales que las publican; muchos estados solo publican licitaciones.'],
        ['Convocatorias del DOF', 'Se leen las de quien no publica en ComprasMX; algunos formatos (Cámara de Diputados, Senado) todavía no se entienden.'],
      ],
    },
    {
      key: 'no',
      title: 'No puede',
      items: [
        ['Avisos por correo, WhatsApp o notificación', 'Por diseño: no hay cuentas ni se guardan datos personales. En su lugar, búsquedas guardadas, feeds y calendario.'],
        ['Monto estimado de una convocatoria abierta', 'Ninguna fuente lo publica antes del fallo.'],
        ['Directorio o contacto de funcionarios', 'Por diseño: no se guardan datos personales de servidores públicos.'],
        ['Presentar propuestas o publicar una licitación', 'Es un buscador: se participa en el portal oficial de cada comprador.'],
        [
          'Leer portales con CAPTCHA, registro obligatorio o bloqueo',
          'Por diseño no se saltan (Tribunal Electoral, Senado, Mérida, entre otros); lo que publiquen en el DOF puede aparecer por esa vía.',
        ],
        ['Calcular la «probabilidad de ganar»', 'No hay datos que la sostengan; se muestran precios y antecedentes.'],
        ['Asesoría legal', 'Las notas legales son informativas; valida con la convocatoria y la autoridad competente.'],
      ],
    },
  ]
}
