# Circuitos MT — Peravia · Idoneidad fotovoltaica

Aplicación de escritorio para explorar los **circuitos de distribución de media tensión
de EdeSur en la provincia de Peravia** (datos del portal CUED) sobre un **mapa
interactivo**, pensada para ayudar a decidir en qué circuito conviene instalar una
**planta fotovoltaica**.

El proyecto incluye dos partes:

1. Un **pipeline de datos** (Python) que descarga, geocodifica y consolida la
   información pública de cada circuito en `data/circuits.json`.
2. Una **app de escritorio** (PyWebView + Leaflet) que visualiza esos datos.

---

## Características

- **Un marcador por circuito**, ubicado en el centroide de su zona de influencia,
  coloreado por la métrica elegida y dimensionado por la energía suministrada.
- **Coroplético municipal** (Baní / Nizao) coloreado por la energía agregada.
- **Popups** con la ficha completa del circuito y una mini-tendencia de energía.
- **Ranking de candidatos** para planta fotovoltaica, ordenado por un *score* de
  idoneidad. Clic en un candidato → vuela al circuito y abre su ficha.
- **Filtros**: métrica de color, “solo circuitos con datos recientes” y búsqueda
  por código de circuito.

### Métricas disponibles

| Métrica | Descripción |
|---|---|
| Energía suministrada (GWh) | Energía entregada en el mes de referencia. |
| **Demanda promedio (MW)** | Potencia media = energía del mes ÷ horas reales del mes. |
| % Pérdida | Pérdidas de energía del circuito. |
| % Servicio | Disponibilidad del servicio. |
| Score de idoneidad PV | Indicador compuesto (ver abajo). |

### Score de idoneidad PV

```
score = 0.5 · energía  +  0.3 · %pérdida  +  0.2 · (brecha de servicio)
```

Todos los términos se normalizan entre los circuitos. La lógica: **más demanda + más
pérdidas + peor servicio ⇒ mejor candidato** para una planta fotovoltaica. Los pesos
son ajustables en [`scraper/build_dataset.py`](scraper/build_dataset.py).

---

## Limitaciones de los datos (importante)

- La fuente **no publica geometría**: la “zona de influencia” es solo texto (nombres
  de barrios/sectores). Las coordenadas se obtienen **geocodificando** esos nombres
  con Nominatim, por lo que los puntos son **aproximados**. Cada circuito indica su
  nivel de confianza (sectores geocodificados / total); 35 de 37 quedaron ubicados.
- El coroplético es **municipal** (Baní, Nizao) porque OpenStreetMap solo dispone de
  esos dos polígonos para Peravia; no existen polígonos por sector.
- Cada circuito usa **su propio último mes con energía**: los rangos de datos varían
  mucho entre circuitos (unos llegan a 2026, otros terminan años atrás, probablemente
  por renombrado o baja). Los circuitos con datos antiguos se marcan y pueden
  ocultarse con el filtro “solo datos recientes”.
- 5 circuitos devuelven error 500 en el propio servidor de CUED y quedan sin datos.

---

## Requisitos

- **Python 3.8+** (probado en 3.8).
- **Conexión a internet** (mapas base de OpenStreetMap y, para regenerar datos,
  acceso a CUED y Nominatim).

## Instalación

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows  (en Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
```

## Uso

La app funciona con los datos ya incluidos en `data/`:

```bash
python app/main.py
```

### Regenerar los datos (pipeline completo)

```bash
python scraper/scrape.py          # 1. descarga lista + detalle de cada circuito
python scraper/geocode.py         # 2. geocodifica sectores (Nominatim, ~1 req/s)
python scraper/build_dataset.py   # 3. arma data/circuits.json (mapa + score)
```

Para corregir ubicaciones mal geocodificadas, edita `data/overrides.json`
(la clave es el nombre del sector en minúsculas; el valor es `[lat, lon]`):

```json
{ "el recodo": [18.27, -70.30] }
```

---

## Estructura del proyecto

```
scraper/
  common.py          utilidades HTTP y rutas
  scrape.py          descarga listado + detalle de cada circuito
  geocode.py         geocodifica sectores (Nominatim) con caché y overrides
  build_dataset.py   consolida, calcula demanda y score, asigna municipio
data/
  circuits.json            dataset final que consume la app
  circuits_raw.json        datos crudos del scraping
  circuits_geo.json        coordenadas y confianza por circuito
  geocode_cache.json       caché de geocodificación
  overrides.json           correcciones manuales de coordenadas
  peravia_municipios.geojson  polígonos de Baní y Nizao
app/
  main.py            ventana de escritorio (PyWebView)
  web/               index.html · app.js · style.css · vendor/ (Leaflet)
```

## Empaquetar a .exe (opcional)

```bash
pip install pyinstaller
pyinstaller --noconfirm --windowed --name CircuitosPeravia ^
  --add-data "app/web;app/web" --add-data "data;data" app/main.py
```

---

## Fuentes y licencias

- **Datos de circuitos**: portal CUED — <https://circuitos.cued.gob.do>
- **Mapa base y geocodificación**: © colaboradores de OpenStreetMap / Nominatim.
- **Polígonos municipales**: derivados de límites administrativos de OpenStreetMap.

Este proyecto es para análisis y uso institucional. Verifica siempre los datos contra
la fuente oficial antes de tomar decisiones de inversión.
