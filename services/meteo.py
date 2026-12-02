"""Pluie prévue / en cours sur Tunis (Open-Meteo, sans clé, cache 10 min)."""
import datetime as dt

import requests

import config
from services import cache

TUNIS = dt.timezone(dt.timedelta(hours=1))


def pluie_mm_h(depart=None, lat=36.81, lon=10.18):
    """Précipitations (mm/h) à l'heure de départ (heure pleine la plus proche). None si le service est injoignable."""
    params = {"latitude": lat, "longitude": lon, "hourly": "precipitation", "timezone": "Africa/Tunis",
              "forecast_days": 2}

    def calcul():
        r = requests.get(config.API["meteo_url"], params=params, timeout=config.API["timeout_s"])
        r.raise_for_status()      # pas de clé dans l'URL : l'erreur peut être propagée telle quelle
        return r.json()["hourly"]
    try:
        h = cache.memoiser("meteo", calcul, **params)
    except (requests.RequestException, KeyError, ValueError):
        return None
    quand = (depart or dt.datetime.now(TUNIS)).astimezone(TUNIS)
    cle = quand.replace(minute=0, second=0, microsecond=0).strftime("%Y-%m-%dT%H:00")
    if cle in h["time"]:
        return float(h["precipitation"][h["time"].index(cle)] or 0.0)
    return None
