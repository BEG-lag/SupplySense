"""Registro único de fuentes. Todo lo que el build, los feeds, el pipeline y el sitio necesitan
saber de cada fuente sale de aquí: nombre, ámbito, prefijos, cómo se estima su estatus, la
etiqueta del botón a la fuente oficial y el texto de la página de Fuentes.

Agregar un portal: su lector en ``sources/``, una entrada aquí y su función en el pipeline.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Fuente:
    clave: str
    nombre: str
    ambito: str  # federal | estatal | municipal | autonomo | dof
    id_prefijo: str  # inicio del id de cada registro ("jal:")
    portal: str  # página oficial que se cita
    que: str  # qué aporta
    limites: str  # qué no hace o cómo se estima
    liga: str = "Ver en la fuente oficial"  # texto del botón a la fuente
    entidad: str | None = None  # estado de un portal estatal
    prefijo_comprador: str | None = None  # id de comprador de portales propios ("jal-…")
    estatus_oficial: bool = False  # el portal dice si está abierta (no se estima)
    adjudicaciones: bool = False  # trae ganador y monto en el propio procedimiento
    dias_vigencia: int | None = None  # sin fecha de apertura: abierta estos días tras publicarse
    iva_incluido: bool = False  # el monto publicado trae IVA

    @property
    def portal_propio(self) -> bool:
        return self.prefijo_comprador is not None


FUENTES: tuple[Fuente, ...] = (
    Fuente(
        "comprasmx",
        "ComprasMX",
        "federal",
        "cmx:",
        "https://comprasmx.buengobierno.gob.mx/datos-abiertos",
        "Todos los expedientes y contratos desde 2025 de la Administración Pública Federal y de "
        "los estados y municipios cuando usan dinero federal (más de 800 compradores), y el "
        "histórico de contratos de CompraNet 2023 y 2024. Los de IMP, "
        "CENACE, CENAGAS, SENER, INEEL, ASEA, CNE y CONUEE, y los que hablan de gasoductos, "
        "hidrocarburos o refinerías, forman la vertical de energía.",
        "CFE y PEMEX no publican en ComprasMX. Los archivos son fotos completas de cada año: se "
        "descargan cada día y no se guardan en el repositorio. Vienen en una codificación mixta "
        "que se corrige al leerlos. De 2023 y 2024 solo quedan los contratos: se ven los "
        "procedimientos que terminaron en contrato, sin liga al anuncio, que ya no existe. Un "
        "proyecto de convocatoria vigente se muestra como aviso: todavía no se reciben propuestas.",
        liga="Ver en ComprasMX",
    ),
    Fuente(
        "cfe",
        "CFE",
        "federal",
        "cfe:",
        "https://msc.cfe.mx/Aplicaciones/NCFE/Concursos/",
        "Todos los procedimientos del Micrositio de Concursos desde 2015: estatus, ganadores y "
        "monto adjudicado. De los vigentes se lee además el detalle (empresa de CFE y fechas de "
        "apertura y fallo).",
        "El detalle no tiene liga pública directa: el sitio te lleva al buscador de CFE y te da "
        "el número para copiarlo.",
        liga="Abrir el buscador de CFE",
        adjudicaciones=True,
    ),
    Fuente(
        "pemex",
        "PEMEX",
        "federal",
        "pemex:",
        "https://www.pemex.com/procura/procedimientos-de-contratacion/concursosabiertos/Paginas/"
        "default.aspx",
        "Los avisos de concursos abiertos que PEMEX publica por segmento (Exploración y "
        "Producción, Transformación Industrial, Logística y soporte).",
        "PEMEX no publica en datos abiertos la fecha límite, el monto ni el ganador. Un aviso se "
        "marca como abierto (estimado) durante 30 días desde su publicación.",
        liga="Ver en el portal de PEMEX",
    ),
    Fuente(
        "jalisco",
        "Jalisco",
        "estatal",
        "jal:",
        "https://compras.jalisco.gob.mx/requisition/tree",
        "Compras con recursos propios del gobierno de Jalisco (Secretaría de Administración): "
        "convocatorias abiertas, en junta, en evaluación y canceladas, con el calendario de junta, "
        "apertura y fallo.",
        "El portal solo lista lo vigente: lo que sale del listado se conserva con su último "
        "estado y se da por concluido cuando pasa la fecha de fallo. Lo que tiene número federal "
        "ya viene de ComprasMX y no se duplica.",
        liga="Ver en Compras Jalisco",
        entidad="Jalisco",
        prefijo_comprador="jal",
        estatus_oficial=True,
    ),
    Fuente(
        "cdmx",
        "CDMX",
        "estatal",
        "cdmx:",
        "https://concursodigital.finanzas.cdmx.gob.mx/convocatorias_publicas",
        "Concurso Digital de la Ciudad de México: convocatorias de dependencias locales con "
        "fechas de junta de aclaraciones, apertura y fallo.",
        "El portal no publica estatus: se estima por fechas. No se guardan el nombre del servidor "
        "público responsable ni datos bancarios que muestra la página.",
        liga="Ver en Concurso Digital CDMX",
        entidad="Ciudad de México",
        prefijo_comprador="cdmx",
    ),
    Fuente(
        "campeche",
        "Campeche",
        "estatal",
        "camp:",
        "https://safin.campeche.gob.mx/convocatorias/estatales",
        "Licitaciones públicas estatales de la Secretaría de Administración, Finanzas y "
        "Planeación de Campeche, leídas del PDF de cada convocatoria: objeto, dependencia que "
        "solicita, ley aplicable y fechas.",
        "Solo las de esa Secretaría; las de salud, obra pública y municipios (Carmen incluido) "
        "aún no. El estatus se estima por fechas.",
        liga="Descargar la convocatoria (PDF)",
        entidad="Campeche",
        prefijo_comprador="camp",
    ),
    Fuente(
        "guanajuato",
        "Guanajuato",
        "estatal",
        "gto:",
        "https://transparencia.guanajuato.gob.mx/transparencia/informacion_publica_licitaciones.php",
        "Licitaciones, invitaciones y adjudicaciones del gobierno de Guanajuato desde 2021, en el "
        "portal de la Unidad de Transparencia. De las recientes se leen las fechas y la ley "
        "aplicable en la convocatoria (incluso dentro del ZIP de la Secretaría de Finanzas, sin "
        "bajarlo completo).",
        "No publica estatus: con acta de fallo se da por concluida, con acta de apertura queda en "
        "evaluación, y si no, se estima por fechas. Las convocatorias escaneadas (Educación) no "
        "dan fechas. Lo pagado con recursos federales se descarta porque ya está en ComprasMX.",
        liga="Ver la convocatoria de Guanajuato",
        entidad="Guanajuato",
        prefijo_comprador="gto",
        dias_vigencia=30,
    ),
    Fuente(
        "nuevo_leon",
        "Nuevo León",
        "estatal",
        "nl:",
        "https://subasta.nl.gob.mx/monitoreosubastas.asp",
        "Subastas electrónicas inversas del gobierno de Nuevo León desde 2016: dependencia que "
        "solicita, fecha, precio base, ganador, mejor oferta y proveedores que participaron.",
        "Las convocatorias de licitación de nl.gob.mx rechazan a los lectores automáticos y no se "
        "leen; las de Agua y Drenaje de Monterrey están escaneadas.",
        liga="Ver la subasta en Nuevo León",
        entidad="Nuevo León",
        prefijo_comprador="nl",
        estatus_oficial=True,
        adjudicaciones=True,
    ),
    Fuente(
        "tabasco",
        "Tabasco",
        "estatal",
        "tab:",
        "https://portalanticorrupcion.tabasco.gob.mx:85/compranet/Publico/"
        "Licitacion_Adquisiciones/Adq_Seguimiento.aspx",
        "Licitaciones estatales de adquisiciones y obra en el Compranet 3.0 de la Secretaría "
        "Anticorrupción y Buen Gobierno de Tabasco: estatus oficial, convocatoria y, cuando hay "
        "contrato, proveedor e importe. El objeto y la publicación salen del Periódico Oficial.",
        "La mayoría de las convocatorias son escaneos sin texto: si la nota del Periódico Oficial "
        "no casa por número o consecutivo, queda como «Licitación <número> de <convocante>». "
        "Varias dependencias publican convocatorias solo en el Periódico Oficial y no en "
        "Compranet, y el Periódico Oficial no responde a la actualización automática: esas no se "
        "ven. El importe de los contratos viene con IVA; en precios se le quita el 16%.",
        liga="Descargar la convocatoria (PDF)",
        entidad="Tabasco",
        prefijo_comprador="tab",
        estatus_oficial=True,
        adjudicaciones=True,
        iva_incluido=True,
    ),
    Fuente(
        "edomex",
        "Estado de México",
        "estatal",
        "mex:",
        "https://compramex.edomex.gob.mx/compramex/public/catalogosExternos/"
        "procedimientsoAdquisitivos.xhtml",
        "COMPRAMEX: procedimientos del sector central del Estado de México (con estatus y etapa "
        "oficiales) y licitaciones e invitaciones de organismos auxiliares y municipios que traen "
        "su objeto.",
        "No hay liga directa a cada procedimiento ni dice qué dependencia compra en organismos y "
        "municipios (se deduce del prefijo cuando es inequívoco). Ahí el estatus se estima: "
        "abierta solo 14 días tras publicarse. Se leen unas 24 páginas al día porque el portal "
        "bloquea por volumen; los documentos subidos como procedimientos y las adjudicaciones "
        "directas se descartan.",
        liga="Buscar en COMPRAMEX",
        entidad="Estado de México",
        prefijo_comprador="mex",
        dias_vigencia=14,
    ),
    Fuente(
        "chihuahua",
        "Chihuahua",
        "estatal",
        "chih:",
        "https://contrataciones.chihuahua.gob.mx/",
        "Portal de Contrataciones Abiertas de la Secretaría de la Función Pública de Chihuahua: "
        "licitaciones e invitaciones con recursos estatales de 215 entes (dependencias, "
        "organismos, autónomos y municipios como Juárez), con fechas de junta, apertura y fallo y, "
        "cuando hay contrato, proveedor y monto.",
        "El estatus «Vigente» del portal no se actualiza: el sitio lo calcula con las fechas. Se "
        "lee lo de los últimos 120 días y lo programado a 60; lo anterior se conserva.",
        liga="Ver en Contrataciones Abiertas",
        entidad="Chihuahua",
        prefijo_comprador="chih",
        adjudicaciones=True,
        dias_vigencia=30,
    ),
    Fuente(
        "puebla",
        "Puebla",
        "estatal",
        "pue:",
        "https://licitaciones.puebla.gob.mx/",
        "Licitaciones estatales de Puebla, de adquisiciones y de obra pública, con dependencia, "
        "objeto y el calendario completo que publica el portal (bases, junta, aperturas y fallo).",
        "Las invitaciones y adjudicaciones no se publican como convocatoria. No hay ganadores por "
        "procedimiento. Lo de recursos federales se deja porque está en ComprasMX.",
        liga="Ver en Licitaciones Puebla",
        entidad="Puebla",
        prefijo_comprador="pue",
        dias_vigencia=30,
    ),
    Fuente(
        "oaxaca",
        "Oaxaca",
        "estatal",
        "oax:",
        "https://www.oaxaca.gob.mx/administracion/licitaciones/",
        "Licitaciones e invitaciones de la Secretaría de Administración (compras de todas las "
        "dependencias, con la que solicita) y obra pública de la Secretaría de Infraestructuras "
        "(SINFRA), con las bases y actas publicadas.",
        "No publica estatus: con acta de fallo se da por concluida, con acta de apertura queda en "
        "evaluación y, si no, se considera abierta 15 días tras publicarse. Las fechas de cada "
        "acto están en las bases y aún no se leen.",
        liga="Descargar las bases (PDF)",
        entidad="Oaxaca",
        prefijo_comprador="oax",
        dias_vigencia=15,
    ),
    Fuente(
        "durango",
        "Durango",
        "estatal",
        "dgo:",
        "https://comprasestatal.durango.gob.mx/consulta/ProcedimientosDeContratacion",
        "CompraNet Estatal de Durango (Secretaría de Contraloría): licitaciones, invitaciones y "
        "adjudicaciones directas de dependencias, organismos, el instituto electoral y municipios "
        "desde 2017; de las recientes se leen la unidad compradora y las fechas de junta, apertura "
        "y fallo.",
        "No publica estatus ni ganadores: las adjudicaciones directas se dan por concluidas y lo "
        "demás se estima por fechas. Lo que trae número de control federal (LA-, IA-…) se descarta "
        "porque ya está en ComprasMX.",
        liga="Ver en CompraNet Durango",
        entidad="Durango",
        prefijo_comprador="dgo",
        dias_vigencia=15,
    ),
    Fuente(
        "zacatecas",
        "Zacatecas",
        "estatal",
        "zac:",
        "https://funcionpublica.zacatecas.gob.mx/licitaciones",
        "Licitaciones e invitaciones del gobierno de Zacatecas en el portal de la Secretaría de la "
        "Función Pública (Administración, Obras Públicas, Salud, DIF, INZACE y otras): objeto, "
        "convocante, límite de bases y, del detalle, junta, apertura y fallo.",
        "«Convocatoria abierta» es oficial mientras se venden bases; después el estatus se estima "
        "por fechas. No hay ganadores. Los números con prefijo federal (LA-, IA-…) se descartan.",
        liga="Ver en Función Pública Zacatecas",
        entidad="Zacatecas",
        prefijo_comprador="zac",
        dias_vigencia=15,
    ),
    Fuente(
        "colima",
        "Colima",
        "estatal",
        "col:",
        "https://secop.col.gob.mx/",
        "SECOP, el sistema de compras públicas de Colima: licitaciones de Planeación y Finanzas, "
        "Salud, Educación, DIF, Seguridad, IPECOL, Infraestructura y CIAPACOV desde 2017, con "
        "estatus oficial (en proceso, concluida, desierta o cancelada) y fechas de bases, junta, "
        "presentación de propuestas y fallo.",
        "No publica fecha de publicación ni ganadores; el comité que convoca se traduce a su "
        "dependencia. Las de número LO- o LA- (recursos federales, sobre todo del INCOIFED) se "
        "descartan.",
        liga="Ver en SECOP Colima",
        entidad="Colima",
        prefijo_comprador="col",
    ),
    Fuente(
        "bcs",
        "Baja California Sur",
        "estatal",
        "bcs:",
        "https://finanzas.bcs.gob.mx/licitaciones-finanzas/",
        "Licitaciones públicas estatales de la Secretaría de Finanzas y Administración de Baja "
        "California Sur; de la convocatoria en PDF se leen el área usuaria, el periodo de bases, "
        "la junta, la apertura técnica y económica y el fallo.",
        "Solo hay publicaciones desde octubre de 2026. No hay estatus ni ganadores: se estima por "
        "fechas. El fallo es la fecha límite que da la convocatoria.",
        liga="Ver la licitación en Finanzas BCS",
        entidad="Baja California Sur",
        prefijo_comprador="bcs",
        dias_vigencia=15,
    ),
    Fuente(
        "baja_california",
        "Baja California",
        "estatal",
        "bc:",
        "https://tramites.ebajacalifornia.gob.mx/Compras/Licitaciones",
        "Licitaciones estatales de la Oficialía Mayor de Gobierno de Baja California en la "
        "Plataforma Integral de Adquisiciones, con carácter, descripción y fechas de junta, "
        "apertura técnica, apertura económica y fallo.",
        "El estatus del portal (convocatoria o fallo) no se actualiza a tiempo: se estima por "
        "fechas. No hay ganadores. Las licitaciones federales del mismo portal ya están en "
        "ComprasMX.",
        liga="Ver en Compras Baja California",
        entidad="Baja California",
        prefijo_comprador="bc",
        dias_vigencia=15,
    ),
    Fuente(
        "yucatan",
        "Yucatán",
        "estatal",
        "yuc:",
        "https://adquisiciones.yucatan.gob.mx/licitaciones",
        "Licitaciones públicas de dependencias y entidades de Yucatán en la Plataforma de "
        "Adquisiciones: las que están en proceso, con fechas de bases, junta, apertura y fallo, y "
        "todas las del año con su publicación en el Diario Oficial del Estado.",
        "Lo que sale de «en proceso» se da por concluido; no hay ganadores. Las de recurso federal "
        "se descartan porque ya están en ComprasMX.",
        liga="Ver la convocatoria en el Diario Oficial",
        entidad="Yucatán",
        prefijo_comprador="yuc",
        dias_vigencia=12,
    ),
    Fuente(
        "sonora",
        "Sonora",
        "estatal",
        "son:",
        "https://compranetv2.sonora.gob.mx/inicio/portal-licitaciones",
        "CompraNet Sonora: licitaciones públicas y simplificadas y adjudicaciones directas del "
        "gobierno estatal, sus organismos y los municipios que lo usan, desde abril de 2024, con "
        "estatus oficial y fechas de inscripción, junta, apertura y fallo de lo vigente.",
        "El ganador y el monto solo vienen en actas escaneadas: no se leen. Las adjudicaciones "
        "directas no traen fecha. El nombre del servidor lleva guion bajo: la conexión verifica "
        "la cadena de certificados como siempre y el nombre con una regla propia.",
        liga="Ver en CompraNet Sonora",
        entidad="Sonora",
        prefijo_comprador="son",
        estatus_oficial=True,
    ),
    Fuente(
        "sinaloa",
        "Sinaloa",
        "estatal",
        "sin:",
        "https://compranet.sinaloa.gob.mx/",
        "CompraNet Sinaloa: licitaciones de unas 78 dependencias estatales, ayuntamientos y "
        "juntas de agua desde 2012, con su convocatoria y las actas de junta, apertura y fallo.",
        "Las fechas de junta y apertura solo vienen en los documentos: la etapa sale de las actas "
        "publicadas y la fecha de alta en el portal se toma como publicación. Sin ganador ni "
        "monto. Las de más movimiento se leen cada día; el resto, cada semana.",
        liga="Ver la convocatoria",
        entidad="Sinaloa",
        prefijo_comprador="sin",
        dias_vigencia=20,
    ),
    Fuente(
        "hidalgo",
        "Hidalgo",
        "estatal",
        "hgo:",
        "https://s-infraestructura.hidalgo.gob.mx/",
        "Obra pública de la Secretaría de Infraestructura Pública y Desarrollo Urbano Sostenible "
        "(antes SOPOT) desde 2018: objeto y localidad, venta de bases, bases y actas publicadas.",
        "Solo obra pública; las compras de la Oficialía Mayor van en su propia fuente. La etapa "
        "sale de las actas; sin ganador ni monto.",
        liga="Bajar las bases",
        entidad="Hidalgo",
        prefijo_comprador="hgo",
        dias_vigencia=15,
    ),
    Fuente(
        "hidalgo_om",
        "Hidalgo, Oficialía Mayor",
        "estatal",
        "hgoom:",
        "https://siom.hidalgo.gob.mx/LICITACIONES/VISTAS/WebFrmLC004.aspx",
        "Licitaciones públicas de la Oficialía Mayor en SIOM (unas mil al año), que compra para "
        "las dependencias del Ejecutivo: fecha de publicación y actas de junta, apertura y fallo; "
        "de la convocatoria en PDF, el objeto, el área que pide la compra y las fechas de junta y "
        "apertura.",
        "La etapa sale de las actas publicadas; sin ganador ni monto. El objeto solo se lee de las "
        "publicadas en los últimos 30 días; las anteriores muestran el número.",
        liga="Bajar la convocatoria",
        entidad="Hidalgo",
        prefijo_comprador="hgoom",
        dias_vigencia=10,
    ),
    Fuente(
        "morelos",
        "Morelos",
        "estatal",
        "mor:",
        "https://compras.morelos.gob.mx/procedimientos?tipo=LPN",
        "Portal de compras de la Secretaría de Administración y Finanzas: licitaciones públicas e "
        "invitaciones estatales del año, con convocatoria, bases y actas.",
        "Las fechas solo están en PDF escaneados: la etapa sale de las actas publicadas (apertura, "
        "fallo). Las invitaciones traen fecha de emisión; las licitaciones, no. Lo anterior a "
        "2026 está en otro sitio que no se lee.",
        liga="Ver la convocatoria",
        entidad="Morelos",
        prefijo_comprador="mor",
        estatus_oficial=True,
        dias_vigencia=20,
    ),
    Fuente(
        "chiapas",
        "Chiapas",
        "estatal",
        "chis:",
        "https://oficialiamayor.chiapas.gob.mx/Home/VistaConvocatorias?TipoConvocatoria=2",
        "Licitaciones públicas y restringidas de la Oficialía Mayor desde 2021, con fechas de "
        "inicio y vencimiento, y licitaciones públicas de obra de la Secretaría de "
        "Infraestructura con objeto, junta, apertura y plazo.",
        "De Oficialía Mayor solo se conoce la partida presupuestal: el objeto preciso está en las "
        "bases. Sin ganador ni monto. Las invitaciones de obra aún no se leen.",
        liga="Ver la convocatoria",
        entidad="Chiapas",
        prefijo_comprador="chis",
        dias_vigencia=15,
    ),
    Fuente(
        "slp",
        "San Luis Potosí",
        "estatal",
        "slp:",
        "https://periodicooficial.slp.gob.mx/",
        "Convocatorias de licitación pública de dependencias estatales y municipios publicadas en "
        'el Periódico Oficial "Plan de San Luis" desde 2024, con el objeto tomado del PDF.',
        "El portal de Oficialía Mayor no publica licitaciones. Las fechas de junta y apertura "
        "vienen en el PDF con formatos distintos: el estatus se estima con la publicación. Sin "
        "ganador ni monto.",
        liga="Ver la convocatoria (PDF)",
        entidad="San Luis Potosí",
        prefijo_comprador="slp",
        dias_vigencia=15,
    ),
    Fuente(
        "aguascalientes",
        "Aguascalientes",
        "estatal",
        "ags:",
        "https://eservicios2.aguascalientes.gob.mx/sae/ConvocatoriasAnexos/Default.aspx",
        "Licitaciones públicas e invitaciones de la Dirección General de Adquisiciones de la "
        "Secretaría de Administración, con convocatoria y actas; de lo abierto, objeto, área "
        "requirente y calendario tomados de la convocatoria.",
        "El portal solo muestra el año en curso. El ganador solo está en actas escaneadas. La "
        "obra pública (SOP) no se lee: su sitio no deja ver su robots.txt.",
        liga="Ver la convocatoria",
        entidad="Aguascalientes",
        prefijo_comprador="ags",
        dias_vigencia=15,
    ),
    Fuente(
        "nayarit",
        "Nayarit",
        "estatal",
        "nay:",
        "https://periodicooficial.nayarit.gob.mx/publicaciones",
        "Convocatorias de licitación publicadas en el Periódico Oficial desde 2025: sobre todo del "
        "Instituto de Adquisiciones (INAAPS), que compra para las dependencias, y de algunos "
        "ayuntamientos; objeto, junta y apertura tomados del PDF.",
        "El portal del gobierno rechaza a lectores automáticos y se respeta. No hay fallo, "
        "ganador ni monto, y las invitaciones no se publican.",
        liga="Ver el Periódico Oficial (PDF)",
        entidad="Nayarit",
        prefijo_comprador="nay",
        dias_vigencia=15,
    ),
    Fuente(
        "tlaxcala",
        "Tlaxcala",
        "estatal",
        "tlax:",
        "https://publicaciones.tlaxcala.gob.mx/",
        "Licitaciones públicas publicadas en el Periódico Oficial del Estado desde 2024; hoy son "
        "del Poder Judicial del estado.",
        "El Ejecutivo no publica en ningún canal legible sus licitaciones con recursos propios "
        "(lo que licita con ley federal llega por ComprasMX). Sin ganador ni monto.",
        liga="Ver el Periódico Oficial (PDF)",
        entidad="Tlaxcala",
        prefijo_comprador="tlax",
        dias_vigencia=20,
    ),
    Fuente(
        "queretaro",
        "Querétaro",
        "estatal",
        "qro:",
        "https://ceiqro.queretaro.gob.mx/",
        "Licitaciones de la Comisión Estatal de Infraestructura desde 2025: obra pública con "
        "objeto, venta de bases, junta, apertura y fallo tomados de la convocatoria, y "
        "adquisiciones e invitaciones restringidas con su objeto.",
        "El portal de compras del gobierno prohíbe la lectura automática en su robots.txt y se "
        "respeta; La Sombra de Arteaga no publica convocatorias. Falta la compra central de "
        "Oficialía Mayor. Sin ganador ni monto.",
        liga="Ver la convocatoria",
        entidad="Querétaro",
        prefijo_comprador="qro",
        dias_vigencia=20,
    ),
    Fuente(
        "coahuila",
        "Coahuila",
        "estatal",
        "coah:",
        "https://periodico.segobcoahuila.gob.mx/",
        "Licitaciones públicas que se publican en el Periódico Oficial desde 2025 (obra de "
        "Infraestructura, agua, Instituto Electoral y municipios), con número, convocante y "
        "fecha del índice mensual.",
        "Finanzas protege su portal con verificación anti-robots y no se salta. Los ejemplares "
        "son escaneos: el objeto y las fechas no se leen. El Periódico trae solo una parte de "
        "las licitaciones.",
        liga="Ver el Periódico Oficial (PDF)",
        entidad="Coahuila",
        prefijo_comprador="coah",
        dias_vigencia=15,
    ),
    Fuente(
        "tamaulipas",
        "Tamaulipas",
        "estatal",
        "tam:",
        "https://po.tamaulipas.gob.mx/",
        "Convocatorias de licitación del Periódico Oficial (Administración, Obras Públicas, DIF, "
        "ITIFE, Poder Judicial y ayuntamientos), con convocante, número y objeto del sumario de "
        "cada ejemplar; de Administración, también junta, apertura y fallo.",
        "El portal de compras tiene CAPTCHA y el de Obras Públicas verificación anti-robots: no "
        "se leen. Sin ganador ni monto.",
        liga="Ver el Periódico Oficial (PDF)",
        entidad="Tamaulipas",
        prefijo_comprador="tam",
        dias_vigencia=15,
    ),
    Fuente(
        "veracruz",
        "Veracruz",
        "estatal",
        "ver:",
        "https://www.editoraveracruz.gob.mx/consulta_publica/index",
        "Convocatorias de licitación publicadas en la Gaceta Oficial desde diciembre de 2025 "
        "(Infraestructura y Obras Públicas, Finanzas, Salud, Universidad Veracruzana, Fiscalía, "
        "Poder Judicial y ayuntamientos), con número, objeto y dependencia del sumario; junta, "
        "apertura y fallo del PDF.",
        "El portal de compras tiene CAPTCHA y no se toca. Las invitaciones no se publican en la "
        "Gaceta. Sin ganador ni monto.",
        liga="Ver la Gaceta Oficial (PDF)",
        entidad="Veracruz",
        prefijo_comprador="ver",
        dias_vigencia=15,
    ),
    Fuente(
        "guerrero",
        "Guerrero",
        "estatal",
        "gro:",
        "https://compranet.guerrero.gob.mx/expedientespublicos.aspx",
        "CompraNet-Guerrero: licitaciones e invitaciones de dependencias, organismos y algunos "
        "municipios desde 2019, con objeto, dependencia, fecha de publicación y estatus oficial "
        "(vigente, por adjudicar, adjudicado, cancelado).",
        "No trae fechas de junta, apertura ni fallo, ganador ni monto; algunos expedientes se "
        "quedan como vigentes por años, así que el estatus se estima con la publicación.",
        liga="Ver en CompraNet-Guerrero",
        entidad="Guerrero",
        prefijo_comprador="gro",
        dias_vigencia=20,
    ),
    Fuente(
        "quintana_roo",
        "Quintana Roo",
        "estatal",
        "qroo:",
        "https://sefiplan.qroo.gob.mx/site/Licitacionesfp",
        "Licitaciones de la Secretaría de Finanzas y Planeación (SEFIPLAN), con objeto, fecha "
        "límite de registro y costo de la convocatoria.",
        "Solo trae de 2019 a marzo de 2024: el sistema central de licitaciones y el Periódico "
        "Oficial no responden [BRECHA DE DATO]. Se revisa cada día por si vuelve a publicar.",
        liga="Ver en SEFIPLAN",
        entidad="Quintana Roo",
        prefijo_comprador="qroo",
        dias_vigencia=15,
    ),
    Fuente(
        "zapopan",
        "Zapopan",
        "municipal",
        "zap:",
        "https://pagos.zapopan.gob.mx/PortalProveedores/Inicio/Licitaciones",
        "Portal de Proveedores del Gobierno Municipal de Zapopan: licitaciones públicas activas y "
        "su histórico desde 2017 (unas 800 al año), con fechas de publicación y cierre y las bases "
        "en PDF.",
        "La descripción es la partida del gasto; el objeto preciso está en las bases. Sin ganador "
        "ni monto. El estatus se estima con la fecha de cierre.",
        liga="Ver las bases",
        entidad="Jalisco",
        prefijo_comprador="zap",
    ),
    Fuente(
        "seapal",
        "SEAPAL Vallarta",
        "municipal",
        "seapal:",
        "https://www.seapal.gob.mx/concursos-y-licitaciones",
        "Licitaciones del Sistema de Agua Potable, Drenaje y Alcantarillado de Puerto Vallarta: "
        "activas y vencidas desde 2020, con fecha de cierre, convocatoria y actas.",
        "Sin fecha de publicación, ganador ni monto. El estatus se estima con la fecha de cierre.",
        liga="Ver la convocatoria",
        entidad="Jalisco",
        prefijo_comprador="seapal",
    ),
    Fuente(
        "san_pedro",
        "San Pedro Garza García",
        "municipal",
        "spgg:",
        "https://licitaciones.sanpedro.gob.mx/",
        "Licitaciones públicas de la Dirección de Adquisiciones del municipio, con área "
        "solicitante, etapas fechadas (convocatoria, bases, junta, aperturas, fallo) y el "
        "estatus del portal; de lo abierto, junta y apertura programadas salen de las bases.",
        "«En proceso» se precisa con las etapas publicadas. La convocatoria es un escaneo. "
        "Sin ganador ni monto.",
        liga="Ver las bases",
        entidad="Nuevo León",
        prefijo_comprador="spgg",
        dias_vigencia=20,
    ),
    Fuente(
        "tlajomulco",
        "Tlajomulco de Zúñiga",
        "municipal",
        "tlaj:",
        "https://transparencia.tlajomulco.gob.mx/transparencia/articulo-8/convocatorias-y-resoluciones",
        "Convocatorias de adquisiciones del municipio y de su instituto juvenil desde 2026, "
        "con y sin concurrencia del comité, con convocatoria, junta, apertura y sentido del "
        "fallo.",
        "El estatus sale de los documentos publicados. Las convocatorias son escaneos, sin "
        "apertura programada. Sin ganador ni monto.",
        liga="Ver la convocatoria",
        entidad="Jalisco",
        prefijo_comprador="tlaj",
        dias_vigencia=15,
    ),
    Fuente(
        "puebla_capital",
        "Puebla, municipio",
        "municipal",
        "pbc:",
        "https://pueblacapital.gob.mx/convocatorias/adjudicaciones",
        "Convocatorias del Comité Municipal de Adjudicaciones de Puebla desde 2025, con "
        "objeto, fecha de publicación y convocatoria y bases en PDF.",
        "Los PDF son escaneos: sin junta, apertura, estatus, ganador ni monto. El estatus se "
        "estima con la publicación.",
        liga="Ver la convocatoria",
        entidad="Puebla",
        prefijo_comprador="pbc",
        dias_vigencia=21,
    ),
    Fuente(
        "tijuana",
        "Tijuana",
        "municipal",
        "tij:",
        "https://www.tijuana.gob.mx/dependencias/OM/index.aspx",
        "Licitaciones públicas de la Oficialía Mayor del Ayuntamiento desde 2025, con el "
        "estatus que publica el portal (activa, concluida, desierta, cancelada), objeto, "
        "apertura y convocatoria.",
        "Sin fecha de publicación, ganador ni monto; la convocatoria es un escaneo. Junta y "
        "fallo solo salen de las bases que traen texto.",
        liga="Ver la convocatoria",
        entidad="Baja California",
        prefijo_comprador="tij",
        estatus_oficial=True,
        dias_vigencia=30,
    ),
    Fuente(
        "leon",
        "León",
        "municipal",
        "leon:",
        "https://leon.gob.mx/convocatorias-licitaciones.php",
        "Licitaciones públicas nacionales y locales del Municipio de León desde 2025, con "
        "objeto, apertura y bases en PDF; de las bases recientes salen junta y fallo.",
        "Sin fecha de publicación, estatus, ganador ni monto: el estatus se estima con la "
        "apertura.",
        liga="Ver las bases",
        entidad="Guanajuato",
        prefijo_comprador="leon",
        dias_vigencia=30,
    ),
    Fuente(
        "saltillo",
        "Saltillo",
        "municipal",
        "salt:",
        "https://saltillo.gob.mx/licitaciones/",
        "Licitaciones del municipio (Tesorería, obra pública, Instituto Municipal de "
        "Movilidad y DIF) con objeto, publicación y convocatoria en PDF, de donde salen "
        "junta, apertura y fallo programados.",
        "No publica actas ni estatus: se estima con las fechas de la convocatoria o con la "
        "publicación. Sin ganador ni monto.",
        liga="Ver la convocatoria",
        entidad="Coahuila",
        prefijo_comprador="salt",
        dias_vigencia=15,
    ),
    Fuente(
        "cespt",
        "CESPT Tijuana",
        "estatal",
        "cespt:",
        "https://www.cespt.gob.mx/transparenciacespt/convocalicita.aspx",
        "Licitaciones e invitaciones propias de la Comisión Estatal de Servicios Públicos de "
        "Tijuana (agua) desde 2025: adquisiciones, servicios y obra, con publicación, actas "
        "y, en adquisiciones, el calendario de las bases.",
        "Las licitaciones OM-CESPT las conduce la Oficialía Mayor y vienen en Baja "
        "California. La etapa sale de las actas; la obra no trae apertura (escaneos). Sin "
        "ganador ni monto.",
        liga="Ver la convocatoria",
        entidad="Baja California",
        prefijo_comprador="cespt",
        dias_vigencia=30,
    ),
    Fuente(
        "michoacan",
        "Michoacán",
        "estatal",
        "mich:",
        "https://sip.cadpe.michoacan.gob.mx/CADPE/#/procedimientos",
        "CompraMich: licitaciones, invitaciones restringidas y concursos estatales del Comité de "
        "Adquisiciones del Poder Ejecutivo de Michoacán, con dependencia y objeto.",
        "No publica fechas (las convocatorias son escaneos y sus ligas caducan): con venta de "
        "bases abierta es abierta oficial y, si no, queda en evaluación. Las nacionales e "
        "internacionales (recursos federales) se descartan.",
        liga="Buscar en CompraMich",
        entidad="Michoacán",
        prefijo_comprador="mich",
    ),
    Fuente(
        "banxico",
        "Banxico",
        "autonomo",
        "bmx:",
        "https://www.banxico.org.mx/PortalProveedores/",
        "Licitaciones e invitaciones del Banco de México desde 2021 (adquisiciones, enajenaciones "
        "y obra), con el calendario de cada etapa.",
        "Banxico no publica en ComprasMX. Ganador y monto solo vienen en las actas en PDF y no se "
        "leen.",
        liga="Abrir el Portal de Proveedores de Banxico",
        prefijo_comprador="bmx",
        estatus_oficial=True,
    ),
    Fuente(
        "oaj",
        "Poder Judicial (OAJ)",
        "autonomo",
        "oaj:",
        "https://www.oaj.gob.mx/convocatoriasDGRMSG.htm",
        "Convocatorias del Órgano de Administración Judicial (antes Consejo de la Judicatura "
        "Federal), de Recursos Materiales e Inmuebles y Mantenimiento. También compra para la "
        "Suprema Corte y el Tribunal Electoral.",
        "No publica estatus: con acta de fallo se da por concluida y, si no, se estima por la "
        "fecha de publicación. El portal no responde a los servidores de la actualización diaria: "
        "puede quedarse con los datos de la última lectura buena.",
        liga="Ver la convocatoria del OAJ",
        prefijo_comprador="oaj",
        dias_vigencia=30,
    ),
    Fuente(
        "pjcdmx",
        "Poder Judicial de la CDMX",
        "autonomo",
        "pjcdmx:",
        "https://poderjudicialcdmx.gob.mx/licitaciones/",
        "Licitaciones públicas nacionales de la ronda vigente del Poder Judicial de la Ciudad "
        "de México, con número, objeto, fecha y convocatoria.",
        "Solo muestra la ronda vigente, sin actas ni estatus; la convocatoria es un escaneo. "
        "El estatus se estima con la fecha de la página (el último día de venta de bases).",
        liga="Ver la convocatoria",
        prefijo_comprador="pjcdmx",
        dias_vigencia=8,
    ),
    Fuente(
        "cndh",
        "CNDH",
        "autonomo",
        "cndh:",
        "https://appweb.cndh.org.mx/contrataciones/act_adqLicitacion.asp",
        "Licitaciones públicas e invitaciones de la Comisión Nacional de los Derechos Humanos "
        "desde 2025. La etapa sale de las actas; de lo vigente, junta, apertura y fallo "
        "programado salen de la convocatoria.",
        "No publica fecha de publicación; sin acta de fallo el estatus se estima. Ganador y "
        "monto solo vienen en el acta de fallo, que no se lee.",
        liga="Ver la convocatoria",
        prefijo_comprador="cndh",
        dias_vigencia=30,
    ),
    Fuente(
        "ine",
        "INE",
        "autonomo",
        "ine:",
        "https://www.ine.mx/compras-ine/licitaciones-contrataciones-presenciales/",
        "Licitaciones, invitaciones y adjudicaciones directas de obra del Instituto Nacional "
        "Electoral del año, de Oficinas Centrales y de las juntas locales y distritales. La "
        "etapa sale de las actas; de lo vigente, junta y apertura salen de la convocatoria.",
        "La fecha de cada acta es la de su publicación y solo los procedimientos recientes la "
        "traen. Sin ganador ni monto. Las enajenaciones no se leen.",
        liga="Ver la convocatoria",
        prefijo_comprador="ine",
        dias_vigencia=21,
    ),
    Fuente(
        "dof",
        "DOF",
        "dof",
        "dof:",
        "https://www.dof.gob.mx/",
        "Resúmenes de convocatoria de la sección de concursos del Diario Oficial: universidades, "
        "poderes, organismos autónomos, estados y municipios que no publican en ComprasMX (INE, "
        "Cámara de Diputados, UNAM, universidades estatales, entre otros).",
        "Solo licitaciones públicas (las invitaciones no se publican ahí). Se descarta lo que ya "
        "trae número de ComprasMX y lo de los portales que ya leemos. El texto del DOF a veces "
        "corta palabras; el estatus se estima por fechas.",
        liga="Ver el resumen en el DOF",
        prefijo_comprador="dof",
        dias_vigencia=30,
    ),
)

POR_CLAVE = {f.clave: f for f in FUENTES}
PORTALES = {f.clave: f for f in FUENTES if f.portal_propio}


def para_meta() -> dict[str, dict]:
    """Lo que el sitio necesita de cada fuente (sin los conteos, que agrega el build)."""
    out = {}
    for f in FUENTES:
        d = asdict(f)
        d.pop("clave")
        d.pop("id_prefijo")
        d.pop("prefijo_comprador")
        out[f.clave] = d
    return out
