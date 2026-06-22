"""Etapa A - Scraper.

Recorre el listado de circuitos de Peravia / EdeSur y el detalle de cada uno,
y guarda data/circuits_raw.json.

Uso:  python scraper/scrape.py
"""
import re
import sys
import unicodedata

from bs4 import BeautifulSoup

from common import (
    BASE_URL,
    data_path,
    make_session,
    polite_get,
    save_json,
)

# EdeSur = 2, Peravia = 20 (parmetros del portal CUED)
DISTRIBUIDORA = "2"
PROVINCIA = "20"

# Metricas de la tabla de "Informacion General".
# La clave es la forma NORMALIZADA del nombre (sin acentos, solo alfanumerico),
# para que el match no dependa de acentos en el codigo o en la web.
METRIC_KEYS = {
    "clasificacion": "clasificacion",
    "clientes": "clientes",
    "nivelcobranza": "pct_cobranza",
    "nivelperdida": "pct_perdida",
    "energiasuministradagwh": "energia_suministrada",
    "energiafacturadagwh": "energia_facturada",
    "energiacobradagwh": "energia_cobrada",
    "servicio": "pct_servicio",
    "sinservicio": "pct_sin_servicio",
    "interrupcionprogramadahrs": "interrupcion_programada",
}
MES_KEY = "mesano"


def _clean(text):
    return re.sub(r"\s+", " ", (text or "")).strip()


def _normalize(text):
    """Minusculas, sin acentos, solo letras y digitos (para comparar nombres)."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]", "", text.lower())


def get_circuit_list(session):
    """Devuelve [{'id':..., 'tipo':...}] recorriendo todas las pginas."""
    circuits = []
    seen = set()
    page = 1
    total_pages = None
    while True:
        print("Listado pgina %d..." % page)
        resp = polite_get(
            session,
            BASE_URL + "/Circuitos",
            params={
                "distribuidoraSearch": DISTRIBUIDORA,
                "provinciaSearch": PROVINCIA,
                "page": page,
            },
        )
        soup = BeautifulSoup(resp.text, "lxml")

        if total_pages is None:
            m = re.search(r"gina\s+\d+\s+de\s+(\d+)", soup.get_text())
            total_pages = int(m.group(1)) if m else 1
            print("  total de pginas: %d" % total_pages)

        for row in soup.select("tr"):
            link = row.find("a", href=re.compile(r"ID_Circuito="))
            if not link:
                continue
            cid = re.search(r"ID_Circuito=([^&\"]+)", link["href"]).group(1)
            if cid in seen:
                continue
            cells = row.find_all("td")
            # columnas: #, Distribuidora, Provincia, Circuito, Tipo, Ver Zonas
            tipo = _clean(cells[4].get_text()) if len(cells) >= 5 else ""
            seen.add(cid)
            circuits.append({"id": cid, "tipo": tipo})

        if page >= total_pages:
            break
        page += 1

    print("Total circuitos encontrados: %d" % len(circuits))
    return circuits


def parse_detail(html):
    """Extrae cabecera, serie mensual por mtrica y zona de influencia."""
    soup = BeautifulSoup(html, "lxml")
    result = {"meses": [], "metricas": {}, "sectores_texto": "", "sectores": []}

    # --- Tabla de informacin general (fila por mtrica) ---
    table = soup.select_one("#informacionGeneral table") or soup.find("table")
    if table:
        for tr in table.select("tr"):
            header = tr.find("th")
            if not header:
                continue
            name = _normalize(header.get_text())
            values = [_clean(td.get_text()) for td in tr.find_all("td")]
            if name == MES_KEY:
                result["meses"] = values
            elif name in METRIC_KEYS:
                result["metricas"][METRIC_KEYS[name]] = values

    # --- Zona de influencia (texto libre) ---
    zona = soup.select_one("#ZonaInfluencia .content-card")
    if zona:
        texto = _clean(zona.get_text())
        result["sectores_texto"] = texto
        result["sectores"] = split_sectores(texto)

    return result


def split_sectores(texto):
    """Convierte el texto de zona de influencia en una lista de sectores limpios."""
    if not texto:
        return []
    # quitar conector final " y "
    texto = re.sub(r"\s+y\s+", ", ", texto)
    partes = [p.strip(" .") for p in texto.split(",")]
    limpio = []
    for p in partes:
        if not p:
            continue
        # quitar parntesis: "(Parcial)", "(parcial)"
        p = re.sub(r"\([^)]*\)", "", p).strip()
        # quitar prefijos comunes
        p = re.sub(
            r"^(Sector|Bo\.|Barrio|Res\.|Residencial|Urb\.|Urbanizaci.n|Calles?|Clientes?|Finquita|Fundaci.n de)\s+",
            "",
            p,
            flags=re.IGNORECASE,
        ).strip()
        if p and len(p) > 1:
            limpio.append(p)
    # de-duplicar conservando orden
    out, vistos = [], set()
    for p in limpio:
        k = p.lower()
        if k not in vistos:
            vistos.add(k)
            out.append(p)
    return out


def main():
    session = make_session()
    circuits = get_circuit_list(session)
    if not circuits:
        print("ERROR: no se encontraron circuitos. Revisa parmetros/conexin.")
        sys.exit(1)

    detailed = []
    fallidos = []
    for i, c in enumerate(circuits, 1):
        print("[%d/%d] detalle %s..." % (i, len(circuits), c["id"]))
        try:
            resp = polite_get(
                session,
                BASE_URL + "/Circuitos/Details",
                params={"ID_Circuito": c["id"]},
            )
            detail = parse_detail(resp.text)
            detail["error"] = None
        except RuntimeError as exc:
            print("  ! omitiendo %s (error del servidor): %s" % (c["id"], exc))
            fallidos.append(c["id"])
            detail = {
                "meses": [],
                "metricas": {},
                "sectores_texto": "",
                "sectores": [],
                "error": str(exc),
            }
        detail["id"] = c["id"]
        detail["tipo"] = c["tipo"]
        detail["distribuidora"] = "EdeSur"
        detail["provincia"] = "Peravia"
        detailed.append(detail)

    out_path = data_path("circuits_raw.json")
    save_json(out_path, {"circuitos": detailed, "fallidos": fallidos})
    print("OK -> %s (%d circuitos, %d con error)" % (out_path, len(detailed), len(fallidos)))
    if fallidos:
        print("Circuitos con error de servidor (sin datos): %s" % ", ".join(fallidos))


if __name__ == "__main__":
    main()
