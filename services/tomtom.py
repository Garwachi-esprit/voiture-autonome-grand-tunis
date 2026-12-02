"""Client TomTom (requests, sans SDK). La clé TOMTOM_KEY est lue dans .env et n'apparaît jamais dans les
messages d'erreur (les exceptions de requests contiennent l'URL complète, donc la clé : on ne les propage pas)."""
import os

import requests
from dotenv import load_dotenv

import config
from services.quota import consommer

load_dotenv(config.RACINE / ".env")


class ErreurTomTom(Exception):
    pass


def cle():
    k = os.environ.get("TOMTOM_KEY", "").strip()
    if not k:
        raise ErreurTomTom("TOMTOM_KEY absente : la définir dans le fichier .env à la racine du projet")
    return k


def _get(chemin, params):
    consommer("tomtom")
    try:
        r = requests.get(f"{config.API['tomtom_url']}{chemin}", params={**params, "key": cle()},
                         timeout=config.API["timeout_s"])
    except requests.RequestException as exc:
        raise ErreurTomTom(f"TomTom injoignable ({type(exc).__name__})") from None
    if r.status_code != 200:
        raise ErreurTomTom(f"TomTom HTTP {r.status_code} : {r.text[:200]}")
    return r.json()


def calculer_itineraire(origine, destination, depart=None, alternatives=0, resume_seul=False):
    """calculateRoute avec trafic. origine / destination : (lat, lon). depart : datetime avec fuseau, ou None
    (maintenant). Renvoie la réponse JSON (routes[i].summary, .legs[].points, .sections, .guidance)."""
    (la0, lo0), (la1, lo1) = origine, destination
    params = {"traffic": "true", "travelMode": "car", "routeType": "fastest", "computeTravelTimeFor": "all",
              "maxAlternatives": alternatives}
    params["departAt"] = depart.isoformat(timespec="seconds") if depart is not None else "now"
    if resume_seul:
        params["routeRepresentation"] = "summaryOnly"
    else:
        params.update(routeRepresentation="polyline", sectionType="traffic", instructionsType="coded")
    return _get(f"/routing/1/calculateRoute/{la0:.6f},{lo0:.6f}:{la1:.6f},{lo1:.6f}/json", params)
