"""App de escritorio - Mapa interactivo de circuitos de Peravia (siting PV).

Abre una ventana nativa (PyWebView) con un mapa Leaflet. Los datos se cargan
desde data/circuits.json y data/peravia_municipios.geojson a traves de la API
de Python expuesta al frontend (window.pywebview.api.get_data()).

Uso:  python app/main.py
"""
import json
import os

import webview

APP_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(APP_DIR)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
INDEX = os.path.join(APP_DIR, "web", "index.html")


class Api:
    def get_data(self):
        with open(os.path.join(DATA_DIR, "circuits.json"), encoding="utf-8") as fh:
            dataset = json.load(fh)
        geojson = None
        gj_path = os.path.join(DATA_DIR, "peravia_municipios.geojson")
        if os.path.exists(gj_path):
            with open(gj_path, encoding="utf-8") as fh:
                geojson = json.load(fh)
        return {"dataset": dataset, "geojson": geojson}


def main():
    if not os.path.exists(os.path.join(DATA_DIR, "circuits.json")):
        raise SystemExit(
            "Falta data/circuits.json. Ejecuta el pipeline:\n"
            "  python scraper/scrape.py\n"
            "  python scraper/geocode.py\n"
            "  python scraper/build_dataset.py"
        )
    webview.create_window(
        "Circuitos MT - Peravia - Idoneidad Fotovoltaica",
        INDEX,
        js_api=Api(),
        width=1360,
        height=900,
        min_size=(1040, 680),
    )
    webview.start()


if __name__ == "__main__":
    main()
