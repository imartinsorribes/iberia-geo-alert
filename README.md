# Iberia Geo-Alert

Dashboard en tiempo real de eventos naturales (terremotos globales, incendios,
tormentas, volcanes, icebergs) con **análisis satelital on-demand** del
Normalised Burn Ratio sobre imágenes Sentinel-2 para cualquier foco activo
detectado en la Península Ibérica.

Agrega en un mismo feed 4 fuentes públicas distintas — USGS, NASA EONET, NASA
FIRMS y Sentinel Hub — y las sirve a través de una API FastAPI que alimenta un
frontend Leaflet interactivo. Los incendios detectados por FIRMS sobre Iberia
se pueden inspeccionar en detalle desde el propio mapa: un click dispara la
descarga de imagen Sentinel-2 y el cálculo NBR sobre la zona.

![Python](https://img.shields.io/badge/python-3.11+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.110+-009688?logo=fastapi&logoColor=white)
![Leaflet](https://img.shields.io/badge/Leaflet-1.9-199900?logo=leaflet&logoColor=white)
![Sentinel Hub](https://img.shields.io/badge/Sentinel%20Hub-OAuth-FFAE00)
![License](https://img.shields.io/badge/license-MIT-green)

## Motivación

Este proyecto nació como entrenamiento personal para practicar el ciclo
completo de un producto data-driven con datos abiertos: **backend con
FastAPI + integración de varias APIs públicas + frontend reactivo + un
componente "serio" de ciencia de datos** (análisis de imagen satelital
con NBR). Me interesaba tener un repo donde la capa técnica cubriera
end-to-end lo que pide una práctica en el sector: ingestión, modelado,
API, UI y análisis cuantitativo.

La mayoría de dashboards de desastres naturales se quedan en la fase
"fetch + marker": consultan una API, pintan un marcador, actualizan cada
X minutos. Útil como visualizador, pero poco más. En particular, para
incendios forestales la información cruda (latitud, longitud, *fire
radiative power*) no dice si la zona **ya ha ardido** o si hay
**vegetación sana** todavía — cosa que sí sabe responder una imagen
satelital reciente.

Por eso este proyecto combina ambas capas:

1. **Monitorización global**: una vista de pájaro sobre qué está pasando
   en el planeta ahora mismo. USGS para terremotos, NASA EONET para
   volcanes / tormentas / icebergs / incendios agregados.
2. **Deep-dive regional**: para los incendios detectados por NASA FIRMS
   en Iberia (mi zona de interés), un click dispara la descarga de
   imágenes Sentinel-2 de los últimos 30 días y el cálculo del NBR
   sobre la zona — con severidad clasificada y preview en base64.

El resultado es un dashboard que responde a **"qué está pasando"** y
simultáneamente a **"qué significa en el terreno"**, sin saltar de
herramienta.

## Arquitectura

```
                        ┌─────────────────────────────────────┐
                        │    FastAPI backend (backend/)       │
                        │                                     │
   USGS feed  ────▶     │  sources/usgs.py    (earthquakes)   │
   NASA EONET ────▶     │  sources/eonet.py   (global events) │
   NASA FIRMS ────▶     │  sources/firms.py   (Iberia fires)  │
   Sentinel   ────▶     │  sources/sentinel.py (NBR analysis) │
                        │                                     │
                        │  ┌────────────────────────────────┐ │
                        │  │ GET  /api/events               │ │
                        │  │ POST /api/analyze              │ │
                        │  │ GET  /health                   │ │
                        │  └────────────────────────────────┘ │
                        └───────────────┬─────────────────────┘
                                        │ JSON (Pydantic schemas)
                                        ▼
                        ┌─────────────────────────────────────┐
                        │    Leaflet frontend (frontend/)     │
                        │                                     │
                        │  • Mapa global oscuro (CartoDB)     │
                        │  • Capa de fallas tectónicas        │
                        │  • Markers con clustering           │
                        │  • Filtros por tipo y magnitud      │
                        │  • Modal Sentinel-2 (click FIRMS)   │
                        └─────────────────────────────────────┘
```

## Fuentes de datos

### USGS — Earthquakes (global)

Feed público de terremotos ≥ magnitud 2.5 en las últimas 24 horas. Sin
credenciales, sin cuota. Devuelve GeoJSON; se parsea a `Event` con tipo
`terremoto`.

### NASA EONET — Global natural events

Event tracker que agrega observaciones de satélites, voluntarios y
agencias. Filtramos a cuatro categorías:

| Categoría NASA | Tipo interno | Render |
|---|---|---|
| `wildfires`    | `incendio`   | Polígono o marcador, naranja |
| `severeStorms` | `tormenta`   | Marcador, azul |
| `seaIce`       | `iceberg`    | Marcador, cian |
| `volcanoes`    | `volcan`     | Marcador, amarillo |

EONET devuelve geometrías mixtas (`Point` y `Polygon`); el parser
normaliza ambas. Los polígonos mantienen el anillo exterior para
dibujarse como superficie en el mapa.

### NASA FIRMS — Near-real-time fire detection (Iberia)

Sensor VIIRS SNPP a 375 m de resolución, ventana de 5 días. Se consulta
limitando el bounding box a la Península Ibérica y se conservan solo las
detecciones de confianza nominal (`n`) o alta (`h`) — las de confianza
baja tienen demasiados falsos positivos por reflectancia de nubes o
superficies brillantes.

Cada detección lleva el **FRP** (*Fire Radiative Power*, en MW) como
magnitud. FIRMS es más fresco que EONET para incendios activos: EONET
agrega incidentes con varias horas de retraso, FIRMS baja a horas-desde-
la-detección-satelital. Por eso vale la pena mantener ambas fuentes
separadas — cubren ventanas temporales distintas.

### Sentinel Hub — NBR analysis on-demand

Cuando el usuario hace click en un foco FIRMS, se dispara una petición
a Sentinel Hub pidiendo bandas `B12` (SWIR), `B08` (NIR) y `B04` (Red)
sobre un recuadro de ~3 km alrededor del punto, en los últimos 30 días.

El backend:

1. Descarga la imagen en TIFF float 32-bit.
2. Calcula `NBR = (NIR − SWIR) / (NIR + SWIR)` píxel a píxel.
3. Promedia para obtener un score del terreno y lo clasifica:

   | Score             | Severidad            |
   |-------------------|----------------------|
   | `NBR < -0.1`      | Quemado severo       |
   | `NBR < 0.1`       | Quemado moderado     |
   | `NBR < 0.25`      | Quemado leve         |
   | `NBR ≥ 0.25`      | Vegetación sana      |

4. Normaliza la imagen a 8-bit, la serializa en PNG y la devuelve
   codificada en **base64** dentro del JSON — así el frontend la
   muestra sin un round-trip extra ni almacenamiento en disco.

Referencia: Key & Benson (2006), *Landscape Assessment: Ground measure
of severity, the Composite Burn Index (CBI)*.

## Decisiones técnicas destacadas

### Módulo por fuente, agregación en la capa HTTP

El backend tiene **una fuente = un módulo** con una única función
`fetch_*`. Cada módulo se ocupa de su API, maneja sus errores y devuelve
siempre `list[Event]` (o una respuesta Sentinel específica). El endpoint
`/api/events` orquesta las cuatro y devuelve el agregado. Ventajas:

- Añadir una quinta fuente (Copernicus, meteoalerta, lo que sea) es
  escribir un módulo y añadirlo al orquestador. Cero impacto en el resto
  del código.
- Una fuente caída no tumba las demás — se registra un warning y se
  devuelve lista vacía.
- Los tests mockean `requests.get` módulo a módulo, sin interferencias.

### Pydantic como contrato único

Todas las fuentes devuelven el mismo `Event`, así el frontend ignora de
dónde viene cada marcador. La homogeneización ocurre **en el parser**,
no en el cliente. Esto permite tener geometrías distintas (punto,
polígono) tratadas en el mismo pipeline.

### Imagen satelital como base64 en el JSON

En vez de devolver una URL a un archivo temporal, el endpoint de
análisis devuelve directamente un `data:image/png;base64,...`. Tres
ventajas:

- Cero almacenamiento en el servidor — el backend queda stateless.
- Cero problema de expiración o limpieza de archivos.
- El frontend sólo tiene que meter el string en un `<img src=...>`.

El coste es que el payload es ~200 KB por imagen. Aceptable para una
consulta que ya tarda segundos en ir a Sentinel Hub.

### Fuentes opcionales con degradación explícita

NASA FIRMS y Sentinel Hub requieren credenciales propias. Cuando faltan,
el backend **no falla**: se comporta como si esa fuente no existiera.
`/health` reporta qué fuentes están activas, así el frontend y los
operadores saben por qué no ven incendios FIRMS en el mapa.

### Frontend sin build step

HTML + Tailwind CDN + Leaflet CDN. Cero `npm install`, cero bundler,
cero versionado de `node_modules`. Abrir el HTML directamente ya
funciona (apuntando al backend local). Para un dashboard interno o
demostrativo es la opción pragmática — si mañana el scope crece, migrar
a un SPA real es directo porque la lógica está toda en un solo archivo.

## Stack

| Capa | Tecnología |
|---|---|
| Backend | Python 3.11+, FastAPI, Pydantic v2, uvicorn |
| Procesamiento | NumPy, Pillow, rasterio, sentinelhub-py |
| Frontend | Leaflet 1.9 + plugin MarkerCluster, Tailwind CSS (CDN), Font Awesome |
| Fuentes | USGS Earthquake Feed, NASA EONET v3, NASA FIRMS API, Sentinel Hub Processing API |
| Testing | pytest + httpx TestClient, mocks con `unittest.mock` |

## Puesta en marcha

### 1. Clonar e instalar dependencias

```bash
git clone https://github.com/imartinsorribes/iberia-geo-alert.git
cd iberia-geo-alert
python -m venv venv
source venv/bin/activate      # en Windows: venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Credenciales

Copia `.env.example` a `.env` y rellena:

```bash
cp .env.example .env
```

- **NASA FIRMS** (gratis, activación inmediata):
  https://firms.modaps.eosdis.nasa.gov/api/map_key/
- **Sentinel Hub** (trial gratuito):
  https://apps.sentinel-hub.com/dashboard/#/account/settings →
  Users → Create new client.

Si dejas las variables vacías, el backend arranca igualmente pero las
fuentes correspondientes quedan desactivadas. `/health` lo reporta.

### 3. Arrancar el backend

```bash
uvicorn backend.main:app --reload
```

Swagger interactivo en http://localhost:8000/docs.

### 4. Abrir el frontend

Basta con abrir `frontend/index.html` en el navegador. Apunta por
defecto a `http://localhost:8000` — edita la constante `API_BASE` al
principio del `<script>` si tu backend corre en otra URL.

## Tests

```bash
pytest
```

Los tests cubren el parser de cada fuente y el comportamiento de los
endpoints con mocks. No requieren credenciales ni conectividad con las
APIs reales.

## Limitaciones honestas

- **NASA FIRMS** tiene cuota limitada (consultar según el plan). La
  implementación actual no cachea; para tráfico alto convendría añadir
  caché Redis con TTL corto.
- **Sentinel Hub** pide 1-2 segundos por análisis y consume cuota por
  cada request. En producción habría que cachear por `(lat, lon, día)`.
- El backend es **stateless a propósito** (sin base de datos). Si más
  adelante interesa histórico o suscripciones por alerta, la siguiente
  iteración pide capa de persistencia.
- El frontend confía en que el usuario ejecuta el backend localmente.
  Para despliegue real (Vercel / Fly.io / EC2) habría que ajustar CORS
  y `API_BASE`.

## Posibles extensiones

Ideas sueltas pero viables con esta arquitectura:

- **Copernicus Atmosphere Monitoring Service (CAMS)** como quinta
  fuente, para superponer calidad del aire sobre incendios.
- **Integración WebSocket** para push en tiempo real en vez de polling
  cada 5 min.
- **Clasificador propio de severidad** entrenando sobre datos
  históricos etiquetados (mejora sobre la clasificación simple por
  umbrales NBR).
- **Dockerización completa + deploy** en Fly.io o Railway para que
  cualquiera pueda ver la versión en vivo sin montar entorno.

## Screenshots

### Vista global del monitor

Dashboard con los 6 000+ eventos activos que reportan las tres fuentes
combinadas: USGS (terremotos, clusters rojos) + NASA EONET (global) +
NASA FIRMS (focos de incendio en Iberia). El sidebar muestra los
filtros por categoría y magnitud.

![Global map view](assets/screenshot_global_map.png)

### Análisis satelital on-demand con Sentinel-2

Al hacer click en un foco FIRMS, el backend descarga la imagen
Sentinel-2 de los últimos 30 días sobre ese punto (bandas B12/B08/B04),
calcula el NBR píxel a píxel, devuelve la media junto con la
clasificación de severidad y adjunta el PNG en base64. El modal lo
renderiza sin que haga falta un round-trip adicional.

![Sentinel-2 NBR analysis](assets/screenshot_sentinel_analysis.png)

## Referencias

- Lopez et al. (2020). *Active Fire Detection from Landsat-8 Imagery
  Using Deep Multiple Kernel Learning*.
- Key, C. H., & Benson, N. C. (2006). *Landscape Assessment: Ground
  measure of severity, the Composite Burn Index*.
- USGS Earthquake Hazards Program. https://earthquake.usgs.gov/
- NASA EONET v3 docs. https://eonet.gsfc.nasa.gov/docs/v3
- NASA FIRMS API. https://firms.modaps.eosdis.nasa.gov/api/
- Sentinel Hub Processing API. https://docs.sentinel-hub.com/api/latest/

## Autor

**Iñaki Martín Sorribes** — Estudiante de Ciencia de Datos en la
Universitat de València y co-fundador de Iceberg Datum Analytics.
Portfolio: [github.com/imartinsorribes](https://github.com/imartinsorribes).

## Licencia

MIT — ver [`LICENSE`](LICENSE).
