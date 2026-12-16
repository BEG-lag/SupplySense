<p align="center">
  <a href="https://pivotek.mx"><img src="assets/pivotek-logo.svg" alt="PIVOTEK" width="200"></a>
</p>

# SupplySense

<p><a href="README.md">English</a> · <b>Español</b></p>

**Licitaciones del gobierno de México, con lo que ya se pagó por lo mismo.** Cada día
SupplySense lee todas las convocatorias abiertas del gobierno federal en ComprasMX, más CFE y
PEMEX, y las cruza con más de 300 mil adjudicaciones: quién ganó, a qué precio y para qué
comprador. Energía y O&G es su vertical destacada. Cada registro liga a su fuente oficial.

**Sitio:** [beg-lag.github.io/SupplySense](https://beg-lag.github.io/SupplySense/) ·
**Feed:** [`feed.xml`](https://beg-lag.github.io/SupplySense/data/feed.xml) ·
**Fuentes:** [`docs/fuentes.md`](docs/fuentes.md)

## Contenido

| # | Sección | Estatus |
|---|---|---|
| 1 | [Qué hace](#1-qué-hace) | VERDE |
| 2 | [Fuentes](#2-fuentes) | VERDE (compras estatales con recursos propios: AMARILLO) |
| 3 | [Cómo funciona](#3-cómo-funciona) | VERDE |
| 4 | [Decisiones de datos y privacidad](#4-decisiones-de-datos-y-privacidad) | VERDE |
| 5 | [Correr en local](#5-correr-en-local) | VERDE |
| 6 | [Límites](#6-límites) | AMARILLO |
| 7 | [Licencia y aviso](#7-licencia-y-aviso) | VERDE |

## 1. Qué hace

- **Buscar convocatorias abiertas** por lo que vendes, con filtros por sector, fuente,
  comprador, estado, categoría y estatus. Los filtros viven en la URL, así que una búsqueda se comparte.
- **Ver el detalle** de cada procedimiento: fechas de junta, apertura y fallo, comprador, liga a
  la fuente y, lo propio de SupplySense, **cuánto se ha pagado en su categoría** y **qué
  procedimientos parecidos ya se adjudicaron, a quién y por cuánto**.
- **Precios por categoría** (35, en tres grupos: energía y O&G, salud y general): percentiles
  (P5 a P95) de más de 300 mil adjudicaciones, serie anual,
  concentración del mercado (HHI) y un comparador para ubicar un monto. No calcula
  "probabilidad de ganar".
- **Ganadores, empresas y compradores**: adjudicaciones recientes, historial de cada empresa y a
  quién le compra cada dependencia.
- **Búsqueda por giro y por significado**: "patrullas" también encuentra las convocatorias de
  vehículos (mismas reglas de clasificación del build y una lista de sinónimos), y las parecidas
  por significado salen de vectores de palabras entrenados con los títulos de unas 530 mil
  compras públicas. El modelo es un archivo del propio sitio y todo se calcula en el navegador.
- **Marco legal y calendario** en cada procedimiento: la ley aplicable que reporta la fuente (y el
  régimen propio de CFE y PEMEX, ligado a [leyes-mx](https://github.com/BEG-lag/leyes-mx)), qué
  significa el tipo de procedimiento y las fechas de junta, apertura y fallo. No es opinión legal.
- **Páginas por estado y por giro**, con título propio para compartirlas.
- **Búsquedas guardadas y seguimiento** de empresas, compradores y licitaciones, solo en el
  navegador: sin cuenta, sin correos y sin notificaciones; al volver ves qué cambió.

## 2. Fuentes

| Fuente | Semáforo | Qué aporta |
|---|---|---|
| CFE, Micrositio de Concursos | VERDE | Unos 115 mil procedimientos desde 2015 con estatus, ganador y monto; de los vigentes, fechas de apertura y fallo |
| PEMEX, concursos abiertos | VERDE | Unos 12 mil avisos por segmento; PEMEX no publica fecha límite, monto ni ganador |
| ComprasMX, datos abiertos | VERDE | Todos los expedientes (unos 180 mil) y contratos (unos 220 mil) desde 2025 del gobierno federal y de estados y municipios con dinero federal, más el histórico de CompraNet 2023 y 2024 (unos 200 mil procedimientos con 312 mil contratos) |
| Tipo de cambio FIX | VERDE | Del repo [indicadores-mx](https://github.com/BEG-lag/indicadores-mx), para contratos en dólares |
| Jalisco, compras estatales | VERDE | Convocatorias del portal de la Secretaría de Administración, con calendario de junta, apertura y fallo |
| CDMX, Concurso Digital | VERDE | Convocatorias de dependencias locales, con fechas; estatus estimado por fechas |
| Campeche, SAFIN | AMARILLO | Licitaciones estatales leídas del PDF de cada convocatoria; faltan salud, obra pública y municipios |
| Guanajuato, portal de transparencia | VERDE | Licitaciones estatales desde 2021; fechas de la convocatoria en PDF (aun dentro de un ZIP, bajando solo ese archivo por rangos) |
| Nuevo León, subastas inversas | VERDE | Precio base, ganador, mejor oferta y participantes de cada subasta desde 2016 |
| Banco de México | VERDE | Licitaciones e invitaciones desde 2021 con la fecha de cada etapa |
| Poder Judicial (OAJ) | VERDE | Convocatorias de Recursos Materiales e Inmuebles; compra también para la Suprema Corte |
| DOF, convocatorias | AMARILLO | Resúmenes de licitaciones públicas de quien no publica en ComprasMX (universidades, INE, Diputados, estados, municipios) |
| Tabasco, Compranet 3.0 | AMARILLO | Estatus oficial, convocatoria en PDF (OCR) y contratos con proveedor e importe |
| Estado de México, COMPRAMEX | AMARILLO | Sector central con estatus oficial; organismos y municipios solo cuando la fila trae el objeto. Unas 24 peticiones al día: el portal bloquea por volumen |
| Chihuahua, Puebla, Oaxaca, Durango, Zacatecas, Colima, Baja California Sur, Baja California, Yucatán | VERDE | Portales estatales de compras; Chihuahua trae contratos con proveedor y monto |
| Sonora, CompraNet Sonora | VERDE | Licitaciones y adjudicaciones directas estatales y municipales desde abril de 2024, con estatus oficial; ganador y monto solo en actas escaneadas |
| Michoacán | AMARILLO | Lista con dependencia y objeto; sin fechas (PDF escaneados) |
| Sinaloa, CompraNet Sinaloa | AMARILLO | Unas 78 dependencias estatales, ayuntamientos y juntas de agua desde 2012; la etapa sale de las actas publicadas |
| Hidalgo, obra pública (SIPDUS) | VERDE | Obra pública estatal desde 2018 con objeto, venta de bases y actas |
| Hidalgo, Oficialía Mayor (SIOM) | VERDE | Unas mil licitaciones al año con actas; objeto, área que pide la compra y fechas de la convocatoria en PDF |
| Morelos, compras de Administración y Finanzas | AMARILLO | Licitaciones, invitaciones y adjudicaciones directas estatales del año; fechas solo en PDF escaneados |
| Chiapas, Oficialía Mayor y SEINFRA | AMARILLO | Licitaciones públicas y restringidas desde 2021 (solo partida presupuestal) y obra pública con objeto y fechas |
| San Luis Potosí, Periódico Oficial | AMARILLO | Convocatorias estatales y municipales desde 2024; el objeto sale del PDF cuando tiene texto |
| Zapopan, Portal de Proveedores | VERDE | Licitaciones municipales activas y su histórico desde 2017 (unas 8 mil), con fechas y bases; la descripción es la partida del gasto |
| SEAPAL Vallarta | VERDE | Licitaciones del organismo de agua de Puerto Vallarta, activas y vencidas desde 2020, con convocatoria |
| San Pedro Garza García, Tlajomulco, Puebla, Tijuana, León y Saltillo | VERDE / AMARILLO | Portales de licitaciones de seis municipios grandes, desde 2025 o 2026; las fechas salen de las bases o convocatorias cuando traen texto |
| CESPT Tijuana | AMARILLO | Licitaciones e invitaciones propias del organismo de agua de Tijuana desde 2025, con actas |
| Poder Judicial de la CDMX, CNDH e INE | AMARILLO | Licitaciones en sus propios sitios; de lo vigente, junta y apertura salen de la convocatoria cuando trae texto |
| Aguascalientes, Nayarit, Tlaxcala, Querétaro, Coahuila, Tamaulipas, Veracruz, Guerrero y Quintana Roo | AMARILLO | Portales de compras o, donde el portal está bloqueado, el Periódico o la Gaceta Oficial del estado; Quintana Roo solo trae hasta 2024 y Tlaxcala solo al Poder Judicial |
| TEPJF | ROJO | CAPTCHA anti-robots (no se salta); lo que publica en el DOF sí aparece |

El detalle de cada endpoint, formato y rareza está en [`docs/fuentes.md`](docs/fuentes.md).

## 3. Cómo funciona

```
GitHub Actions (06:30, 12:30 y 18:30 CDMX; corre una vez cada 5 horas como máximo)
  → supplysense update   lee CFE, PEMEX, ComprasMX y FIX, cada fuente aislada
  → data/*.jsonl         CFE y PEMEX por mes, versionados en git
  → data/vistos/*.tsv    ComprasMX: solo cuándo se vio cada registro (sus archivos van en caché)
  → supplysense build    reglas, estados unificados, DuckDB para percentiles
  → web/public/data      JSON para el sitio y feeds Atom
  → Vite + React         sitio estático en GitHub Pages
```

- **Sin servidor ni base de datos en línea.** El sitio es estático: no hay login, API ni llaves
  que proteger.
- **Fuentes aisladas y con freno.** Si una fuente falla se conserva lo último bueno; si trae menos
  del 70% de lo que había, se rechaza. Las fuentes caídas se ven en la página
  de Fuentes; no marcan la corrida como fallida.
- **Reglas legibles.** Compradores del sector, palabras de contexto, categorías, estatus y
  correcciones manuales viven en [`reglas/`](reglas/) como CSV. Cambiar una regla no exige volver
  a descargar nada: se aplica en `build`.
- **Pruebas.** `pytest` para fuentes (con fixtures), normalización, reglas, almacén, build y el
  dataset real; `vitest` para fechas, búsqueda y percentiles del sitio. CI con `ruff`.

```
src/supplysense/   cli, pipeline, store, http, text, dates, rules, build, feeds, sources/
reglas/            compradores_energia, alcance_palabras, categorias, estatus, correcciones
data/              procedimientos/AAAA/AAAA-MM.jsonl, contratos/…, estado_fuentes.json
web/               React 19 + Vite + Tailwind 4, marca PIVOTEK (Inter, JetBrains Mono, Cormorant Garamond)
tests/             pytest
```

## 4. Decisiones de datos y privacidad

- **Ganadores**: son públicos por ley y se muestran como los publica la fuente.
- **RFC**: solo se publica el de personas morales. El de personas físicas incluye su fecha de
  nacimiento y no se guarda; los RFC genéricos de extranjeros no se usan como clave.
- **Servidores públicos**: no se guardan el nombre ni el correo del operador de cada anuncio
  (ComprasMX) ni el contacto de PEMEX.
- **Estatus estimados** van marcados con asterisco: PEMEX se trata como abierto 30 días desde su
  publicación, y una convocatoria "vigente" cuya apertura ya pasó se muestra en evaluación.
- **Montos atípicos** (arriba del P99 de su categoría o debajo de $10,000) se excluyen de los
  precios. Los contratos en dólares se convierten con el FIX del día de firma.

## 5. Correr en local

```bash
uv sync
uv run supplysense update          # lee las fuentes (unos 2 minutos)
uv run supplysense build           # genera web/public/data
cd web && npm install && npm run dev
```

Pruebas: `uv run pytest`, `uv run ruff check .`, `cd web && npm test`.

## 6. Límites

- La clasificación por categoría es por palabras clave: orienta, no es infalible.
- Un monto de CFE es por procedimiento y puede cubrir varias partidas o ganadores.
- ComprasMX cubre desde 2025 y CompraNet 2023 y 2024 (de esos dos años solo quedan los contratos, así que no aparecen las licitaciones desiertas o canceladas); el histórico más largo de precios es el de CFE (desde 2015).
- El build lee unos 530 mil registros: tarda unos 4 minutos y usa unos 3.5 GB de memoria.
- [SUPUESTO] Los 30 días de "abierto" de PEMEX son una estimación; confirma fechas en SISCeP.

## 7. Licencia y aviso

Código bajo licencia [MIT](LICENSE). Los datos son información pública de CFE, PEMEX y la
Secretaría Anticorrupción y Buen Gobierno (ComprasMX); se citan con su fuente.

Este proyecto no constituye opinión legal ni asesoría fiscal. Antes de participar en un
procedimiento, valida bases, fechas y requisitos en la fuente oficial.

Hecho por [Benjamín Esponda García](https://pivotek.mx).
