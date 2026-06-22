"""Etapa C - Construccion del dataset final que consume la app.

Une circuits_raw.json + circuits_geo.json + peravia_municipios.geojson, parsea
los valores numericos, elige el mes por defecto (ultimo mes completo), asigna
cada circuito a su municipio (point-in-polygon), agrega energia por municipio y
calcula un score de idoneidad para planta fotovoltaica.

Salida: data/circuits.json

Uso:  python scraper/build_dataset.py
"""
import json

from shapely.geometry import Point, shape

from common import data_path, load_json, save_json

# Pesos del score de idoneidad PV (documentados, ajustables).
# Mas demanda (energia) + mas perdidas + peor servicio => mejor candidato.
W_ENERGIA = 0.5
W_PERDIDA = 0.3
W_SERVICIO = 0.2

# Metricas numericas (clave -> es_porcentaje)
NUMERIC_METRICS = {
    "clientes": False,
    "pct_cobranza": True,
    "pct_perdida": True,
    "energia_suministrada": False,
    "energia_facturada": False,
    "energia_cobrada": False,
    "pct_servicio": True,
    "pct_sin_servicio": True,
    "interrupcion_programada": False,
}


MES_ABREV = {
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
    "jul": 7, "ago": 8, "sep": 9, "oct": 10, "nov": 11, "dic": 12,
}


def parse_mes(mes):
    """'May26' -> (2026, 5). Devuelve None si no parsea."""
    if not mes or len(mes) < 5:
        return None
    m = MES_ABREV.get(mes[:3].lower())
    try:
        yy = int(mes[3:])
    except ValueError:
        return None
    if m is None:
        return None
    return (2000 + yy, m)


def to_num(s):
    if s is None:
        return None
    s = str(s).replace("%", "").replace(",", "").strip()
    if s == "" or s == "-":
        return None
    try:
        return float(s)
    except ValueError:
        return None


def build_serie(raw):
    """Devuelve (meses, serie_por_mes) para un circuito."""
    meses = raw.get("meses", [])
    metricas = raw.get("metricas", {})
    serie = {}
    for i, mes in enumerate(meses):
        registro = {"clasificacion": _at(metricas.get("clasificacion"), i)}
        for key in NUMERIC_METRICS:
            registro[key] = to_num(_at(metricas.get(key), i))
        # Demanda promedio (potencia media) = energia / horas del mes.
        # GWh / h = GW -> *1000 = MW.
        e = registro.get("energia_suministrada")
        h = horas_del_mes(mes)
        registro["demanda_mw"] = round(e * 1000.0 / h, 3) if (e and h) else None
        serie[mes] = registro
    return meses, serie


def horas_del_mes(mes):
    """Horas reales del mes (dias * 24), respetando anios bisiestos."""
    pm = parse_mes(mes)
    if not pm:
        return None
    import calendar
    return calendar.monthrange(pm[0], pm[1])[1] * 24


def _at(lst, i):
    if lst and i < len(lst):
        return lst[i]
    return None


def default_month(meses, serie):
    """Mes de referencia: el mas reciente con energia suministrada > 0.

    La energia es lo que colorea el mapa y alimenta el score, asi que el mes mas
    reciente (a menudo incompleto: energia 0) no sirve. Fallback a clientes>0.
    """
    for mes in meses:  # meses[0] = mas reciente
        if (serie.get(mes, {}).get("energia_suministrada") or 0) > 0:
            return mes
    for mes in meses:
        if (serie.get(mes, {}).get("clientes") or 0) > 0:
            return mes
    return meses[0] if meses else None


def load_municipios():
    fc = load_json(data_path("peravia_municipios.geojson"))
    polys = []
    if fc:
        for f in fc["features"]:
            polys.append((f["properties"].get("shapeName", "?"), shape(f["geometry"])))
    return polys


def municipio_de(lat, lon, polys):
    if lat is None or lon is None:
        return None
    pt = Point(lon, lat)
    for name, geom in polys:
        if geom.contains(pt):
            return name
    # si no cae dentro de ningun poligono, asignar al mas cercano
    if polys:
        return min(polys, key=lambda ng: ng[1].distance(pt))[0]
    return None


def normalize(values):
    vals = [v for v in values if v is not None]
    if not vals:
        return lambda x: 0.0
    lo, hi = min(vals), max(vals)
    if hi == lo:
        return lambda x: 0.0 if x is None else 0.5
    return lambda x: 0.0 if x is None else (x - lo) / (hi - lo)


def main():
    raw = load_json(data_path("circuits_raw.json"))
    geo = load_json(data_path("circuits_geo.json")) or {}
    polys = load_municipios()
    if not raw:
        raise SystemExit("Falta circuits_raw.json. Ejecuta scrape.py.")

    # Mes "ahora" para medir antiguedad de los datos (junio 2026).
    AHORA = (2026, 6)
    RECIENTE_MESES = 18  # datos de los ultimos 18 meses se consideran vigentes

    circuitos = []
    for c in raw["circuitos"]:
        meses, serie = build_serie(c)
        dmes = default_month(meses, serie)
        pm = parse_mes(dmes) if dmes else None
        anio = pm[0] if pm else None
        if pm:
            antiguedad = (AHORA[0] - pm[0]) * 12 + (AHORA[1] - pm[1])
        else:
            antiguedad = None
        reciente = antiguedad is not None and antiguedad <= RECIENTE_MESES

        g = geo.get(c["id"], {})
        lat, lon = g.get("lat"), g.get("lon")
        muni = municipio_de(lat, lon, polys)
        circuitos.append({
            "id": c["id"],
            "tipo": c.get("tipo", ""),
            "distribuidora": c.get("distribuidora", "EdeSur"),
            "provincia": c.get("provincia", "Peravia"),
            "error": c.get("error"),
            "lat": lat,
            "lon": lon,
            "municipio": muni,
            "sectores": c.get("sectores", []),
            "sectores_texto": c.get("sectores_texto", ""),
            "confianza": {
                "geocodificados": g.get("sectores_geo", 0),
                "total": g.get("sectores_total", len(c.get("sectores", []))),
            },
            "default_mes": dmes,
            "ref_anio": anio,
            "antiguedad_meses": antiguedad,
            "reciente": reciente,
            "meses": meses,
            "serie": serie,
        })

    # --- Score PV (usando el mes por defecto de cada circuito) ---
    def dval(c, key):
        return c["serie"].get(c["default_mes"], {}).get(key)

    norm_e = normalize([dval(c, "energia_suministrada") for c in circuitos])
    norm_p = normalize([dval(c, "pct_perdida") for c in circuitos])
    # brecha de servicio = 100 - %servicio
    brechas = []
    for c in circuitos:
        sv = dval(c, "pct_servicio")
        brechas.append(None if sv is None else 100 - sv)
    norm_s = normalize(brechas)

    for c, brecha in zip(circuitos, brechas):
        e = norm_e(dval(c, "energia_suministrada"))
        p = norm_p(dval(c, "pct_perdida"))
        s = norm_s(brecha)
        if c["lat"] is None:
            c["score_pv"] = None
        else:
            c["score_pv"] = round(
                100 * (W_ENERGIA * e + W_PERDIDA * p + W_SERVICIO * s), 1
            )

    # --- Agregacion de energia por municipio (mes por defecto) ---
    agg = {}
    for c in circuitos:
        m = c["municipio"]
        if not m:
            continue
        e = dval(c, "energia_suministrada") or 0
        info = agg.setdefault(m, {"energia": 0.0, "circuitos": 0, "clientes": 0})
        info["energia"] += e
        info["circuitos"] += 1
        info["clientes"] += dval(c, "clientes") or 0

    municipios = [
        {"nombre": k, "energia_suministrada": round(v["energia"], 3),
         "circuitos": v["circuitos"], "clientes": int(v["clientes"])}
        for k, v in agg.items()
    ]

    out = {
        "provincia": "Peravia",
        "distribuidora": "EdeSur",
        "generado": "junio 2026",
        "pesos_score": {"energia": W_ENERGIA, "perdida": W_PERDIDA, "servicio": W_SERVICIO},
        "municipios": municipios,
        "circuitos": circuitos,
    }
    save_json(data_path("circuits.json"), out)

    con_coord = len([c for c in circuitos if c["lat"] is not None])
    recientes = len([c for c in circuitos if c["reciente"]])
    print("OK -> circuits.json")
    print("  circuitos: %d (con coordenada: %d, con datos recientes: %d)"
          % (len(circuitos), con_coord, recientes))
    print("  municipios agregados: %s" % ", ".join(
        "%s(%.2f GWh, %d circ)" % (m["nombre"], m["energia_suministrada"], m["circuitos"])
        for m in municipios))
    top = sorted([c for c in circuitos if c["score_pv"] is not None],
                 key=lambda c: c["score_pv"], reverse=True)[:5]
    print("  Top 5 score PV: %s" % ", ".join("%s=%.1f" % (c["id"], c["score_pv"]) for c in top))


if __name__ == "__main__":
    main()
