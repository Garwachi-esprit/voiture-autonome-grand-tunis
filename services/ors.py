"""Client OpenRouteService (requests, sans SDK) : géocodage (autocomplete + search, quota commun) et itinéraire
de repli quand le quota TomTom est épuisé. Base configurable (config.API["ors_url"], api.heigit.org).
La clé ORS_KEY (.env) est envoyée dans l'en-tête Authorization, jamais dans l'URL.
"""
import os

import requests
from dotenv import load_dotenv

import config
from services import cache
from services.quota import consommer

load_dotenv(config.RACINE / ".env")


class ErreurORS(Exception):
    pass


def _cle():
    k = os.environ.get("ORS_KEY", "").strip()
    if not k:
        raise ErreurORS("ORS_KEY absente : la définir dans le fichier .env à la racine du projet")
    return k


def _requete(methode, nom, service_quota, **kw):
    consommer(service_quota)
    url = config.API["ors_url"] + config.API["ors_chemins"][nom]
    accept = "application/geo+json, application/json" if nom == "directions" else "application/json"
    try:
        r = requests.request(methode, url, headers={"Authorization": _cle(), "Accept": accept},
                             timeout=config.API["timeout_s"], **kw)
    except requests.RequestException as exc:
        raise ErreurORS(f"ORS injoignable ({type(exc).__name__})") from None
    if r.status_code != 200:
        raise ErreurORS(f"ORS HTTP {r.status_code} : {r.text[:200]}")
    return r.json()


def _params_zone(texte, taille):
    lo0, la0, lo1, la1 = config.API["bbox"]
    return {"text": texte, "boundary.country": "TN", "size": taille, "lang": "fr",
            "boundary.rect.min_lon": lo0, "boundary.rect.min_lat": la0,
            "boundary.rect.max_lon": lo1, "boundary.rect.max_lat": la1}


def _lieux(rep):
    out = []
    for f in rep.get("features", []):
        lon, lat = f["geometry"]["coordinates"][:2]
        p = f.get("properties", {})
        out.append({"nom": p.get("name") or p.get("label", ""), "libelle": p.get("label", ""),
                    "lat": lat, "lon": lon, "type": p.get("layer", "")})
    return out


def autocompleter(texte, taille=6):
    texte = texte.strip()
    if len(texte) < config.API["autocomplete_min_car"]:
        return []
    params = _params_zone(texte, taille)
    return cache.memoiser("ors_autocomplete", lambda: _lieux(_requete("GET", "autocomplete", "ors_geocodage",
                                                                       params=params)), **params)


def geocoder(texte, taille=5):
    params = _params_zone(texte.strip(), taille)
    return cache.memoiser("ors_search", lambda: _lieux(_requete("GET", "search", "ors_geocodage", params=params)),
                          **params)


def itineraires(origine, destination, alternatives=3):
    """Itinéraires sans trafic (repli). Renvoie une liste de dicts : points [(lat, lon)], distance_m, duree_s,
    instructions [{type ORS, lat, lon, nom}]."""
    (la0, lo0), (la1, lo1) = origine, destination
    corps = {"coordinates": [[lo0, la0], [lo1, la1]], "instructions": True, "language": "fr",
             "alternative_routes": {"target_count": alternatives, "share_factor": 0.6, "weight_factor": 1.6}}

    def calcul():
        rep = _requete("POST", "directions", "ors_directions", json=corps)
        out = []
        for f in rep.get("features", []):
            pts = [(la, lo) for lo, la in f["geometry"]["coordinates"]]
            resume = f["properties"].get("summary", {})
            instr = []
            for seg in f["properties"].get("segments", []):
                for st in seg.get("steps", []):
                    i = st.get("way_points", [0])[0]
                    instr.append({"type_ors": st.get("type"), "nom": st.get("name", ""), "lat": pts[i][0],
                                  "lon": pts[i][1], "texte": st.get("instruction", "")})
            out.append({"points": pts, "distance_m": resume.get("distance", 0.0), "duree_s": resume.get("duration", 0.0),
                        "instructions": instr})
        return out
    return cache.memoiser("ors_directions", calcul, corps=corps)
