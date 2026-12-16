# Fuentes de SupplySense

Cada registro del sitio liga a su fuente oficial. Este documento dice de dónde sale cada dato, cómo se lee y qué limitaciones tiene. Prueba inicial: 25 de noviembre de 2026.

| Fuente | Semáforo | Qué aporta | Volumen al 25-11-2026 |
|---|---|---|---|
| CFE, Micrositio de Concursos | VERDE | Convocatorias vigentes, ganadores y montos desde 2015 | 114,970 procedimientos; 608 vigentes en la fuente (406 con apertura aún por venir); 88,153 adjudicados con monto |
| PEMEX, concursos abiertos | VERDE | Avisos de concursos de PEMEX por segmento | 11,926 avisos desde 2015; sin fecha límite, montos ni ganadores |
| ComprasMX, datos abiertos | VERDE | Todos los procedimientos y contratos federales (y estatales con dinero federal) | Desde 2025: 183 mil expedientes y 222 mil contratos; unos 1,080 abiertos. Histórico CompraNet 2023 y 2024: 312 mil contratos de unos 200 mil procedimientos (`cnetassets/datos_abiertos_contratos_expedientes/Contratos_CompraNet{año}.csv` en comprasmx.buengobierno.gob.mx; los expedientes de esos años ya no se publican) |
| Jalisco | VERDE | Compras estatales con recursos propios | Unas 50 en las listas de vigentes; historial desde 2022 en el portal. Algunos calendarios traen de relleno la hora de captura en junta, límite y apertura: la apertura es la más tardía de esos actos y del registro para presentar propuestas |
| CDMX | VERDE | Concurso Digital: convocatorias de dependencias locales | Unas 1,500 al año [ESTIMADO]; pocas abiertas a la vez |
| Campeche | AMARILLO | Licitaciones estatales de SAFIN, desde los PDF | 336 convocatorias de 2022 a 2026 |
| Guanajuato | VERDE | Licitaciones, invitaciones y adjudicaciones del gobierno estatal (portal de transparencia) | 2,623 registros desde 2021; unos 365 al año |
| Nuevo León, subastas | VERDE | Subastas electrónicas inversas con precio base, ganador, mejor oferta y participantes | 521 subastas desde 2016; unas 30 al año |
| Banxico | VERDE | Licitaciones e invitaciones con calendario de etapas | 923 procedimientos desde 2021 |
| Poder Judicial (OAJ) | VERDE | Convocatorias de Recursos Materiales e Inmuebles; compra también para SCJN y TEPJF | Unas 90 al año |
| DOF, sección de concursos | AMARILLO | Resúmenes de licitaciones públicas de quien no publica en ComprasMX (universidades, INE, Diputados, estados, municipios) | 60 a 140 notas por edición, la mayoría ya en ComprasMX |
| Tabasco | AMARILLO | Compranet 3.0 estatal: estatus oficial, convocatoria y contratos con proveedor e importe | Unas 85 licitaciones al año; objeto y fechas del PDF con OCR. Compranet casi no recibe convocatorias nuevas (ninguna en diciembre de 2026) y aún no tiene ejercicio 2027; las nuevas salen en el Periódico Oficial (`tabasco.gob.mx/PeriodicoOficial/resultado/LICITACI/0`), que responde desde México pero no desde GitHub (se agota el tiempo en cada corrida). [BRECHA DE DATO] mientras no se lea desde México |
| Estado de México | AMARILLO | COMPRAMEX: sector central completo; organismos y municipios solo con objeto | 220 del sector central en 2026; unas 150 de organismos y municipios con objeto |
| Chihuahua | VERDE | Contrataciones Abiertas: 215 entes estatales y municipales, con contratos, proveedor y monto | Unas 1,400 licitaciones al año |
| Puebla | VERDE | Adquisiciones (página de datos abiertos, con calendario completo) y obra pública estatal (fichas; objeto del PDF) | Unas 350 de adquisiciones y 150 a 340 de obra al año |
| Oaxaca | VERDE | Secretaría de Administración (todas las dependencias) y SINFRA (obra) | Unas 320 y 130 al año |
| Durango | VERDE | CompraNet Estatal: dependencias, organismos y municipios desde 2017 | Unas 1,000 al año |
| Zacatecas | VERDE | Función Pública: Administración, Obras, Salud, DIF y otros | Unas 300 al año |
| Colima | VERDE | SECOP: estatus oficial y fechas de bases, junta, propuestas y fallo | Unas 130 al año |
| Baja California Sur | VERDE | Secretaría de Finanzas y Administración; fechas del PDF | Desde octubre de 2026; 250 a 300 al año [ESTIMADO] |
| Baja California | VERDE | Plataforma Integral de Adquisiciones de la Oficialía Mayor | Unas 280 al año |
| Yucatán | VERDE | Plataforma de Adquisiciones: en proceso con fechas y el año completo | Unas 125 al año |
| Michoacán | AMARILLO | CompraMich: lista con dependencia y objeto; sin fechas (PDF escaneados) | Unas 200 al año |
| Sinaloa | AMARILLO | CompraNet Sinaloa: una página por dependencia con JSON incrustado (licitaciones y archivos por apartado: convocatoria, junta, apertura, fallo, contrato). Fechas reales solo en documentos: la etapa sale de las actas y `createdAt` se toma como publicación. Diario 16 dependencias; los lunes, las 78 | 13,179 desde 2012; unas 80 abiertas [ESTIMADO] |
| Hidalgo, obra pública | VERDE | SIPDUS: los datos van dentro de `static/js/main.<hash>.js` (número, vigencia de venta de bases, objeto, bases y actas); las ligas se arman con variables del JavaScript | 2,227 desde 2018 |
| Hidalgo, Oficialía Mayor | VERDE | SIOM: `siom.hidalgo.gob.mx/LICITACIONES/VISTAS/WebFrmLC004.aspx` (ASP.NET, unos 4.5 MB) trae el árbol del ejercicio por mes: licitación con fecha de publicación y actas de junta, apertura y fallo con su fecha. La convocatoria en PDF (con texto) está en `Recursos/Temporal/<convocatoria>_<licitación>_0.pdf`, con los ids del árbol: objeto, área que pide la compra, junta y apertura | 1,070 en 2026; el ejercicio anterior se pide con el selector de la página (solo en enero y febrero) |
| Morelos | AMARILLO | compras.morelos.gob.mx `procedimientos?tipo=LPN|ITP|ADB|ADS&year=AAAA&per_page=100`: número, objeto, dependencia, emisión (invitaciones) y documentos; PDF escaneados. ADB y ADS son adjudicaciones directas (bienes y servicios): entran como adjudicadas, no como abiertas | Unas 230 en 2026; lo anterior en h-compras.morelos.gob.mx, no se lee |
| Chiapas | AMARILLO | Oficialía Mayor: `oficialiamayor.chiapas.gob.mx/Home/VistaConvocatorias?TipoConvocatoria=1` (vigentes) y `=2&Anios=AAAA` (seguimiento, desde 2021), con número, inicio, vencimiento y partida. SEINFRA: POST `js_php_licitacion_busqueda.php` (números del año) y `js_php_licitacion.php` (detalle: objeto, junta, apertura, plazo, documentos); el índice del sitio responde 403 pero los POST no | 668; las invitaciones de obra no se leen |
| San Luis Potosí | AMARILLO | API del Periódico Oficial: `periodicooficial.slp.gob.mx/api/publicacion/busqueda/filtro/gt` (tipo disposiciones, palabra Licitación en el título) y `/descargar/guest/{id}/documento` (PDF). Objeto con dos patrones ("se convoca … para …, de conformidad" y "Descripción de la Licitación"); escaneos sin texto | 736 desde 2024; objeto en un tercio de los recientes |
| Aguascalientes | AMARILLO | Dirección General de Adquisiciones: `eservicios2.aguascalientes.gob.mx/sae/ConvocatoriasAnexos/Default.aspx` (licitaciones; `GridView1` convocatorias, `GridView3` actas) y `/solicitudes_cotizacion/` (invitaciones, un PDF por etapa: -C, -AJ, -AP, -F). Solo año en curso; calendario del PDF de lo abierto | 122 en 2026. Obra (SOP) no se lee: su robots.txt da error 500 |
| Sonora | VERDE | CompraNet Sonora v2: API pública con estatus oficial; fechas del detalle de lo vigente. El host lleva guion bajo: se verifica la cadena como siempre y el nombre con una regla propia (aprobado por BEG el 14-12-2026) | 8,575 desde abril de 2024 (6,300 adjudicaciones directas sin fecha); unas 30 vigentes |
| Zapopan | VERDE | Portal de Proveedores: `pagos.zapopan.gob.mx/PortalProveedores/Inicio/listLicitaciones` (activas) y `listFallos?fecha_inicio&fecha_fin` (histórico), JSON sin token | 8,044 desde 2017; sin ganador ni monto; descripción = partida del gasto |
| SEAPAL Vallarta | VERDE | `www.seapal.gob.mx/concursos-y-licitaciones`: tablas de activas y vencidas en HTML, con fecha de finalización y documentos | 432 desde 2020 |
| San Pedro Garza García | VERDE | `licitaciones.sanpedro.gob.mx/Default.aspx?Year=AAAA&T=1` (ASP.NET, unos 550 KB): acordeón por licitación con área solicitante, etapas fechadas y estatus del portal; de lo abierto, las bases en PDF (con texto) dan junta y apertura | Unas 70 al año |
| Tlajomulco de Zúñiga | AMARILLO | Transparencia, artículo 8 "Convocatorias y resoluciones" (HTML de 2 MB): número, objeto, convocatoria, junta, apertura (sin comité) y sentido del fallo; convocatorias escaneadas | Unas 330 en 2026, con las de sin concurrencia del comité |
| Puebla, municipio | AMARILLO | `pueblacapital.gob.mx/convocatorias/adjudicaciones` (tarjetas HTML, 9 por página) cruzado con su RSS (`?format=feed&type=rss`), que da la fecha; PDF escaneados | Unas 70 al año |
| Tijuana | VERDE | Oficialía Mayor `dependencias/OM/index.aspx`: tabla con estatus del portal, objeto, apertura y convocatoria; antes de bajar unas bases se pide su tamaño (los escaneos pesan unos 20 MB y no se bajan) | Unas 22 al año |
| León | AMARILLO | `convocatorias-licitaciones.php`: la página pide por POST `modulos/licitaciones/ajax_licitaciones_teso-v2.php` (5 por página); id por documento porque el número se repite entre convocatorias; las subastas de venta no se leen | Unas 45 al año |
| Saltillo | AMARILLO | `saltillo.gob.mx/licitaciones/` (WordPress; años anteriores en `/licitaciones-AAAA/`): número, objeto y publicación; la convocatoria en PDF da junta, apertura y fallo | Unas 43 en 2026 |
| CESPT Tijuana | AMARILLO | `transparenciacespt/Licitaciones.aspx?anio&tipo=1&stipo=1|2` (licitaciones e invitaciones de adquisiciones) y `obrapublica.aspx?anio&tipo=0&stipo=0` (obra); las adjudicaciones directas no se leen y las OM-CESPT vienen en Baja California | Unas 90 en 2026 |
| Poder Judicial de la CDMX | AMARILLO | `poderjudicialcdmx.gob.mx/licitaciones/`: solo la ronda vigente, con número, objeto, fecha y convocatoria escaneada | 18 en la ronda de noviembre de 2026 |
| CNDH | AMARILLO | `appweb.cndh.org.mx/contrataciones/act_adqLicitacion.asp` y `act_adqInvitacion.asp` (ASP, 25 por página): año, número, descripción y documentos; de lo vigente, la convocatoria (con texto) da junta, apertura y fallo. Números con año de dos dígitos | Unas 35 al año |
| INE | AMARILLO | `ine.mx/compras-ine/licitaciones-contrataciones-presenciales/` (WordPress): Oficinas Centrales y juntas locales y distritales, con actas fechadas; convocatorias en Word o PDF. CompraINE no está en uso | Unas 80 en 2026 |
| Guadalajara | ROJO | `contratacionesabiertas.guadalajara.gob.mx:4000` tiene el certificado vencido. Compras Integra (`compras-integra.guadalajara.gob.mx`, Odoo) rechaza la consulta de datos directa (UnauthorizedEndpointError) y no se insiste. La página de transparencia (`transparenciagdl.guadalajara.gob.mx/.../Concursos_licitaciones_obra.html`) lista las convocatorias con PDF escaneado, sin fechas, y va atrasada respecto a Compras Integra | [BRECHA DE DATO]: no hay forma de saber cuáles están vigentes |
| Tamaulipas | VERDE | Periódico Oficial (po.tamaulipas.gob.mx): `/archivo/?mes=M&año=AAAA` liga los ejemplares; sumario leído con acomodo (convocante en mayúsculas, entradas que terminan en puntos y página). Administración: número armado `57062002-NNN-AAAA` y fechas del cuerpo. El portal de compras (CAPTCHA) y el de Obras (Radware) no se tocan | 95 en seis meses; unas 80 estatales al año |
| Querétaro | AMARILLO | El portal de compras prohíbe la lectura en su robots.txt (se respeta) y La Sombra de Arteaga no publica convocatorias. Comisión Estatal de Infraestructura (`ceiqro.queretaro.gob.mx`, robots sin restricciones): POST `resultadoslicitaciones-controller.php` (obra, PDF con texto) y `licitaciones-controller.php` (adquisiciones), `opcion=5&ejercicio=AAAA`. Solo ligas `.pdf`: en 2025 la lista ligó un `shell.php` | 149 desde 2025 |
| Coahuila | AMARILLO | Finanzas con verificación anti-robots (no se salta). Índice mensual del Periódico Oficial `ConsultaIndices.asp?Ano&Mes`: número, convocante y fecha; los PDF son escaneos | 62 desde 2025; cubre una parte |
| Quintana Roo | ROJO / AMARILLO | El sistema central de licitaciones y el Periódico Oficial no responden. SEFIPLAN (`/site/Licitacionesfp`): tabla con número, objeto y límite de registro, de 2019 a marzo de 2024 | 28; se revisa a diario |
| Nuevo León, licitaciones | ROJO | nl.gob.mx rechaza a lectores automáticos (HTTP 403) | No se lee: se respeta el bloqueo |
| Veracruz | VERDE | El portal de compras tiene CAPTCHA (no se toca). Gaceta Oficial: POST `consulta_publica/funciones_consulta.php` con `data[action]=gacetasExtraordinarias` y rango de fechas (JSON); PDF `sigav2/front/views/cargar_pdf.php?id=` con texto | 98 desde diciembre de 2025 |
| Nayarit | AMARILLO | `nayarit.gob.mx` responde 403 (se respeta). Periódico Oficial: POST `controllers/PublicacionesController.php` (`tipo=palabra-fecha`, JSON); PDF con texto (se corta desde `%PDF`) | 733 desde 2025; sin invitaciones |
| Tlaxcala | AMARILLO | El Ejecutivo no publica sus licitaciones con recursos propios [BRECHA DE DATO]. Periódico Oficial: `indices/nuevo/listado.php?anio=AAAA&embed=1`; hoy solo trae al Poder Judicial | 21 desde 2024 |
| Guerrero | AMARILLO | CompraNet-Guerrero (GeneXus): postbacks con `GXState`, `EENTER.` para el estatus y `EGRIDPAGING.` para paginar (10 filas); datos en `GridContainerDataV` | 557; sin fechas de junta ni apertura |
| TEPJF | ROJO | Verificación anti-robots (CAPTCHA) | Lo que publica en el DOF sí aparece |
| Tipo de cambio FIX | VERDE | Conversión de contratos en dólares | Serie diaria desde 1991, del repo indicadores-mx |

## CFE: Micrositio de Concursos (msc.cfe.mx)

- **Listado**: `POST https://msc.cfe.mx/Aplicaciones/NCFE/Concursos/Procedure/getProcBusqueda` con el token antifalsificación que trae la página `GET /Aplicaciones/NCFE/Concursos/` (misma sesión). Con los filtros en su valor por omisión (`IdEntidadFederativa=0`, `EstadoProcedimientoContratacionClave=0`, `TestigoSocial=2`, `idCaracterProcedimiento=0`, `Modalidad=0`, el resto vacío) devuelve **todo el histórico** en un solo JSON (unos 25 s).
- **Campos**: `Id`, `Numero`, `Descripcion`, `EstadoProcedimiento` (Vigente, Adjudicado, Desierto, Cancelado, Suspendido, Concluido, Contrato Sin Formalizar), `EntidadFederativa`, `TipoProcedimientoClave`, `TipoContratacionClave`, `FechaPublicacion` (formato `/Date(ms)/`), `NombProveedorAdjudicado` (varios separados por coma), `MONTO` (pesos), `FechaLimiteOfertas` y `FechaFallo` (vacíos en el listado).
- **Detalle**: `POST Procedure/Details` con `id` y el token. Trae la empresa de CFE (por ejemplo "0100 - CFE Distribución"), anexos y las fechas de apertura técnica, apertura económica y fallo. No tiene URL pública directa: el sitio liga al buscador de CFE y muestra el número para copiarlo. Las fechas se leen solo de los vigentes nuevos o modificados.
- **Montos**: el 100% de los adjudicados de octubre de 2026 traen monto.

## PEMEX: concursos abiertos (SharePoint)

- `GET https://www.pemex.com/procura/procedimientos-de-contratacion/concursosabiertos/_api/web/lists/getbytitle('<lista>')/items` con `Accept: application/json;odata=verbose`, sin login. Paginación con `d.__next`.
- **Listas** (registros totales): Concursos-Abiertos-PTI (8,488), -PEP (2,099), Concursos-e-invitaciones (611), -PL (492), -PE (181), -PF (48), -PPS (17), -PCS (1).
- **Campos**: `Id`, `Title` (número del procedimiento), `descripcion`, `inicio`, `vencimiento`, `tipoevento`, `tiposuministro`, `areacontratante`, `Created`, `Modified`.
- **Límites**: no publica montos ni ganadores; PEMEX no aparece en ComprasMX.
- **`vencimiento` no es la fecha límite**: es el retiro del aviso, casi siempre un año después de publicado (1,959 de 2,099 avisos de PEP). Por eso el sitio trata un aviso de PEMEX como abierto durante 30 días desde su publicación [SUPUESTO] y lo marca como estimado; la fecha real está en la convocatoria o en SISCeP (`ID_SISCEP`).
- No se guarda el campo `contacto` (correo de un servidor público).

## ComprasMX: datos abiertos

- **Archivos**: `GET https://upcp-cnetservicios.buengobierno.gob.mx/norah/documentos/recursos/lck/expedientes/obtener/{Expedientes|Contratos}_ComprasMX_{AAAA}.csv`. Responde a GET sin navegador; a HEAD responde 403. Tamaños: expedientes 2026, 98 MB; contratos 2026, 111 MB; contratos 2025, 158 MB.
- **Codificación**: mayormente latin-1 con secuencias UTF-8 sueltas y algunas palabras corruptas desde el origen ("MONSEÃOR"). Se decodifica en modo mixto y se repara con una tabla.
- **Expedientes** (38 columnas): estatus (ADJUDICADO, VIGENTE, EN APERTURA, EN ACLARACIONES, PENDIENTE DE APERTURA, DESIERTO, CANCELADO…), fechas de publicación, junta de aclaraciones, apertura y fallo, y `Dirección del anuncio` con la liga al detalle.
- **Contratos** (73 columnas): proveedor, RFC, montos sin impuestos mínimo y máximo, moneda (MXN, USD, EUR), fechas de firma, inicio y fin.
- **Un renglón por elemento**: `Tipo elemento` distingue el proyecto de convocatoria (`PC-AAAA-…`, para comentarios) del procedimiento (`LA-…`), y un expediente puede traer los dos o varios procedimientos (segunda convocatoria tras una desierta). Se conserva un registro por expediente: el procedimiento más reciente; el proyecto, solo si no hay procedimiento, y entonces se muestra como aviso porque todavía no se reciben propuestas. Hasta el 16-12-2026 el renglón del proyecto, ya finalizado, tapaba la licitación vigente en unos 3,000 expedientes de 2026 (más de 200 abiertas).
- **Límites**: CFE y PEMEX no publican aquí. La vertical de energía (IMP, CENACE, CENAGAS, SENER, INEEL, ASEA, CNE, CONUEE y palabras de contexto) es de unos 1,100 procedimientos y 1,000 contratos al año.
- **Almacenamiento**: los archivos son fotos completas de cada año, así que no se guardan en git. Se bajan cada día (el año anterior, los lunes), se validan columnas y volumen antes de sustituir los de la caché de Actions, y en `data/vistos/` solo se registra cuándo se vio cada registro por primera vez.

## Portales estatales (compras con recursos propios)

Los portales estatales solo muestran lo vigente: lo que sale del listado se conserva con su último estado y el estatus se estima por fechas (pasada la apertura, "en evaluación"; pasado el fallo, "concluida"). Lo que trae número federal ya viene de ComprasMX y se descarta para no duplicar. No se guardan nombres de servidores públicos ni datos bancarios.

### Jalisco

- **Listado**: `GET https://compras.jalisco.gob.mx/requisition/tree?tender_stage=<etapa>&step=500`, con etapas `posted`, `in_clarification_meeting`, `in_evaluation` y `cancelled`. Tabla HTML con celdas identificadas (`stage-cell`, `code-cell`, `responsible-unit-cell`, `description-cell`, `character-cell`, `published-cell`).
- **Detalle**: `/requisition/view/{id}`, con "Calendario de Actividades" (junta aclaratoria, presentación y apertura de propuestas, fallo). Se lee para las abiertas, a lo más una vez por semana.

### Ciudad de México

- **Listado**: `GET https://concursodigital.finanzas.cdmx.gob.mx/convocatorias_publicas` (el host `panel.concursodigital.cdmx.gob.mx` tiene un certificado que no cubre su nombre).
- **Detalle**: `/proveedores/detalle_convocatoria/{base64(id)}`, con ids consecutivos: cada día se avanza desde el último conocido hasta dejar de encontrar. Trae unidad convocante, método, tipo, carácter, número y fechas de junta, apertura y fallo.

### Campeche

- **Listado**: `GET https://safin.campeche.gob.mx/convocatorias/estatales?limit=0` (descargas de Joomla). Las de `/convocatorias/nacionales` ya están en ComprasMX.
- **PDF**: texto digital; se extraen número, objeto, dependencia que solicita, ley estatal aplicable, fecha límite de registro y venta de bases, junta de aclaraciones y apertura.
- Lo que pasa por ComprasMX y CFE en Campeche se ve con el filtro de entidad; PEMEX no da entidad (su lista PEP concentra lo de la Sonda de Campeche).

### Guanajuato

- **Listado**: `GET https://transparencia.guanajuato.gob.mx/transparencia/data/licitacion.php?limit=500&offset=N` (con `palabraclave`, `dependencia`, `materia`, `tipolicitacion` y `anio` vacíos). JSON `{total, rows}`, lo más nuevo primero; **sin** `sort` (con él se invierte). Cada fila trae número, objeto (`finalidad`), dependencia, tipo, materia, fecha y los nombres de archivo de convocatoria, junta, apertura y fallo en `/biblioteca_digital/docart10/`.
- **Estatus**: con acta de fallo, concluida; con acta de apertura, en evaluación; si no, abierta hasta la fecha de apertura de la convocatoria o 30 días tras publicarse [SUPUESTO]. Las adjudicaciones directas se registran como concluidas.
- **Fechas**: de las recientes sin actas se lee la convocatoria. La Secretaría de Finanzas la publica dentro de un ZIP de 40 a 70 MB: el servidor acepta `Range`, así que se lee el directorio central y se baja solo el `*-C.pdf` (unos 200 KB). De ahí salen junta, apertura, fallo, fecha límite de bases, ley y origen de los recursos. Lo que dice "procedencia de los recursos: Federal" se descarta porque está en ComprasMX, igual que la "Licitación Pública Federal" y los números LA-, LO-, IA-.
- Las convocatorias de Educación están escaneadas y no dan fechas. SICOM (obra carretera) no publica aquí desde 2024 [BRECHA DE DATO].

### Nuevo León

- **Subastas**: `GET https://subasta.nl.gob.mx/monitoreosubastas.asp`, una sola página (cp1252 sin declarar, con comentarios HTML que se quitan) con las 521 subastas desde 2016: número, objeto con "SOLICITADO POR <dependencia>", fecha y las actas en `/docs/{tipo}_{id}.pdf`.
- **Detalle**: `monitoreopartidassubasta.asp?ids=N`: estatus ("Registro" mientras se inscriben, "Cerrada" al terminar), precio base por partida, ganador con su mejor oferta y proveedores participantes. Con ganador, el monto entra a precios y ganadores igual que CFE. Se lee el de las recientes que no han terminado.
- **Licitaciones de nl.gob.mx**: responden 403 a un lector que se identifica como tal; no se intenta saltar el bloqueo. Agua y Drenaje de Monterrey publica PDF escaneados.

### Portales estatales con lector genérico

Chihuahua, Puebla, Oaxaca, Durango, Zacatecas, Colima, Baja California Sur, Baja California, Yucatán y Michoacán tienen su lector en `src/supplysense/sources/<clave>.py`, con la receta en el docstring de cada módulo. Los de lector genérico exponen `fetch_list` y, si hace falta, `fetch_detail`: el pipeline pide el detalle una sola vez por registro reciente y conserva lo que salió de él. El registro de cada fuente (nombre, reglas de estatus, textos del sitio) está en `src/supplysense/fuentes.py`.

**Acceso desde GitHub Actions**: OAJ, COMPRAMEX (Estado de México) y el Periódico Oficial de Tabasco no responden a los servidores de la actualización diaria. Un portal caído se corta tras dos fallas de red y cada fuente tiene un tope de 12 minutos, así que la corrida sigue; esas fuentes se quedan con su última lectura buena y sus estatus caducan por antigüedad.

## Organismos fuera de ComprasMX

### Banco de México

- **Listado**: `POST https://www.banxico.org.mx/PortalProveedores/ConsultaProcedimientos` (en curso) y `ConsultaProcedimientosCerrados` (desde 2021), con `BMXC_materia` 1, 2 o 3 y los demás filtros vacíos. JSON en ISO-8859-1 sin declararlo.
- **Estatus**: `A` abierta, `L` en evaluación (ya se abrieron propuestas), `F` fallo publicado, `C` concluido; con motivo de cancelación, cancelada.
- **Etapas**: `POST ConsultaEtapas` con `BMXC_idProcedimiento`: aclaraciones, apertura, fallo y firma. Ganador y monto solo en actas PDF [BRECHA DE DATO].

### Órgano de Administración Judicial

- **Listado**: fragmentos de tabla `https://www.oaj.gob.mx/include/convocatorias/dgrm{AAAA}.html` y `dgim{AAAA}.html` que cargan las páginas `convocatoriasDGRMSG.htm` y `licitacionesDGIM.htm`. Número, documentos, fecha de publicación y objeto.
- **Estatus**: con acta de fallo, concluida; "(CANCELADA)" en el número, cancelada; si no, se estima por la fecha de publicación (30 días). Los ZIP de bases (hasta 516 MB) no se bajan.

### DOF, convocatorias

- **Notas**: `GET https://sidof.segob.gob.mx/dof/sidof/notas/DD-MM-AAAA` (JSON de la edición); se toman las de `codOrgaUno == "CV"`. **Detalle**: `GET https://sidof.segob.gob.mx/notas/docFuente/{codNota}`.
- **Formatos**: tabla de dos columnas (dato y valor), tabla con encabezados en un renglón y valores en el siguiente, o texto corrido. El DOF corta palabras y números con espacios ("diciembr e", "20 26"): las fechas se leen con el texto compactado.
- **Duplicados**: se descarta la nota si trae un número de ComprasMX (LA-, LO-, IA-…) o si el convocante es CFE o PEMEX, y en el build, la que repite el número de un portal que ya leemos (Banxico, OAJ). No se guardan los nombres de quien firma.
- Cada día se leen las ediciones de los últimos 3 días (las notas ya leídas no se vuelven a pedir; las descartadas sí, unas 200 peticiones); la carga inicial, 45.

### Tabasco

- **Listado**: Compranet 3.0 de la Secretaría Anticorrupción y Buen Gobierno estatal, `https://portalanticorrupcion.tabasco.gob.mx:85/compranet/Publico/`, pantallas `Vigentes` (venta de bases: abiertas), `Seguimiento` (todas, con estatus) y `Contratos`, para adquisiciones y obra pública. Detalle de la receta abajo.
- **Estatus oficial**: vigente, abierta; SEGUIMIENTO, en evaluación (ya no se venden bases); TERMINADA, DESIERTA o CANCELADA.
- **Convocatoria**: PDF escaneado con capa de texto. Se lee una vez: objeto ("relativa a … de conformidad"), ley y la tabla de fechas, cuyo texto sale en orden de columnas (bases, junta, apertura técnica, apertura económica) con el año separado; se toma el del número de licitación. El OCR deja errores como "1 O de noviembre", que se corrigen al leer.
- **Contratos**: proveedor e importe por número de licitación; el importe trae IVA y en precios se divide entre 1.16 [SUPUESTO].

### Estado de México

- **Receta**: la de abajo, con unas 24 peticiones por corrida y pausas de 2 s: sector central con estatus 1 a 4 y los tipos 3, 1 y 5 con estatus 0.
- **Sector central**: número, convocatoria, partida genérica (sirve de título), fecha, estatus y etapa oficiales.
- **Organismos, municipios y autónomos**: solo filas que parecen licitación o invitación y traen objeto; se descartan documentos ("ACTA…", "FALLO…", "… - CONTRATO"), adjudicaciones directas, números cortados y listas de números. La dependencia se deduce de prefijos inequívocos (ISSEMYM, ISEM, JCEM, CAEM, DIFEM, SEIEM, COBAEM y otros); si no, "Organismo auxiliar" o "Municipio del Estado de México". Estatus estimado: abierta 14 días tras publicarse.
- **Sin liga directa**: COMPRAMEX guarda la fila elegida en la sesión; el sitio liga a la búsqueda.

### Recetas de referencia

- **Estado de México** (AMARILLO, revisado el 26-11-2026): COMPRAMEX (`compramex.edomex.gob.mx/compramex/public/catalogosExternos/procedimientsoAdquisitivos.xhtml`) es JSF/PrimeFaces, pero sí tiene lista global. Con "Unidad administrativa = 0" trae todo un tipo de organismo (3 auxiliares, 1 municipios, 5 autónomos; el 6, sector central, exige estatus 1 a 4). Receta: GET por `javax.faces.ViewState`; POST AJAX `change` de `formulario:slTipoOrganismo` (salvo tipo 6); POST `formulario:btnFiltrar` (da `rowCount` y el id de la tabla); POST AJAX de paginación con `_rows` igual a `rowCount` (1,671 filas en una respuesta). Solo el año en curso; el histórico está en `historico/historicoProcedimientos.xhtml`. Problemas: filas que son documentos ("ACTA…", "FALLO…") y números repetidos; la dependencia no aparece (se deduce del prefijo: ISEM-, ISSEMYM, JCEM, DIFEM); solo el sector central tiene estatus confiable y PDF con texto. **Un firewall corta la conexión por volumen acumulado** (unas 130 peticiones en 20 minutos bastaron para un bloqueo de más de 20 minutos): presupuesto diario de unas 20 peticiones de lista y 40 de detalle [ESTIMADO].
- **Tabasco** (AMARILLO, revisado el 26-11-2026): el iframe viejo (`187.157.9.81`) está muerto. Su reemplazo es Compranet 3.0 de la Secretaría Anticorrupción y Buen Gobierno estatal: `https://portalanticorrupcion.tabasco.gob.mx:85/compranet/Publico/Licitacion_Adquisiciones/Adq_{Vigentes,Seguimiento,Fallos,Contratos}.aspx` y `Licitacion_Obra_Pub/Obra_Pub_*.aspx`. ASP.NET WebForms con DevExpress: dos GET (el primero crea la sesión), paginación por POST con `__EVENTTARGET=ctl00$ContentPlaceHolder1$grd_licitaciones` y `__EVENTARGUMENT=12|PAGERONCLICK3|PN<k>`; año con `chklist_anio`. 2026: 59 de adquisiciones y 25 de obra; contratos con proveedor e importe (130 en 2025). Objeto y fechas solo en PDF escaneado con OCR; el Periódico Oficial (`tabasco.gob.mx/PeriodicoOficial/resultado/LICITACI/0?page=N`) da convocante y objeto en la lista.
### Pendientes

- **SCJN**: su página de vigentes trae uno o dos procedimientos; sus licitaciones públicas salen en el DOF y muchas compras las hace el OAJ.
- **INE, UNAM y Cámara de Diputados**: sus licitaciones públicas entran por el DOF; sus portales propios (Elementor, certificado incompleto y Oracle APEX) quedan para después.
- **Veracruz y TEPJF**: protegidos con verificación anti-robots; no se intenta saltarla.

## Advertencia

SupplySense reúne información pública para consulta. No constituye opinión legal ni asesoría fiscal; antes de participar en un procedimiento, valida bases, fechas y requisitos en la fuente oficial.
