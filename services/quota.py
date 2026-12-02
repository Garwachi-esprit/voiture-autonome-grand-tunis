"""Compteur journalier d'appels par service externe (SQLite, data/quotas_api.sqlite).

Chaque appel est compté *avant* d'être envoyé ; au-delà du quota du jour (config.API["quotas_jour"]),
consommer() lève QuotaDepasse et l'appel n'est pas fait. Le jour est le jour UTC (remise à zéro à minuit UTC,
comme les quotas gratuits TomTom / ORS).
"""
import datetime as dt
import sqlite3
import threading

import config

_VERROU = threading.Lock()


class QuotaDepasse(Exception):
    pass


def _connexion(chemin=None):
    chemin = chemin or config.DOSSIER_DATA / config.API["fichier_quotas"]
    chemin.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(chemin, timeout=10)
    c.execute("CREATE TABLE IF NOT EXISTS appels (jour TEXT, service TEXT, nb INTEGER, PRIMARY KEY (jour, service))")
    return c


def _aujourdhui():
    return dt.datetime.now(dt.timezone.utc).date().isoformat()


def consommer(service, n=1, chemin=None):
    """Réserve n appels pour le service ; lève QuotaDepasse si le quota du jour serait dépassé."""
    limite = config.API["quotas_jour"][service]
    jour = _aujourdhui()
    with _VERROU, _connexion(chemin) as c:
        ligne = c.execute("SELECT nb FROM appels WHERE jour = ? AND service = ?", (jour, service)).fetchone()
        nb = ligne[0] if ligne else 0
        if nb + n > limite:
            raise QuotaDepasse(f"quota journalier atteint pour {service} ({nb}/{limite})")
        c.execute("INSERT INTO appels (jour, service, nb) VALUES (?, ?, ?) "
                  "ON CONFLICT (jour, service) DO UPDATE SET nb = nb + ?", (jour, service, n, n))
    return nb + n


def etat(chemin=None):
    """{service: (appels du jour, quota)}"""
    jour = _aujourdhui()
    with _connexion(chemin) as c:
        faits = dict(c.execute("SELECT service, nb FROM appels WHERE jour = ?", (jour,)).fetchall())
    return {s: (faits.get(s, 0), q) for s, q in config.API["quotas_jour"].items()}
