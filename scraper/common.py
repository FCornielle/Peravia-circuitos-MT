"""Utilidades compartidas: cliente HTTP cortes y rutas del proyecto."""
import os
import time
import json

import requests

BASE_URL = "https://circuitos.cued.gob.do"
USER_AGENT = (
    "PeraviaCircuitosTool/1.0 (uso institucional; siting fotovoltaico; "
    "contacto: fernandocornielle@gmail.com)"
)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")


def data_path(*parts):
    return os.path.join(DATA_DIR, *parts)


def ensure_data_dir():
    os.makedirs(DATA_DIR, exist_ok=True)


def make_session():
    s = requests.Session()
    s.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "es-DO,es;q=0.9"})
    return s


def polite_get(session, url, params=None, retries=3, pause=1.0):
    """GET con reintentos y pausa de cortesa entre peticiones."""
    last_exc = None
    for attempt in range(retries):
        try:
            resp = session.get(url, params=params, timeout=30)
            resp.raise_for_status()
            time.sleep(pause)
            return resp
        except requests.RequestException as exc:  # noqa: PERF203
            last_exc = exc
            wait = pause * (2 ** attempt)
            print("  ! fallo (%s), reintentando en %.1fs..." % (exc, wait))
            time.sleep(wait)
    raise RuntimeError("No se pudo obtener %s: %s" % (url, last_exc))


def load_json(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def save_json(path, obj):
    ensure_data_dir()
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)
