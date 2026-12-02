"""Tests de l'API du réseau réel. Tous les appels externes (TomTom, ORS, Open-Meteo) sont simulés :
une garde automatique fait échouer le test si une vraie requête HTTP part.
Nécessite le graphe en cache (data/grand_tunis.graphml, créé par python -m simulateur.reseau_osm)."""
import datetime as dt

import pytest
import requests
from flask import Flask

import config
from services import cache, ors, quota, tomtom
from simulateur.reseau_osm import chemin_cache

pytestmark = pytest.mark.skipif(not chemin_cache().exists(), reason="graphe OSM absent (python -m simulateur.reseau_osm)")

BAB_BHAR, AEROPORT = (36.7995, 10.1797), (36.8478, 10.2179)
CODES = {"à gauche": "TURN_LEFT", "à droite": "TURN_RIGHT", "demi-tour": "MAKE_UTURN", "tout droit": "STRAIGHT"}


@pytest.fixture(autouse=True)
def sans_reseau(monkeypatch):
    def interdit(*a, **k):
        raise AssertionError("appel HTTP réel interdit pendant les tests")
    monkeypatch.setattr(requests, "get", interdit)
    monkeypatch.setattr(requests, "post", interdit)
    monkeypatch.setattr(requests, "request", interdit)
    cache.vider()


@pytest.fixture(scope="module")
def service():
    config.choisir_source("osm")
    config.API["scenarios_ann"] = 1            # une journée simulée suffit pour les tests
    from simulateur.reseau import creer_reseau
    from services.itineraires import ServiceItineraires
    return ServiceItineraires(creer_reseau("osm"), predicteur=None, agent=None)


@pytest.fixture
def client(service, monkeypatch):
    from app.api_osm import creer_blueprint
    from services import meteo
    monkeypatch.setattr(meteo, "pluie_mm_h", lambda depart=None, **k: 0.0)
    monkeypatch.setattr(tomtom, "flux_segment", lambda lat, lon: {"currentTravelTime": 60, "freeFlowTravelTime": 40})
    monkeypatch.setattr(tomtom, "temps_trace_impose",
                        lambda pts, depart=None: {"travelTimeInSeconds": 900, "trafficDelayInSeconds": 60})
    app = Flask(__name__)
    app.register_blueprint(creer_blueprint(service))
    return app.test_client()


def faux_tomtom(service, incident_au_milieu=False):
    """Réponse calculateRoute construite sur deux vrais chemins du graphe (temps libre, puis distance)."""
    R = service.R
    o, _ = R.noeud_proche(*BAB_BHAR)
    d, _ = R.noeud_proche(*AEROPORT)
    routes = []
    for poids in (R.t_libre, R.longueur):
        ch = R.plus_court_chemin_virages(poids, o, d)
        pts = []
        for e in ch:
            pts += R.geometries[e] if not pts else R.geometries[e][1:]
        instr = [{"maneuver": CODES[R.manoeuvre(a, b)[0]], "street": R.troncons[b]["nom"],
                  "point": {"latitude": R.coords[int(R.v[a])][0], "longitude": R.coords[int(R.v[a])][1]},
                  "routeOffsetInMeters": 0} for a, b in zip(ch, ch[1:]) if R.manoeuvre(a, b)[0] != "tout droit"]
        routes.append({"summary": {"lengthInMeters": float(R.longueur[ch].sum()),
                                   "travelTimeInSeconds": float(R.t_libre[ch].sum() * 60 * 1.4),
                                   "trafficDelayInSeconds": 120, "noTrafficTravelTimeInSeconds": float(R.t_libre[ch].sum() * 60)},
                       "legs": [{"points": [{"latitude": la, "longitude": lo} for la, lo in pts]}],
                       "sections": [{"sectionType": "TRAFFIC", "simpleCategory": "JAM", "magnitudeOfDelay": 3,
                                     "startPointIndex": len(pts) // 3, "endPointIndex": len(pts) // 2, "delayInSeconds": 120}],
                       "guidance": {"instructions": instr}, "_troncons": ch})
    milieu = routes[0]["legs"][0]["points"][len(routes[0]["legs"][0]["points"]) // 2]
    incidents = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [milieu["longitude"], milieu["latitude"]]},
                  "properties": {"iconCategory": 1, "events": [{"description": "Accident"}], "from": "Av. X"}}] \
        if incident_au_milieu else []
    return {"routes": routes}, incidents


# ------------------------------------------------------------------ quotas et cache
def test_quota_refuse_au_dela(tmp_path, monkeypatch):
    monkeypatch.setitem(config.API["quotas_jour"], "ors_geocodage", 2)
    f = tmp_path / "q.sqlite"
    assert quota.consommer("ors_geocodage", chemin=f) == 1
    assert quota.consommer("ors_geocodage", chemin=f) == 2
    with pytest.raises(quota.QuotaDepasse):
        quota.consommer("ors_geocodage", chemin=f)
    assert quota.etat(chemin=f)["ors_geocodage"] == (2, 2)


def test_cache_expire_apres_10_minutes(monkeypatch):
    t = [0.0]
    monkeypatch.setattr(cache, "horloge", lambda: t[0])
    appels = []
    calcul = lambda: appels.append(1) or len(appels)
    assert cache.memoiser("s", calcul, a=1) == 1
    t[0] = config.API["cache_s"] - 1
    assert cache.memoiser("s", calcul, a=1) == 1          # encore en cache
    t[0] = config.API["cache_s"] + 1
    assert cache.memoiser("s", calcul, a=1) == 2          # expiré : nouvel appel


def test_cle_tomtom_jamais_dans_les_erreurs(monkeypatch):
    monkeypatch.setenv("TOMTOM_KEY", "CLE-SECRETE-123")
    monkeypatch.setattr(tomtom, "consommer", lambda s: 1)

    def panne(url, params=None, **k):
        raise requests.ConnectionError(f"échec {url}?key={params['key']}")
    monkeypatch.setattr(requests, "get", panne)
    with pytest.raises(tomtom.ErreurTomTom) as exc:
        tomtom.flux_segment(36.8, 10.18)
    assert "CLE-SECRETE-123" not in str(exc.value)


# ------------------------------------------------------------------ géocodage
def test_lieux_minimum_3_caracteres_et_cache(client, monkeypatch):
    appels = []

    def faux(methode, nom, service_quota, **kw):
        appels.append((nom, service_quota))
        return {"features": [{"geometry": {"coordinates": [10.14, 36.81]},
                              "properties": {"name": "Le Bardo", "label": "Le Bardo, Tunis", "layer": "locality"}}]}
    monkeypatch.setattr(ors, "_requete", faux)
    assert client.get("/api/lieux?q=ba").get_json() == []
    assert appels == []
    r1 = client.get("/api/lieux?q=bardo").get_json()
    r2 = client.get("/api/lieux?q=bardo").get_json()
    assert r1 == r2 and r1[0]["nom"] == "Le Bardo" and r1[0]["lat"] == 36.81
    assert appels == [("autocomplete", "ors_geocodage")]          # 2e requête servie par le cache


# ------------------------------------------------------------------ itinéraires
def test_itineraires_tomtom_notes_et_ia(client, service, monkeypatch):
    rep, incidents = faux_tomtom(service, incident_au_milieu=True)
    monkeypatch.setattr(tomtom, "calculer_itineraire", lambda *a, **k: rep)
    monkeypatch.setattr(tomtom, "incidents", lambda bbox=None: incidents)
    r = client.post("/api/itineraires", json={"origine": list(BAB_BHAR), "destination": {"lat": AEROPORT[0], "lon": AEROPORT[1]},
                                              "profil": "sur"})
    assert r.status_code == 200, r.get_json()
    d = r.get_json()
    ids = [x["id"] for x in d["itineraires"]]
    assert ids == ["tomtom_0", "tomtom_1", "ia"]
    assert sum(x["recommandee"] for x in d["itineraires"]) == 1
    assert d["poids_risque_min"] == 1.5
    t0 = d["itineraires"][0]
    for champ in ("polyline", "duree_trafic_s", "retard_s", "duree_prevue_s", "proba_bouchon", "risque",
                  "gauches_sans_feu", "instructions", "troncons", "couverture_osm", "cout_profil"):
        assert champ in t0
    assert set(t0["duree_prevue_s"]) == {"5", "15", "30"} and 0 <= t0["proba_bouchon"] <= 1
    # La correspondance retrouve le chemin d'origine
    assert t0["couverture_osm"] > 0.95
    attendu = rep["routes"][0]["_troncons"]
    assert len(set(t0["troncons"]) & set(attendu)) >= 0.9 * len(attendu)
    # ... sans tronçons parasites : chemin continu, longueur égale à celle du tracé (à 10 % près)
    R = service.R
    for x in d["itineraires"][:2]:
        assert all(R.v[a] == R.u[b] for a, b in zip(x["troncons"], x["troncons"][1:]))
        assert abs(R.longueur[x["troncons"]].sum() - x["distance_m"]) < 0.1 * x["distance_m"]
    types = {x["type"] for x in t0["risque"]["raisons"]}
    assert {"bouchon", "accident"} <= types
    assert t0["risque"]["niveau"] in ("faible", "moyen", "eleve")
    ia = d["itineraires"][2]
    assert ia["nom"] == "Itinéraire IA" and ia["arrive"] and ia["duree_trafic_s"] == 900
    assert ia["source_duree"] == "TomTom (tracé IA imposé)" and ia["retard_s"] == 60
    assert ia["instructions"][0]["texte"] == "Départ" and ia["instructions"][-1]["texte"] == "Vous êtes arrivé"


def test_pluie_augmente_le_risque(service, monkeypatch):
    from services import meteo
    rep, _ = faux_tomtom(service)
    monkeypatch.setattr(tomtom, "calculer_itineraire", lambda *a, **k: rep)
    monkeypatch.setattr(tomtom, "incidents", lambda bbox=None: [])
    monkeypatch.setattr(tomtom, "flux_segment", lambda lat, lon: {})
    monkeypatch.setattr(tomtom, "temps_trace_impose", lambda pts, depart=None: {"travelTimeInSeconds": 900})
    points = {}
    for pluie in (0.0, 3.0):
        monkeypatch.setattr(meteo, "pluie_mm_h", lambda depart=None, p=pluie, **k: p)
        d = service.calculer(BAB_BHAR, AEROPORT, None, "equilibre")
        points[pluie] = d["itineraires"][0]["risque"]
    assert points[3.0]["points"] > points[0.0]["points"]
    assert any(r["type"] == "pluie" for r in points[3.0]["raisons"])


def test_repli_ors_quand_quota_tomtom_epuise(client, service, monkeypatch):
    def epuise(*a, **k):
        raise quota.QuotaDepasse("quota journalier atteint pour tomtom (2000/2000)")
    monkeypatch.setattr(tomtom, "calculer_itineraire", epuise)
    monkeypatch.setattr(tomtom, "incidents", epuise)
    monkeypatch.setattr(tomtom, "flux_segment", epuise)
    monkeypatch.setattr(tomtom, "temps_trace_impose", epuise)
    rep, _ = faux_tomtom(service)
    pts = [(p["latitude"], p["longitude"]) for p in rep["routes"][0]["legs"][0]["points"]]
    monkeypatch.setattr(ors, "itineraires", lambda o, d: [{"points": pts, "distance_m": 9000, "duree_s": 600,
                                                           "instructions": [{"type_ors": 0, "nom": "Av. X", "lat": pts[5][0],
                                                                             "lon": pts[5][1], "texte": "Tournez à gauche"}]}])
    d = client.post("/api/itineraires", json={"origine": list(BAB_BHAR), "destination": list(AEROPORT)}).get_json()
    assert d["itineraires"][0]["source"].startswith("OpenRouteService")
    assert d["itineraires"][0]["duree_trafic_s"] is None and d["itineraires"][0]["duree_prevue_s"]["15"] > 0
    assert any("TomTom indisponible" in a for a in d["avertissements"])
    assert d["itineraires"][-1]["id"] == "ia" and d["itineraires"][-1]["duree_trafic_s"] is None


def test_hors_zone_et_profil_invalide(client):
    r = client.post("/api/itineraires", json={"origine": [34.74, 10.76], "destination": list(AEROPORT)})   # Sfax
    assert r.status_code == 400 and "hors du Grand Tunis" in r.get_json()["erreur"]
    r = client.post("/api/itineraires", json={"origine": list(BAB_BHAR), "destination": list(AEROPORT), "profil": "x"})
    assert r.status_code == 400


def test_suivi_en_route(client, service, monkeypatch):
    rep, incidents = faux_tomtom(service, incident_au_milieu=True)
    monkeypatch.setattr(tomtom, "incidents", lambda bbox=None: incidents)
    ch = rep["routes"][0]["_troncons"]
    demain = (dt.datetime.now(dt.timezone(dt.timedelta(hours=1))) + dt.timedelta(days=1)).replace(hour=8, minute=0)
    r = client.post("/api/suivi", json={"troncons": ch, "position": list(BAB_BHAR), "depart": demain.isoformat()})
    d = r.get_json()
    assert r.status_code == 200 and d["troncons_restants"] >= len(ch) - 1
    assert d["alerte"] and any("Accident" in m for m in d["messages"])


def test_flux_desactive_si_tomtom_ne_couvre_pas(service, monkeypatch):
    from services import meteo
    rep, _ = faux_tomtom(service)
    appels = []

    def trop_loin(lat, lon):
        appels.append(1)
        raise tomtom.ErreurTomTom("TomTom HTTP 400 : Point too far from nearest existing segment.")
    monkeypatch.setattr(tomtom, "calculer_itineraire", lambda *a, **k: rep)
    monkeypatch.setattr(tomtom, "incidents", lambda bbox=None: [])
    monkeypatch.setattr(tomtom, "flux_segment", trop_loin)
    monkeypatch.setattr(tomtom, "temps_trace_impose", lambda pts, depart=None: (_ for _ in ()).throw(
        tomtom.ErreurTomTom("TomTom HTTP 400")))
    monkeypatch.setattr(meteo, "pluie_mm_h", lambda depart=None, **k: None)
    monkeypatch.setattr(service, "flux_desactive", False, raising=False)
    d1 = service.calculer(BAB_BHAR, AEROPORT)
    d2 = service.calculer(BAB_BHAR, AEROPORT)
    assert len(appels) == config.API["points_flux_ia"]          # 3 appels la 1re fois, plus aucun ensuite
    ia = d2["itineraires"][-1]
    assert ia["source_duree"] == "modèle recalé sur TomTom" and ia["duree_maintenant_s"] > 0
