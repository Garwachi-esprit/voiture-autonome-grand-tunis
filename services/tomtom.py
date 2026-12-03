"""Client TomTom (requests, sans SDK) : Routing calculateRoute, Traffic Flow Segment Data, Traffic Incident Details.

La clé TOMTOM_KEY est lue dans .env et n'apparaît jamais dans les messages d'erreur (les exceptions de requests
contiennent l'URL complète, donc la clé : on ne les propage pas). Chaque appel réel passe par le compteur de
quota journalier ; les requêtes identiques sont servies par le cache pendant 10 min.
"""
import os

import requests
from dotenv import load_dotenv

import config
from services import cache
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
        raise ErreurTomTom(f"TomTom HTTP {r.status_code} : {r.text[:200].replace(cle(), '***')}")
    return r.json()


def calculer_itineraire(origine, destination, depart=None, alternatives=0, resume_seul=False):
    """calculateRoute avec trafic. origine / destination : (lat, lon). depart : datetime avec fuseau, ou None
    (maintenant). Réponse JSON : routes[i].summary, .legs[].points, .sections (trafic), .guidance (codée)."""
    (la0, lo0), (la1, lo1) = origine, destination
    params = {"traffic": "true", "travelMode": "car", "routeType": "fastest", "computeTravelTimeFor": "all",
              "maxAlternatives": alternatives,
              "departAt": depart.isoformat(timespec="seconds") if depart is not None else "now"}
    if resume_seul:
        params["routeRepresentation"] = "summaryOnly"
    else:
        params.update(routeRepresentation="polyline", sectionType="traffic", instructionsType="coded")
    chemin = f"/routing/1/calculateRoute/{la0:.5f},{lo0:.5f}:{la1:.5f},{lo1:.5f}/json"
    return cache.memoiser("tomtom_route", lambda: _get(chemin, params), chemin=chemin, **params)


def temps_trace_impose(points, depart=None, max_points=150):
    """Durée TomTom (avec trafic) le long d'un tracé imposé (notre itinéraire IA) : calculateRoute en POST avec
    supportingPoints et écart minimal nul, TomTom reconstruit le même chemin. Renvoie le résumé (summary)."""
    pas = max(1, len(points) // max_points)
    pts = points[::pas] + ([points[-1]] if (len(points) - 1) % pas else [])
    (la0, lo0), (la1, lo1) = pts[0], pts[-1]
    chemin = f"/routing/1/calculateRoute/{la0:.5f},{lo0:.5f}:{la1:.5f},{lo1:.5f}/json"
    params = {"traffic": "true", "travelMode": "car", "computeTravelTimeFor": "all", "routeRepresentation": "summaryOnly",
              "minDeviationDistance": 0, "minDeviationTime": 0,
              "departAt": depart.isoformat(timespec="seconds") if depart is not None else "now"}
    corps = {"supportingPoints": [{"latitude": round(la, 5), "longitude": round(lo, 5)} for la, lo in pts]}

    def appel():
        consommer("tomtom")
        try:
            r = requests.post(f"{config.API['tomtom_url']}{chemin}", params={**params, "key": cle()}, json=corps,
                              timeout=config.API["timeout_s"])
        except requests.RequestException as exc:
            raise ErreurTomTom(f"TomTom injoignable ({type(exc).__name__})") from None
        if r.status_code != 200:
            raise ErreurTomTom(f"TomTom HTTP {r.status_code} : {r.text[:200].replace(cle(), '***')}")
        return r.json()["routes"][0]["summary"]
    return cache.memoiser("tomtom_trace", appel, chemin=chemin, corps=corps, **params)


def flux_segment(lat, lon):
    """Traffic Flow Segment Data au point donné : currentSpeed, freeFlowSpeed, currentTravelTime,
    freeFlowTravelTime, confidence, roadClosure (vitesses en km/h). Zoom 22 : toutes les routes (au zoom 10,
    seules les grandes routes existent et TomTom répond « Point too far from nearest existing segment »)."""
    params = {"point": f"{lat:.5f},{lon:.5f}", "unit": "KMPH"}
    rep = cache.memoiser("tomtom_flux", lambda: _get("/traffic/services/4/flowSegmentData/absolute/22/json", params),
                         **params)
    return rep.get("flowSegmentData", {})


CHAMPS_INCIDENTS = ("{incidents{type,geometry{type,coordinates},properties{iconCategory,magnitudeOfDelay,"
                    "events{description,code},startTime,endTime,from,to,length,delay}}}")


def incidents(bbox=None):
    """Incidents en cours sur l'emprise du Grand Tunis (Traffic Incident Details v5). Liste de features.
    Liste vide sans appel si config.API["incidents_tomtom"] est faux (Tunisie non couverte)."""
    if not config.API.get("incidents_tomtom", True) and bbox is None:
        return []
    bbox = bbox or config.API["bbox"]
    params = {"bbox": ",".join(f"{x:.3f}" for x in bbox), "fields": CHAMPS_INCIDENTS, "language": "fr-FR",
              "timeValidityFilter": "present"}
    rep = cache.memoiser("tomtom_incidents", lambda: _get("/traffic/services/5/incidentDetails", params), **params)
    return rep.get("incidents", [])
