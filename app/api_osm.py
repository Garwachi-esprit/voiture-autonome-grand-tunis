"""API du réseau réel (appelée par la carte web et l'application mobile). Aucune clé n'est exposée :
seuls le backend et ses services appellent TomTom / OpenRouteService / Open-Meteo.

GET  /api/lieux?q=...          autocomplétion (ORS, >= 3 caractères, cache 10 min)
GET  /api/geocode?q=...        géocodage (ORS)
POST /api/itineraires          {origine, destination, depart, profil} -> itinéraires notés
POST /api/suivi                {troncons, position, depart} -> alerte bouchon / incident sur la suite du trajet
GET  /api/sante                état du serveur et quotas du jour
Coordonnées : {"lat": .., "lon": ..} ou [lat, lon].
"""
from flask import Blueprint, jsonify, request

import config
from services import ors, quota
from services.itineraires import ErreurItineraire


def _coord(v, nom):
    try:
        if isinstance(v, dict):
            return float(v["lat"]), float(v["lon"])
        lat, lon = v
        return float(lat), float(lon)
    except (KeyError, TypeError, ValueError):
        raise ErreurItineraire(f"{nom} invalide : attendu {{'lat': .., 'lon': ..}} ou [lat, lon]") from None


def creer_blueprint(service):
    bp = Blueprint("api_osm", __name__)

    @bp.get("/api/lieux")
    def lieux():
        q = request.args.get("q", "")
        if len(q.strip()) < config.API["autocomplete_min_car"]:
            return jsonify([])
        try:
            return jsonify(ors.autocompleter(q))
        except (quota.QuotaDepasse, ors.ErreurORS) as exc:
            return jsonify({"erreur": str(exc)}), 503

    @bp.get("/api/geocode")
    def geocode():
        q = request.args.get("q", "").strip()
        if not q:
            return jsonify({"erreur": "paramètre q manquant"}), 400
        try:
            return jsonify(ors.geocoder(q))
        except (quota.QuotaDepasse, ors.ErreurORS) as exc:
            return jsonify({"erreur": str(exc)}), 503

    @bp.post("/api/itineraires")
    def itineraires():
        d = request.get_json(silent=True) or {}
        try:
            return jsonify(service.calculer(_coord(d.get("origine"), "origine"), _coord(d.get("destination"), "destination"),
                                            d.get("depart"), d.get("profil", "equilibre")))
        except ErreurItineraire as exc:
            return jsonify({"erreur": str(exc)}), 400
        except ValueError as exc:
            return jsonify({"erreur": f"requête invalide ({exc})"}), 400

    @bp.post("/api/suivi")
    def suivi():
        d = request.get_json(silent=True) or {}
        try:
            return jsonify(service.suivre([int(e) for e in d.get("troncons", [])], _coord(d.get("position"), "position"),
                                          d.get("depart")))
        except ErreurItineraire as exc:
            return jsonify({"erreur": str(exc)}), 400

    @bp.get("/api/sante")
    def sante():
        return jsonify({"reseau": {"carrefours": service.R.nb_noeuds, "troncons": service.R.nb_troncons},
                        "ann": service.ann is not None, "agent_ia": service.agent is not None,
                        "quotas": {k: {"appels": a, "quota": q} for k, (a, q) in quota.etat().items()}})

    return bp


def charger_service(modeles=True):
    """Réseau OSM + ANN + D3QN résiduel (graine 0) s'ils ont été entraînés (resultats/osm/modeles/).
    modeles=False : sans ANN ni agent (repli GPS), pour tester le serveur avant les entraînements."""
    from agents.dqn import AgentDQN
    from prediction.ann import PredicteurANN
    from services.itineraires import ServiceItineraires
    from simulateur.reseau import creer_reseau
    config.choisir_source("osm")
    R = creer_reseau("osm")
    M = config.DOSSIER_MODELES
    ann = PredicteurANN.charger(M / "ann.pt") if modeles and (M / "ann.pt").exists() else None
    agent = AgentDQN.charger(M / "d3qnr_ann_g0.pt") if modeles and (M / "d3qnr_ann_g0.pt").exists() else None
    print(f"Réseau OSM : {R.nb_noeuds} carrefours ; ANN {'chargé' if ann else 'absent'} ; "
          f"D3QN résiduel {'chargé' if agent else 'absent (repli GPS)'}")
    return ServiceItineraires(R, ann, agent)
