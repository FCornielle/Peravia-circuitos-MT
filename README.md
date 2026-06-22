# Circuitos MT — Peravia · Idoneidad fotovoltaica

App de escritorio para explorar los circuitos de distribución de media tensión de
**EdeSur en la provincia de Peravia** (datos del portal CUED) y ayudar a decidir en
qué circuito conviene instalar una **planta fotovoltaica**.

Muestra un mapa interactivo (Leaflet) con:

- Un **marcador por circuito**, ubicado en el centroide de sus sectores (zona de
  influencia), coloreado por la métrica elegida (energía suministrada, % pérdida,
  % servicio o el *score* de idoneidad PV) y dimensionado por energía.
- Un **coroplético municipal** (Baní / Nizao) coloreado por la energía agregada.
- **Popups** con todos los datos del circuito (clientes, energías, % pérdida,
  % cobranza, % servicio, interrupciones) y una mini-tendencia de energía.
- Un **ranking de candidatos** para planta fotovoltaica (sidebar).

> **Score de idoneidad PV** = `0.5·energía + 0.3·%pérdida + 0.2·(brecha de servicio)`,
> todo normalizado entre circuitos. Más demanda + más pérdidas + peor servicio ⇒
> mejor candidato. Los pesos están en `scraper/build_dataset.py`.

## Limitaciones de los datos (importante)

- La fuente **no publica geometría**: la "zona de influencia" es solo texto (nombres
  de barrios/sectores). Las coordenadas se obtienen **geocodificando** esos nombres
  con Nominatim, así que los puntos son **aproximados**. Cada circuito muestra su
  confianza (sectores geocodificados / total); 35 de 37 quedaron ubicados.
- El coroplético es **municipal** (Baní, Nizao) porque OSM solo tiene esos dos
  polígonos para Peravia; no existen polígonos por sector.
- Cada circuito usa **su propio último mes con energía** (los rangos de datos varían
  mucho entre circuitos: algunos llegan a 2026, otros terminan años atrás). Los
  circuitos con datos viejos se marcan y pueden ocultarse con "solo datos recientes".
- 5 circuitos devuelven error 500 en el propio servidor de CUED y quedan sin datos.

## Requisitos

- Python 3.8+ (probado en 3.8).
- Conexión a internet (tiles de mapa de OpenStreetMap; y para regenerar datos).

## Instalación

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
```

## Uso

Ejecutar la app (usa los datos ya incluidos en `data/`):

```bash
python app/main.py
```

### Regenerar los datos (pipeline completo)

```bash
python scraper/scrape.py          # 1. descarga lista + detalle de cada circuito
python scraper/geocode.py         # 2. geocodifica sectores (Nominatim, ~1 req/s)
python scraper/build_dataset.py   # 3. arma data/circuits.json (mapa + score)
```

Para corregir ubicaciones mal geocodificadas, edita `data/overrides.json`:

```json
{ "el recodo": [18.27, -70.30] }
```

(la clave es el nombre del sector en minúsculas; el valor es `[lat, lon]`).

## Estructura

```
scraper/   common.py · scrape.py · geocode.py · build_dataset.py
data/      circuits.json (final) · *_raw/geo/cache · peravia_municipios.geojson
app/       main.py (PyWebView) · web/ (index.html · app.js · style.css · vendor/)
```

## Empaquetar a .exe (opcional)

```bash
pip install pyinstaller
pyinstaller --noconfirm --windowed --name CircuitosPeravia ^
  --add-data "app/web;app/web" --add-data "data;data" app/main.py
```

## Fuentes y licencias

- Datos: portal **CUED** (`circuitos.cued.gob.do`).
- Mapa base y geocodificación: **OpenStreetMap** / Nominatim (© colaboradores de OSM).
- Polígonos municipales derivados de límites administrativos de OSM.
