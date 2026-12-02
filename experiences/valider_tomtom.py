"""Validation du simulateur OSM contre TomTom : 20 trajets fixes à travers le Grand Tunis.

1. Un seul appel TomTom calculateRoute (traffic=true, computeTravelTimeFor=all) par trajet, fait une fois :
   seuls les chiffres du résumé sont gardés dans data/calibration_tomtom.json (pas de géométrie). Les relances
   relisent ce fichier sans rappeler l'API (sauf --forcer). 20 appels sur le quota TomTom du jour.
2. Simulation des mêmes trajets (même carrefour de départ / d'arrivée, même heure, même type de jour)
   avec le conducteur « GPS » sur trois journées, comparée au temps TomTom : rapport moyen et corrélation.

Départ par défaut : prochain jour ouvré à 8 h (heure de Tunis), l'heure de calibrage ; TomTom y applique
son modèle de trafic prévu (historique). --maintenant : départ immédiat avec le trafic en direct.
Usage : python -m experiences.valider_tomtom [--maintenant] [--forcer]
"""
import argparse
import datetime as dt
import json
import sys

import numpy as np
from scipy import stats

import config

config.choisir_source("osm")
from simulateur.reseau import creer_reseau            # noqa: E402
from simulateur.env import TrafficEnv                 # noqa: E402
from agents.baselines import DijkstraRecalcul         # noqa: E402
from agents.commun import executer_episode            # noqa: E402

TUNIS = dt.timezone(dt.timedelta(hours=1))   # Tunisie : UTC+1 toute l'année
LIEUX = {
    "Bab Bhar": (36.7995, 10.1797), "Aéroport Tunis-Carthage": (36.8478, 10.2179), "Ariana": (36.8625, 10.1956),
    "La Marsa": (36.8782, 10.3247), "Ben Arous": (36.7531, 10.2189), "La Manouba": (36.8101, 10.0956),
    "Le Bardo": (36.8092, 10.1406), "Les Berges du Lac": (36.8340, 10.2330), "La Goulette": (36.8181, 10.3050),
    "Ezzahra": (36.7440, 10.3080), "El Mourouj": (36.7300, 10.2100), "Raoued": (36.9330, 10.1830),
    "Denden": (36.8050, 10.1100), "Mégrine": (36.7700, 10.2330), "Cité Ennasr": (36.8620, 10.1640),
    "Carthage": (36.8530, 10.3230), "Tebourba": (36.8300, 9.8400), "Hammam-Lif": (36.7300, 10.3400),
    "El Menzah 6": (36.8500, 10.1750), "Mohamedia": (36.6750, 10.1580), "Fouchana": (36.7000, 10.1700),
    "Radès": (36.7680, 10.2750), "Charguia": (36.8420, 10.2000), "Montplaisir": (36.8180, 10.1940),
    "Bab Saadoun": (36.8050, 10.1660), "La Soukra": (36.8730, 10.2500), "Gammarth": (36.9180, 10.2880),
}
PAIRES = [
    ("Bab Bhar", "Aéroport Tunis-Carthage"), ("Ariana", "Ben Arous"), ("La Marsa", "Bab Bhar"),
    ("La Manouba", "Les Berges du Lac"), ("Le Bardo", "Ariana"), ("Ezzahra", "Bab Bhar"),
    ("El Mourouj", "Cité Ennasr"), ("Denden", "Mégrine"), ("La Goulette", "Le Bardo"),
    ("Hammam-Lif", "Les Berges du Lac"), ("Tebourba", "Le Bardo"), ("Raoued", "Bab Bhar"),
    ("Carthage", "Montplaisir"), ("La Soukra", "Ben Arous"), ("Radès", "La Manouba"),
    ("El Menzah 6", "La Marsa"), ("Fouchana", "Bab Saadoun"), ("Mohamedia", "Bab Bhar"),
    ("Charguia", "El Mourouj"), ("Gammarth", "Aéroport Tunis-Carthage"),
]
CHAMPS = ["lengthInMeters", "travelTimeInSeconds", "trafficDelayInSeconds", "trafficLengthInMeters",
          "noTrafficTravelTimeInSeconds", "historicTrafficTravelTimeInSeconds",
          "liveTrafficIncidentsTravelTimeInSeconds", "departureTime", "arrivalTime"]
JOURS_OUVRES, JOURS_WEEKEND = [700, 701, 702], [705, 706]   # graine % 7 : 0-4 ouvré, 5-6 week-end


def prochain_jour_ouvre_8h():
    d = dt.datetime.now(TUNIS) + dt.timedelta(days=1)
    while d.weekday() >= 5:
        d += dt.timedelta(days=1)
    return d.replace(hour=8, minute=0, second=0, microsecond=0)


def appeler_tomtom(R, depart, fichier):
    from services.tomtom import calculer_itineraire
    sortie = {"source": "TomTom Routing calculateRoute (traffic=true, computeTravelTimeFor=all)",
              "demande_le": dt.datetime.now(TUNIS).isoformat(timespec="seconds"),
              "depart": "maintenant" if depart is None else depart.isoformat(timespec="seconds"), "trajets": []}
    for a, b in PAIRES:
        o, _ = R.noeud_proche(*LIEUX[a])
        d, _ = R.noeud_proche(*LIEUX[b])
        rep = calculer_itineraire(R.coords[o], R.coords[d], depart, resume_seul=True)
        resume = rep["routes"][0]["summary"]
        sortie["trajets"].append({"origine": a, "destination": b, "noeud_o": o, "noeud_d": d,
                                  "coord_o": [round(x, 6) for x in R.coords[o]],
                                  "coord_d": [round(x, 6) for x in R.coords[d]],
                                  **{k: resume.get(k) for k in CHAMPS}})
        print(f"  TomTom {a} -> {b} : {resume['travelTimeInSeconds'] / 60:.1f} min")
    fichier.write_text(json.dumps(sortie, indent=2, ensure_ascii=False), encoding="utf-8")
    return sortie


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--maintenant", action="store_true", help="départ immédiat (trafic en direct)")
    ap.add_argument("--forcer", action="store_true", help="refaire les 20 appels TomTom")
    args = ap.parse_args()
    R = creer_reseau()
    fichier = config.DOSSIER_DATA / "calibration_tomtom.json"
    if fichier.exists() and not args.forcer:
        donnees = json.loads(fichier.read_text(encoding="utf-8"))
        print(f"Résultats TomTom relus depuis {fichier.name} (départ {donnees['depart']}), aucun appel")
    else:
        depart = None if args.maintenant else prochain_jour_ouvre_8h()
        print(f"Appels TomTom ({len(PAIRES)}), départ {'maintenant' if depart is None else depart}")
        donnees = appeler_tomtom(R, depart, fichier)

    env = TrafficEnv(R, jours=JOURS_OUVRES + JOURS_WEEKEND)
    gps = DijkstraRecalcul("actuel")
    lignes = []
    for t in donnees["trajets"]:
        dep = dt.datetime.fromisoformat(t["departureTime"]).astimezone(TUNIS)
        heure = dep.hour + dep.minute / 60
        jours = JOURS_WEEKEND if dep.weekday() >= 5 else JOURS_OUVRES
        o, d = t["noeud_o"], t["noeud_d"]
        sim = np.mean([executer_episode(env, gps, o, d, heure, j)["temps"] for j in jours])
        ch = R.plus_court_chemin_virages(R.t_libre, o, d, avec_virages=False)
        lignes.append({"trajet": f"{t['origine']} -> {t['destination']}", "km_sim": R.longueur[ch].sum() / 1000,
                       "km_tt": t["lengthInMeters"] / 1000, "libre_sim": R.t_libre[ch].sum(),
                       "libre_tt": t["noTrafficTravelTimeInSeconds"] / 60, "sim": sim,
                       "tt": t["travelTimeInSeconds"] / 60})
    print(f"\n{'trajet':42s} {'km sim/TT':>11s} {'libre sim/TT':>13s} {'trafic sim/TT (min)':>20s} {'rapport':>8s}")
    for l in lignes:
        print(f"{l['trajet'][:42]:42s} {l['km_sim']:5.1f}/{l['km_tt']:<5.1f} {l['libre_sim']:6.1f}/{l['libre_tt']:<6.1f}"
              f" {l['sim']:9.1f}/{l['tt']:<9.1f} {l['sim'] / l['tt']:8.2f}")
    sim, tt = np.array([l["sim"] for l in lignes]), np.array([l["tt"] for l in lignes])
    lib_s, lib_t = np.array([l["libre_sim"] for l in lignes]), np.array([l["libre_tt"] for l in lignes])
    r = stats.pearsonr(sim, tt)
    print(f"\nTemps avec trafic : rapport moyen sim/TomTom = {np.mean(sim / tt):.2f} "
          f"(médiane {np.median(sim / tt):.2f}), corrélation de Pearson r = {r.statistic:.2f} (p = {r.pvalue:.1e})")
    print(f"Temps libre       : rapport moyen sim/TomTom = {np.mean(lib_s / lib_t):.2f}, "
          f"r = {stats.pearsonr(lib_s, lib_t).statistic:.2f}")
    print(f"Congestion (trafic / libre) : simulateur x{np.mean(sim / lib_s):.2f}, TomTom x{np.mean(tt / lib_t):.2f}")


if __name__ == "__main__":
    main()
