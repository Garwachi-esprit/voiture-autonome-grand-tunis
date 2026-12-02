"""Entraînement des agents qui combinent ANN + RL, pour plusieurs graines.

Usage : python -m experiences.entrainer [--source grille|osm] [--rapide] [--graines 0 1 2] [--episodes 3000]
                                       [--agents dqn_ann d3qn_ann d3qnr_ann]
--rapide : 1 graine, quelques dizaines d'épisodes (vérification que tout tourne, pas un vrai entraînement).
(les agents sans ANN, qlearning dqn d3qnr, restent disponibles avec --agents)
Modèles -> resultats/modeles/, courbes de récompense -> resultats/courbes_<agent>_g<graine>.json
"""
import argparse
import json
import time

import config
from simulateur.reseau import creer_reseau
from simulateur.env import TrafficEnv
from prediction.ann import PredicteurANN
from agents.qlearning import QLearning
from agents.dqn import creer_dqn

AGENTS = {
    "qlearning": None,
    "dqn": dict(utilise_ann=False, d3qn=False),
    "dqn_ann": dict(utilise_ann=True, d3qn=False),
    "d3qn_ann": dict(utilise_ann=True, d3qn=True),
    "d3qnr": dict(utilise_ann=False, d3qn=True, residuel=True),
    "d3qnr_ann": dict(utilise_ann=True, d3qn=True, residuel=True),
}


AGENTS_ANN_RL = ["dqn_ann", "d3qn_ann", "d3qnr_ann"]   # solutions retenues : ANN + RL


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--graines", type=int, nargs="+", default=config.EVALUATION["graines"])
    ap.add_argument("--episodes", type=int, default=None)
    ap.add_argument("--agents", nargs="+", default=AGENTS_ANN_RL)
    ap.add_argument("--source", choices=["grille", "osm"], default=config.RESEAU["source"])
    ap.add_argument("--rapide", action="store_true")
    args = ap.parse_args()
    config.choisir_source(args.source)
    if args.rapide:
        args.graines, args.episodes = config.RAPIDE["graines"], config.RAPIDE["episodes"]
    if args.source == "osm" and "qlearning" in args.agents:
        raise SystemExit("Q-learning tabulaire impossible sur le réseau réel (table N x N x 24 x K trop grande)")

    reseau = creer_reseau()
    ann = PredicteurANN.charger(config.DOSSIER_MODELES / "ann.pt")
    config.DOSSIER_MODELES.mkdir(parents=True, exist_ok=True)
    for g in args.graines:
        for nom in args.agents:
            env = TrafficEnv(reseau, predicteur=ann, graine=g)
            t0 = time.time()
            print(f"\n=== {nom} | graine {g} ===")
            if nom == "qlearning":
                ag = QLearning(reseau.nb_noeuds, graine=g)
                courbe = ag.entrainer(env, episodes=args.episodes and args.episodes * 6,
                                      callback=lambda ep, r: print(f"  ep {ep:6d}  récompense moy {r:7.2f}"))
                ag.sauvegarder(config.DOSSIER_MODELES / f"qlearning_g{g}.npy")
            else:
                ag = creer_dqn(env, graine=g, **AGENTS[nom])
                courbe = ag.entrainer(env, episodes=args.episodes, callback=lambda ep, r, arr, eps: print(
                    f"  ep {ep:5d}  récompense moy {r:7.2f}  arrivée {arr:5.1%}  eps {eps:.3f}"))
                print(f"  {len(courbe)} épisodes, récompense moyenne des 20 derniers : {sum(courbe[-20:]) / len(courbe[-20:]):.2f}")
                ag.sauvegarder(config.DOSSIER_MODELES / f"{nom}_g{g}.pt")
            with open(config.DOSSIER_RESULTATS / f"courbes_{nom}_g{g}.json", "w") as f:
                json.dump(courbe, f)
            print(f"  terminé en {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
