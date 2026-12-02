"""Calibrage de la demande sur le réseau OSM : congestion à 8 h (temps de trajet / temps libre) = cible.

Mesure : trajets partant à 8 h, trois jours ouvrés, conducteur « GPS » (Dijkstra recalculé à chaque carrefour
sur le trafic actuel). Temps libre = même trajet au plus court, à la vitesse fluide (limite x facteur_vitesse),
sans attente aux carrefours (définition « free flow » de TomTom). Cible par défaut 1,42 : la congestion
mesurée par TomTom à 8 h sur les 20 trajets de validation.
--paires aleatoires : 40 trajets tirés au hasard (3 à 15 km), critère = temps moyen / temps libre moyen.
On cherche par dichotomie le facteur qui multiplie taux_base et amplitude_pointe de la grille.
--paires tomtom : les 20 trajets de data/calibration_tomtom.json, critère = moyenne des rapports par trajet
(le chiffre « Congestion » affiché par experiences/valider_tomtom.py), pour se caler sur TomTom.

Usage : python -m experiences.calibrer_osm [--rapide] [--cible 1.42] [--paires aleatoires|tomtom]
Reporter ensuite le facteur trouvé dans config.DEMANDE_OSM["facteur_demande"].
"""
import argparse
import json
import sys

import numpy as np

import config

config.choisir_source("osm")
from simulateur.reseau import creer_reseau            # noqa: E402
from simulateur.env import TrafficEnv                 # noqa: E402
from agents.baselines import DijkstraRecalcul         # noqa: E402
from agents.commun import executer_episode            # noqa: E402

JOURS_OUVRES = [700, 701, 702]       # graines dont jour_semaine = graine % 7 est lundi, mardi, mercredi


def temps_libre(R, o, d):
    ch = R.plus_court_chemin_virages(R.t_libre, o, d, avec_virages=False)
    return float(R.t_libre[ch].sum())


def mesurer(R, facteur, paires, jours, heure=8.0):
    orig = config._ORIGINAUX["DEMANDE"]
    config.DEMANDE.update(taux_base=orig["taux_base"] * facteur, amplitude_pointe=orig["amplitude_pointe"] * facteur)
    env = TrafficEnv(R, jours=jours)
    gps = DijkstraRecalcul("actuel")
    sim, libre = [], []
    for j in jours:
        for o, d, tl in paires:
            r = executer_episode(env, gps, o, d, heure, j)
            sim.append(r["temps"])
            libre.append(tl)
    sim, libre = np.array(sim), np.array(libre)
    return float(sim.mean() / libre.mean()), float(np.median(sim / libre)), float(np.mean(sim / libre))


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--rapide", action="store_true", help="15 trajets, 1 jour, 4 itérations")
    ap.add_argument("--cible", type=float, default=1.42)
    ap.add_argument("--paires", choices=["aleatoires", "tomtom"], default="tomtom")
    args = ap.parse_args()
    n, jours, iters = (15, JOURS_OUVRES[:1], 4) if args.rapide else (40, JOURS_OUVRES, 8)

    R = creer_reseau()
    paires = []
    if args.paires == "tomtom":
        trajets = json.loads((config.DOSSIER_DATA / "calibration_tomtom.json").read_text(encoding="utf-8"))["trajets"]
        paires = [(t["noeud_o"], t["noeud_d"], temps_libre(R, t["noeud_o"], t["noeud_d"])) for t in trajets][:n]
        critere = 2      # moyenne des rapports par trajet, comme valider_tomtom
    else:
        env = TrafficEnv(R)
        rng = np.random.default_rng(2024)
        for _ in range(n):
            o, d = env.tirer_od(rng)
            paires.append((o, d, temps_libre(R, o, d)))
        critere = 0      # temps moyen / temps libre moyen
    print(f"{len(paires)} trajets ({args.paires}), {len(jours)} jour(s) ouvré(s) ; "
          f"temps libre moyen {np.mean([p[2] for p in paires]):.1f} min")

    plancher = mesurer(R, 0.05, paires, jours, heure=3.0)[critere]
    print(f"plancher (3 h du matin, demande quasi nulle) : x{plancher:.2f}  (feux, cédez-le-passage, virages)")
    bas, haut = 0.2, 1.2
    for _ in range(iters):
        f = (bas + haut) / 2
        m = mesurer(R, f, paires, jours)
        ratio = m[critere]
        print(f"  facteur {f:.3f} : temps 8 h / temps libre = x{ratio:.2f} (médiane x{m[1]:.2f})")
        bas, haut = (f, haut) if ratio < args.cible else (bas, f)
    f = round((bas + haut) / 2, 3)
    m = mesurer(R, f, paires, jours)
    print(f"Facteur retenu : {f}  ->  x{m[critere]:.2f} à 8 h (médiane x{m[1]:.2f}, temps moyen / temps libre "
          f"moyen x{m[0]:.2f}), cible {args.cible}")
    print(f'À reporter dans config.py : DEMANDE_OSM["facteur_demande"] = {f}')


if __name__ == "__main__":
    main()
