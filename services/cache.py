"""Cache mémoire à durée de vie limitée (config.API["cache_s"], 10 min) pour les appels externes.

Deux requêtes identiques dans les 10 minutes ne coûtent qu'un appel (et une unité de quota). Seules les
réponses réussies sont gardées.
"""
import json
import threading
import time

_DONNEES = {}
_VERROU = threading.Lock()
horloge = time.monotonic          # remplaçable dans les tests


def cle(service, **params):
    return service + ":" + json.dumps(params, sort_keys=True, default=str)


def lire(k):
    import config
    with _VERROU:
        v = _DONNEES.get(k)
        if v is None:
            return None
        t, valeur = v
        if horloge() - t > config.API["cache_s"]:
            del _DONNEES[k]
            return None
        return valeur


def ecrire(k, valeur):
    with _VERROU:
        if len(_DONNEES) > 2000:           # ménage : on retire les plus anciennes
            for vieux in sorted(_DONNEES, key=lambda x: _DONNEES[x][0])[:500]:
                del _DONNEES[vieux]
        _DONNEES[k] = (horloge(), valeur)


def vider():
    with _VERROU:
        _DONNEES.clear()


def memoiser(service, calcul, **params):
    """Renvoie la valeur en cache pour (service, params), sinon calcule, garde et renvoie."""
    k = cle(service, **params)
    v = lire(k)
    if v is None:
        v = calcul()
        ecrire(k, v)
    return v
