"""Etapa B - Geocoding de sectores.

Convierte los nombres de sectores de cada circuito en coordenadas usando
Nominatim (OpenStreetMap), restringido a la provincia de Peravia. Resultados
cacheados en data/geocode_cache.json; correcciones manuales en data/overrides.json.

El punto de cada circuito es el centroide de los sectores que se lograron
geocodificar, con un indicador de confianza (geocodificados / total).

Uso:  python scraper/geocode.py
"""
import time

import requests

from common import USER_AGENT, data_path, load_json, save_json

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"

# Bounding box aproximada de la provincia de Peravia (lon/lat).
# viewbox = left(lon_min), top(lat_max), right(lon_max), bottom(lat_min)
PERAVIA_VIEWBOX = "-70.75,18.65,-70.05,17.95"
PERAVIA_BBOX = {"lon_min": -70.75, "lon_max": -70.05, "lat_min": 17.95, "lat_max": 18.65}

CACHE_PATH = data_path("geocode_cache.json")
OVERRIDES_PATH = data_path("overrides.json")


def in_peravia(lat, lon):
    b = PERAVIA_BBOX
    return b["lat_min"] <= lat <= b["lat_max"] and b["lon_min"] <= lon <= b["lon_max"]


def geocode_sector(sector, cache, session):
    """Devuelve (lat, lon) o None. Usa cache; consulta Nominatim si hace falta."""
    key = sector.lower()
    if key in cache:
        v = cache[key]
        return tuple(v) if v else None

    query = "%s, Peravia, Dominican Republic" % sector
    params = {
        "q": query,
        "format": "json",
        "limit": 1,
        "countrycodes": "do",
        "viewbox": PERAVIA_VIEWBOX,
        "bounded": 1,
    }
    result = None
    try:
        resp = session.get(NOMINATIM_URL, params=params, timeout=30)
        resp.raise_for_status()
        rows = resp.json()
        if rows:
            lat = float(rows[0]["lat"])
            lon = float(rows[0]["lon"])
            if in_peravia(lat, lon):
                result = (lat, lon)
    except (requests.RequestException, ValueError, KeyError) as exc:
        print("    ! error geocodificando '%s': %s" % (sector, exc))

    cache[key] = list(result) if result else None
    time.sleep(1.1)  # poltica de uso de Nominatim: <= 1 req/seg
    return result


def centroid(points):
    n = len(points)
    return (sum(p[0] for p in points) / n, sum(p[1] for p in points) / n)


def main():
    raw = load_json(data_path("circuits_raw.json"))
    if not raw:
        raise SystemExit("Falta data/circuits_raw.json. Ejecuta scrape.py primero.")

    cache = load_json(CACHE_PATH, default={}) or {}
    overrides = load_json(OVERRIDES_PATH, default={}) or {}

    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})

    geo = {}
    for c in raw["circuitos"]:
        cid = c["id"]
        sectores = c.get("sectores", [])
        if not sectores:
            geo[cid] = {"lat": None, "lon": None, "sectores_total": 0,
                        "sectores_geo": 0, "puntos": []}
            continue

        print("%s: %d sectores" % (cid, len(sectores)))
        puntos = []
        for s in sectores:
            if s.lower() in overrides:
                pt = tuple(overrides[s.lower()])
            else:
                pt = geocode_sector(s, cache, session)
            if pt:
                puntos.append({"sector": s, "lat": pt[0], "lon": pt[1]})

        if puntos:
            clat, clon = centroid([(p["lat"], p["lon"]) for p in puntos])
        else:
            clat, clon = None, None

        geo[cid] = {
            "lat": clat,
            "lon": clon,
            "sectores_total": len(sectores),
            "sectores_geo": len(puntos),
            "puntos": puntos,
        }
        # guardar cache de forma incremental por si se interrumpe
        save_json(CACHE_PATH, cache)

    save_json(data_path("circuits_geo.json"), geo)

    total = len([c for c in raw["circuitos"] if c.get("sectores")])
    con_coord = len([g for g in geo.values() if g["lat"] is not None])
    print("\nOK -> circuits_geo.json")
    print("Circuitos con coordenada: %d / %d" % (con_coord, total))


if __name__ == "__main__":
    main()
