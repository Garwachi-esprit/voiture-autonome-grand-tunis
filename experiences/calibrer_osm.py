"""Calibrage de la demande sur le réseau OSM : temps de trajet moyen à 8 h ~ 1,5-1,8 x le temps libre.

Mesure : 40 trajets origine-destination (3 à 15 km) partant à 8 h, trois jours ouvrés, conducteur « GPS »
(Dijkstra recalculé à chaque carrefour sur le trafic actuel). Temps libre = même trajet au plus court, à la
vitesse maximale autorisée, sans attente aux carrefours (définition « free flow » de TomTom).
On cherche par dichotomie le facteur qui multiplie taux_base et amplitude_pointe de la grille.

Usage : python -m experiences.calibrer_osm [--rapide] [--cible 1.65]
Reporter ensuite le facteur trouvé dans config.DEMANDE_OSM["facteur_demande"].
"""
import argparse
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
    return float(sim.mean() / libre.mean()), float(np.median(sim / libre))


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--rapide", action="store_true", help="15 trajets, 1 jour, 4 itérations")
    ap.add_argument("--cible", type=float, default=1.65)
    args = ap.parse_args()
    n, jours, iters = (15, JOURS_OUVRES[:1], 4) if args.rapide else (40, JOURS_OUVRES, 8)

    R = creer_reseau()
    env = TrafficEnv(R)
    rng = np.random.default_rng(2024)
    paires = []
    for _ in range(n):
        o, d = env.tirer_od(rng)
        paires.append((o, d, temps_libre(R, o, d)))
    print(f"{n} trajets, {len(jours)} jour(s) ouvré(s) ; temps libre moyen {np.mean([p[2] for p in paires]):.1f} min")

    plancher, _ = mesurer(R, 0.05, paires, jours, heure=3.0)
    print(f"plancher (3 h du matin, demande quasi nulle) : x{plancher:.2f}  (feux, cédez-le-passage, virages)")
    bas, haut = 0.2, 1.2
    for _ in range(iters):
        f = (bas + haut) / 2
        ratio, med = mesurer(R, f, paires, jours)
        print(f"  facteur {f:.3f} : temps 8 h / temps libre = x{ratio:.2f} (médiane x{med:.2f})")
        bas, haut = (f, haut) if ratio < args.cible else (bas, f)
    f = round((bas + haut) / 2, 3)
    ratio, med = mesurer(R, f, paires, jours)
    print(f"Facteur retenu : {f}  ->  x{ratio:.2f} à 8 h (médiane x{med:.2f}), cible {args.cible}")
    print(f'À reporter dans config.py : DEMANDE_OSM["facteur_demande"] = {f}')


if __name__ == "__main__":
    main()
