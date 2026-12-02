"""Génération de l'historique de trafic (sans agent) pour entraîner l'ANN.

Usage : python -m simulateur.historique [--source grille|osm] [--rapide]
Grille : data/trafic_historique.csv (une ligne par tronçon et par pas d'export).
OSM    : data/trafic_historique_osm.npz (un quart des tronçons tirés au hasard chaque jour, un pas toutes les 5 min).
"""
import argparse

import numpy as np
import pandas as pd

import config
from simulateur.reseau import creer_reseau
from simulateur.demande import generer_journee

PAS_EXPORT = 3  # minutes (on simule à la minute, on exporte une minute sur trois pour limiter la taille)


def table_journee(reseau, j, indice_jour, pas=PAS_EXPORT, h=config.HORIZON_PRED, troncons=None):
    T, E = j.temps.shape
    minutes = np.arange(5, T - h, pas)
    tm = minutes[:, None]
    e = (np.arange(E) if troncons is None else np.asarray(troncons))[None, :]
    E = e.shape[1]
    aval = reseau.ratio_aval_max(j.temps)
    vitesse = reseau.longueur[e] / (j.temps[tm, e] * 60) * 3.6  # km/h
    df = pd.DataFrame({
        "troncon": np.broadcast_to(e, (len(minutes), E)).ravel(),
        "jour": indice_jour,
        "jour_semaine": j.jour_semaine,
        "minute": np.broadcast_to(tm, (len(minutes), E)).ravel(),
        "heure": (np.broadcast_to(tm, (len(minutes), E)) / 60).ravel(),
        "volume": j.volume[tm, e].ravel(),
        "vitesse": vitesse.ravel(),
        "temps_actuel": j.temps[tm, e].ravel(),
        "temps_t_moins_1": j.temps[tm - 1, e].ravel(),
        "temps_t_moins_5": j.temps[tm - 5, e].ravel(),
        "ratio_aval_max": aval[tm, e].ravel(),
        "ratio_aval_max_t_moins_4": aval[tm - 4, e].ravel(),
        "incident": j.incident[tm, e].ravel().astype(int),
        "temps_t_plus_5": j.temps[tm + h, e].ravel(),
    })
    return df


def generer(nb_jours=None, graine0=None):
    nb_jours = nb_jours or config.DONNEES["jours_historique"]
    graine0 = config.DONNEES["graine_jours"] if graine0 is None else graine0
    reseau = creer_reseau()
    osm = config.RESEAU["source"] == "osm"
    rng = np.random.default_rng(config.GRAINE)
    tables = []
    for k in range(nb_jours):
        j = generer_journee(reseau, graine0 + k)
        if osm:   # sous-échantillon de tronçons (sinon ~2,5 M lignes par jour)
            n = int(config.DONNEES["part_troncons"] * reseau.nb_troncons)
            sel = np.sort(rng.choice(reseau.nb_troncons, n, replace=False))
            t = table_journee(reseau, j, k, pas=config.DONNEES["pas_export"], troncons=sel)
            tables.append(t.astype({c: np.float32 for c in t.columns if t[c].dtype == np.float64}))
        else:
            tables.append(table_journee(reseau, j, k))
        del j
        print(f"jour {k + 1}/{nb_jours}", end="\r")
    df = pd.concat(tables, ignore_index=True)
    config.DOSSIER_DATA.mkdir(exist_ok=True)
    if osm:
        chemin = config.DOSSIER_DATA / config.DONNEES["fichier"]
        np.savez_compressed(chemin, **{c: df[c].values for c in df.columns})
    else:
        chemin = config.DOSSIER_DATA / "trafic_historique.csv"
        df.to_csv(chemin, index=False, float_format="%.4f")
    print(f"\n{len(df):,} lignes -> {chemin}")
    return df


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", choices=["grille", "osm"], default=config.RESEAU["source"])
    ap.add_argument("--rapide", action="store_true", help=f"{config.RAPIDE['jours_historique']} jours seulement")
    args = ap.parse_args()
    config.choisir_source(args.source)
    generer(config.RAPIDE["jours_historique"] if args.rapide else None)


if __name__ == "__main__":
    main()
