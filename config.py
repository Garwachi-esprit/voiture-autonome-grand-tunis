"""Configuration centralisée du projet : graines, réseau, demande, ANN, agents, évaluation."""
import copy
from pathlib import Path

RACINE = Path(__file__).resolve().parent
DOSSIER_DATA = RACINE / "data"
DOSSIER_MODELES = RACINE / "resultats" / "modeles"
DOSSIER_RESULTATS = RACINE / "resultats"

GRAINE = 42

# ---------------------------------------------------------------- Réseau
RESEAU = {
    # "grille" : grille synthétique 7x7 (résultats historiques reproductibles)
    # "osm"    : vrai réseau routier du Grand Tunis (OpenStreetMap), voir RESEAU_OSM
    "source": "grille",
    "lignes": 7,
    "colonnes": 7,
    "espacement_m": 1000,          # distance de base entre deux carrefours
    "facteur_detour": (1.0, 1.35),  # longueur réelle = espacement * U(a, b)
    # Axes principaux (ligne et colonne du milieu) : plus rapides, plus capacitaires
    "axe_vitesse_kmh": 70, "axe_capacite": 1800,
    "rue_vitesse_kmh": 50, "rue_capacite": 900,
    # Position sur la carte (centre de la grille). Modifiable librement.
    "centre_lat": 36.835, "centre_lon": 10.14,   # Bardo - El Menzah : zone entièrement sur terre
    # Sens de circulation : seules les rues listées (indices de ligne / colonne) sont à sens unique,
    # en sens alternés de part et d'autre de l'axe principal. Les autres rues, les axes principaux
    # et le boulevard périphérique restent à double sens.
    "sens_unique": True,
    "rues_sens_unique": [2, 4],
    "demi_tour_interdit": True,
}

# ---------------------------------------------------------------- Réseau réel (OpenStreetMap)
# Grand Tunis : gouvernorats de Tunis, Ariana, Ben Arous et Manouba. Seules les routes
# autoroute..tertiaire (+ bretelles) sont gardées pour que le graphe reste traitable.
RESEAU_OSM = {
    "lieux": ["Gouvernorat de Tunis, Tunisie", "Gouvernorat de l'Ariana, Tunisie",
              "Gouvernorat de Ben Arous, Tunisie", "Gouvernorat de la Manouba, Tunisie"],
    "classes": ["motorway", "trunk", "primary", "secondary", "tertiary"],   # + leurs bretelles _link
    "fichier": "grand_tunis.graphml",          # cache dans data/
    "crs_projete": "EPSG:32632",                # UTM 32N (mètres) pour la consolidation et les distances
    "tolerance_consolidation_m": 15,
    "k_max_actions": 6,                         # actions = routes sortantes, complétées jusqu'à K (masque)
    "angle_tout_droit": 30,                     # |angle| < 30° : tout droit
    "angle_demi_tour": 150,                     # |angle| >= 150° ou retour au carrefour précédent : demi-tour (masqué)
    "longueur_cap_m": 20,                       # longueur prise en début / fin de tronçon pour calculer son cap
    "rayon_signalisation_m": 30,                # un feu / stop OSM est rattaché au carrefour consolidé le plus proche
    # Valeurs par défaut quand OSM ne renseigne pas maxspeed / lanes (par sens de circulation)
    "vitesse_kmh": {"motorway": 110, "trunk": 80, "primary": 60, "secondary": 50, "tertiary": 40,
                    "motorway_link": 60, "trunk_link": 50, "primary_link": 40, "secondary_link": 40,
                    "tertiary_link": 30},
    "voies": {"motorway": 3, "trunk": 2, "primary": 2, "secondary": 1, "tertiary": 1,
              "motorway_link": 1, "trunk_link": 1, "primary_link": 1, "secondary_link": 1, "tertiary_link": 1},
    "capacite_voie": {"motorway": 1900, "trunk": 1700, "primary": 1400, "secondary": 1100, "tertiary": 900,
                      "motorway_link": 1500, "trunk_link": 1300, "primary_link": 1100, "secondary_link": 1000,
                      "tertiary_link": 800},
    # Classes considérées comme « axes principaux » (variable axe de l'ANN, priorité aux carrefours)
    "classes_axe": ["motorway", "trunk", "primary", "motorway_link", "trunk_link"],
    # Repli quand OSM n'indique ni feu ni stop : feu là où deux routes primaires / secondaires se croisent
    "classes_feu_repli": ["trunk", "primary", "secondary"],
    # Pôles d'attraction de la pointe du matin (centre-ville / médina et Lac), pour le sens « vers le centre »
    "centres": {"Medina - Bab Bhar": (36.7990, 10.1790), "Les Berges du Lac": (36.8340, 10.2330)},
    "cedez_base_s": 3,                          # carrefour sans feu ni stop : céder le passage à l'axe prioritaire
    # Vitesse en trafic fluide = limite x 0,87 : avec les limites OSM brutes, nos temps libres étaient 13 % plus
    # courts que ceux de TomTom (noTrafficTravelTimeInSeconds, 20 trajets, experiences/valider_tomtom.py)
    "facteur_vitesse": 0.87,
}

# ---------------------------------------------------------------- Carrefours
# Feux aux carrefours des axes principaux, stops ailleurs (la rue non prioritaire marque l'arrêt)
CARREFOURS = {
    "feu_cycle_s": 90,          # durée d'un cycle complet
    "feu_vert_axe": 0.55,       # part du vert donnée à l'axe principal
    "feu_perte_s": 3,           # temps de redémarrage après un arrêt au rouge
    "stop_base_s": 6,           # arrêt obligatoire + redémarrage
    "stop_coef_s": 30,          # attente d'un créneau : coef * (volume/capacité de la rue prioritaire)^2
    "stop_attente_max_s": 60,
}

# ---------------------------------------------------------------- Virages et sécurité
# Le véhicule ralentit pour tourner : temps perdu par rapport au tout droit
VIRAGES = {"droite_s": 4, "gauche_s": 7}
# Points de risque d'une manoeuvre, pénalisés dans la récompense (l'agent arbitre temps / sécurité)
SECURITE = {
    "poids_min": 0.5,          # 1 point de risque coûte l'équivalent de 0,5 min
    "droite": 1,               # tourner à droite
    "gauche_feu": 1,           # tourner à gauche à un feu (mouvement protégé par le cycle)
    "gauche_sans_feu": 3,      # tourner à gauche sans feu : on coupe le flux d'en face
    "sortie_stop": 1,          # repartir d'un stop en coupant la route prioritaire
    "incident": 2,             # s'engager sur un tronçon où un incident est en cours
}
RISQUE_MAX = 6                 # gauche sans feu + sortie de stop + incident (normalisation de l'état)

# ---------------------------------------------------------------- Demande
DEMANDE = {
    "pas_minutes": 1,
    "minutes_par_jour": 1440,
    "taux_base": 0.30,            # volume / capacité hors pointe
    "pointe_matin": (8.0, 1.2),   # (heure du pic, largeur en heures)
    "pointe_soir": (17.5, 1.5),
    "amplitude_pointe": 0.85,     # ajout max au taux en pointe
    "biais_directionnel": 0.45,   # pointe matin vers le centre, soir vers l'extérieur
    "bruit_ar": 0.97,             # coefficient AR(1) du bruit (corrélation temporelle)
    "bruit_sigma": 0.015,
    "facteur_weekend": 0.6,
    # Incidents : la capacité baisse progressivement (le bouchon se forme)
    "incidents_par_jour": 120,
    "incident_duree_min": (30, 90),
    "incident_reduction": (0.55, 0.8),  # part de capacité perdue
    "incident_montee_min": 8,
    "part_incidents_pointe": 0.6,
    # Propagation de la congestion vers l'amont (remontée de file)
    "propagation_amont": 0.8,     # part de la perte de capacité transmise à chaque tronçon amont
    "propagation_delai_min": 4,
    "propagation_niveaux": 2,
}

BPR_ALPHA, BPR_BETA = 0.15, 4

# ---------------------------------------------------------------- Données / ANN
HORIZON_PRED = 5  # minutes
DONNEES = {"jours_historique": 21, "graine_jours": 1000}
ANN = {
    "couches": [128, 64],
    "lr": 1e-3,
    "epochs": 25,
    "batch": 1024,
    "part_train": 0.7, "part_val": 0.15,  # découpage temporel par jours
}

# ---------------------------------------------------------------- Environnement RL
ENV = {
    "max_etapes": 40,
    "bonus_arrivee": 20.0,
    "penalite_revisite": 5.0,
    "echelle_recompense": 0.1,   # récompense multipliée par ce facteur pour l'apprentissage
    "heures_depart": (6.0, 21.0),
    # Scénarios « durcis » : trajets longs, départs surtout en pointe
    "distance_min_od": 5,                      # distance de Manhattan minimale (en carrefours)
    "part_pointe": 0.7,                        # part des départs tirés dans les pointes
    "fenetres_pointe": [(7.0, 9.5), (16.5, 19.0)],
    "jours_train": list(range(0, 40)),        # graines des journées d'entraînement
    "jours_test": list(range(500, 520)),      # journées jamais vues
}

# ---------------------------------------------------------------- Agents
QLEARNING = {"episodes": 20000, "alpha": 0.1, "gamma": 0.95,
             "eps_debut": 1.0, "eps_fin": 0.05, "eps_decroissance": 0.9997, "tranches_heure": 24}

DQN = {
    "episodes": 4000,
    "gamma": 0.95,
    "lr": 5e-4,
    "batch": 64,
    "memoire": 50000,
    "debut_apprentissage": 1000,
    "maj_cible": 500,          # pas entre deux copies du réseau cible
    "eps_debut": 1.0, "eps_fin": 0.05, "eps_decroissance": 0.999,  # par épisode
    "couches": [128, 128],
}

# DQN résiduel : Q(s,a) = échelle * a_priori_Dijkstra(s,a) + correction apprise f(s,a).
# Il part de la politique de Dijkstra (f = 0 au départ) et apprend à la corriger : peu d'exploration nécessaire.
# gamma = 1 : épisodes finis, l'objectif est le temps total non actualisé (cohérent avec l'a priori).
DQN_RESIDUEL = dict(DQN, gamma=1.0, lr=1e-4, eps_debut=0.2, eps_fin=0.02, eps_decroissance=0.999, episodes=3000,
                    penalite_correction=0.5)

EVALUATION = {"graines": [0, 1, 2], "episodes_test": 400}

# ---------------------------------------------------------------- Réglages propres au réseau OSM
# Appliqués par-dessus les valeurs de la grille par choisir_source("osm").
DEMANDE_OSM = {
    # Calé sur TomTom par experiences/calibrer_osm.py : à 8 h un jour ouvré, congestion (temps / temps libre)
    # = 1,42 sur les 20 trajets de validation, comme TomTom. À 3 h du matin : 1,12 (feux, cédez, virages).
    # (Ancien réglage 0,929 : 1,65 x sur des trajets aléatoires, avec les vitesses OSM non corrigées.)
    "facteur_demande": 0.741,     # multiplie taux_base et amplitude_pointe de la grille
    "incidents_par_jour": 150,    # ~5 200 tronçons : un incident touche une petite part du réseau
}
ENV_OSM = {
    "max_etapes": 160,                       # ~0,5 km par tronçon : 15 km = ~30-60 tronçons
    "distance_min_m": 3000,                  # origine et destination à vol d'oiseau
    "distance_max_m": 15000,
    "episodes_par_journee": 20,              # une journée simulée sert à 20 épisodes d'affilée (mémoire)
    "cache_journees": 6,                     # ~150 Mo par journée en float32
    "jours_train": list(range(0, 30)),
    "jours_test": list(range(500, 510)),
}
DONNEES_OSM = {"jours_historique": 21, "pas_export": 5, "part_troncons": 0.25, "fichier": "trafic_historique_osm.npz"}
RAPIDE = {"jours_historique": 4, "epochs_ann": 2, "episodes": 40, "graines": [0], "episodes_test": 12}

# ---------------------------------------------------------------- API externes (backend uniquement)
API = {
    "quotas_jour": {"tomtom": 2000, "ors_directions": 1800, "ors_geocodage": 2800},
    "fichier_quotas": "quotas_api.sqlite",    # dans data/
    "cache_s": 600,
    "ors_url": "https://api.heigit.org",       # api.openrouteservice.org est en cours d'abandon
    # Chemins sur api.heigit.org (annonce ORS) : géocodage Pelias et itinéraires ORS v2
    "ors_chemins": {"autocomplete": "/pelias/v1/autocomplete", "search": "/pelias/v1/search",
                    "directions": "/openrouteservice/v2/directions/driving-car/geojson"},
    "tomtom_url": "https://api.tomtom.com",
    "meteo_url": "https://api.open-meteo.com/v1/forecast",
    "timeout_s": 15,
    # Emprise du Grand Tunis (min_lon, min_lat, max_lon, max_lat) : géocodage, incidents TomTom
    "bbox": (9.70, 36.55, 10.45, 37.10),
    "autocomplete_min_car": 3,
    "distance_max_accroche_m": 1500,           # origine / destination trop loin du réseau : hors zone
    "scenarios_ann": 4,                        # journées simulées du même jour de semaine (jumeau numérique)
    "graine_scenarios": 7000,                  # graines 7000 + 7 i + jour_semaine (jamais vues à l'entraînement)
    "points_flux_ia": 3,                       # appels Traffic Flow pour estimer le trafic réel sur l'itinéraire IA
    # Traffic Incidents : vérifié le 03/12/2026, 0 incident sur l'emprise du Grand Tunis (et sur Alger) au même
    # moment que 114 sur Paris : la Tunisie n'est pas couverte, comme Traffic Flow. Désactivé (aucun appel) ;
    # remettre True si TomTom étend sa couverture.
    "incidents_tomtom": False,
}

# ---------------------------------------------------------------- Risque d'un itinéraire réel (API)
# Points ajoutés aux manoeuvres de SECURITE (virages, stops, incidents) pour noter un itinéraire complet
PROFILS = {"rapide": 0.2, "equilibre": 0.5, "sur": 1.5}    # SECURITE["poids_min"] selon le profil
RISQUE_ROUTE = {
    "axe_par_km": 0.3,              # par km sur route primaire / nationale (trunk) : vitesse et trafic élevés
    "classes_axe": ["trunk", "primary", "trunk_link", "primary_link"],
    "demi_tour": 3,                 # demi-tour : on coupe toutes les voies d'en face
    "rond_point": 1,                # entrée de rond-point : céder le passage
    "bouchon": 1,                   # tronçon encombré signalé par TomTom (sections trafic)
    "bouchon_grave": 2,             # ... avec un retard important (magnitudeOfDelay >= 3)
    "travaux": 1,
    "incident": 2,                  # incident TomTom à moins de 50 m de l'itinéraire (SECURITE["incident"])
    "accident": 3,
    "distance_incident_m": 50,
    "rayon_carrefour_m": 40,        # une instruction TomTom est rattachée au carrefour OSM le plus proche
    "pluie_mm_h": 0.5,              # au-delà : chaussée mouillée
    "facteur_pluie": 1.3,           # points de manoeuvre multipliés sous la pluie
    "seuils_par_10km": (4, 8),      # niveau : faible < 4 <= moyen < 8 <= élevé (points pour 10 km)
    "seuil_bouchon": 1.2,           # proba bouchon = P(temps réel > 1,2 x temps estimé maintenant)
}

_ORIGINAUX = {k: copy.deepcopy(globals()[k]) for k in ["DEMANDE", "ENV", "DONNEES"]}


def choisir_source(source):
    """Bascule tout le projet sur la grille ou sur le réseau OSM (réglages + dossiers de résultats séparés).
    Les dictionnaires sont modifiés en place : les valeurs par défaut des fonctions les voient aussi."""
    global DOSSIER_RESULTATS, DOSSIER_MODELES
    if source not in ("grille", "osm"):
        raise ValueError(f"source inconnue : {source!r}")
    RESEAU["source"] = source
    for nom, orig in _ORIGINAUX.items():
        globals()[nom].clear()
        globals()[nom].update(copy.deepcopy(orig))
    if source == "osm":
        f = DEMANDE_OSM["facteur_demande"]
        DEMANDE.update(taux_base=_ORIGINAUX["DEMANDE"]["taux_base"] * f,
                       amplitude_pointe=_ORIGINAUX["DEMANDE"]["amplitude_pointe"] * f,
                       incidents_par_jour=DEMANDE_OSM["incidents_par_jour"])
        ENV.update(ENV_OSM)
        DONNEES.update(DONNEES_OSM)
        DOSSIER_RESULTATS = RACINE / "resultats" / "osm"
    else:
        DOSSIER_RESULTATS = RACINE / "resultats"
    DOSSIER_MODELES = DOSSIER_RESULTATS / "modeles"


choisir_source(RESEAU["source"])


# ---------------------------------------------------------------- Scénario d'évaluation « perturbé »
# Journées plus difficiles, où anticiper devrait payer : incidents x3,5 et plus longs, pointes +25 %,
# et coupures soudaines (40-60 % de capacité perdue en 1 min) sur les grands axes, en plein trajet.
# « mixte » : une journée sur deux (graine impaire) perturbée, pour l'affinage des agents.
SCENARIO_PERTURBE = {
    "facteur_incidents": 3.5,
    "incident_duree_min": (45, 150),
    "facteur_pointe": 1.25,
    "coupures_par_jour": 60,
    "coupure_reduction": (0.4, 0.6),
    "coupure_duree_min": (20, 60),
    "coupure_montee_min": 1,
    "coupure_rang_max": 7,          # réseau OSM : autoroute .. secondaire (+ bretelles), voir reseau_osm.ORDRE_CLASSES
    "part_coupures_pointe": 0.7,
}
SCENARIOS = ("normal", "perturbe", "mixte")


def choisir_scenario(nom):
    """À appeler après choisir_source (qui remet DEMANDE à zéro). « normal » ne change rien."""
    if nom not in SCENARIOS:
        raise ValueError(f"scénario inconnu : {nom!r}")
    DEMANDE["scenario"] = nom
