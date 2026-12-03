"""Correspondance d'un tracé (TomTom / ORS) avec les tronçons du réseau OSM (« map matching » simple).

Les points du tracé sont densifiés (un tous les 20 m) et projetés en UTM. Candidats de chaque point : le tronçon
le plus proche (ox.distance.nearest_edges) et les autres tronçons à moins de 25 m dont le cap suit le sens de
déplacement (sur une route à double sens, (u, v) et (v, u) ont la même géométrie). Le chemin retenu est celui
d'un modèle de Markov caché (Viterbi) : proche du tracé, et dont la distance sur le réseau entre deux points
correspond à la distance parcourue, en ne passant que par des virages autorisés (pas de boucle parasite).
Les points sans candidat (rues résidentielles absentes du graphe) sont « hors réseau ».
"""
import math

import networkx as nx
import numpy as np
from shapely import STRtree
from shapely.geometry import LineString, Point

import config
from simulateur.reseau_osm import _transformateur

SEUIL_M = 25
PAS_M = 20


def _cap(dx, dy):
    return math.degrees(math.atan2(dx, dy)) % 360


def _ecart(a, b):
    d = abs(a - b) % 360
    return min(d, 360 - d)


class Correspondance:
    def __init__(self, reseau):
        import osmnx  # noqa: F401  (vérifie la dépendance)
        self.R = R = reseau
        self.vers_m = _transformateur(True)
        self.lignes = []
        G = nx.MultiDiGraph(crs=config.RESEAU_OSM["crs_projete"])
        for n in range(R.nb_noeuds):
            G.add_node(n, x=float(R.xy[n, 0]), y=float(R.xy[n, 1]))
        for e in range(R.nb_troncons):
            xs, ys = self.vers_m.transform([lon for _, lon in R.geometries[e]], [lat for lat, _ in R.geometries[e]])
            ligne = LineString(list(zip(xs, ys)))
            self.lignes.append(ligne)
            G.add_edge(int(R.u[e]), int(R.v[e]), key=0, geometry=ligne, length=float(R.longueur[e]), id=e)
        self.G = G
        self.arbre = STRtree(self.lignes)

    def projeter(self, points):
        lats, lons = zip(*points)
        xs, ys = self.vers_m.transform(list(lons), list(lats))
        return np.column_stack([xs, ys])

    def _densifier(self, xy):
        out = [xy[0]]
        for a, b in zip(xy[:-1], xy[1:]):
            d = float(np.linalg.norm(b - a))
            for k in range(1, max(1, int(d // PAS_M)) + 1):
                out.append(a + (b - a) * min(k * PAS_M / d, 1.0) if d > 0 else b)
        return np.array(out)

    def troncons(self, points):
        """points [(lat, lon)] -> (liste ordonnée des tronçons empruntés, part de la longueur sur le réseau)."""
        import osmnx as ox
        if len(points) < 2:
            return [], 0.0
        xy = self._densifier(self.projeter(points))
        aretes, dist = ox.distance.nearest_edges(self.G, xy[:, 0], xy[:, 1], return_dist=True)
        n = len(xy)
        seg = np.linalg.norm(np.diff(xy, axis=0), axis=1)
        # Candidats de chaque point : (tronçon, abscisse sur le tronçon, distance au point)
        cands = []
        for i, ((u, v, k), d) in enumerate(zip(aretes, dist)):
            a, b = xy[max(i - 1, 0)], xy[min(i + 1, n - 1)]
            cap_trajet = _cap(*(b - a))
            p = Point(xy[i])
            proches = {self.G.edges[u, v, k]["id"]} if d <= SEUIL_M else set()
            for j in self.arbre.query(p.buffer(SEUIL_M)):
                proches.add(int(j))
            c = []
            for e in proches:
                dd = self.lignes[e].distance(p)
                if dd <= SEUIL_M and _ecart(self._cap_local(e, xy[i]), cap_trajet) < 60:
                    c.append((e, self.lignes[e].project(p), dd))
            cands.append(sorted(c, key=lambda t: t[2])[:6])
        sur = np.array([bool(cands[i]) and bool(cands[i + 1]) for i in range(n - 1)])
        couverture = float(seg[sur].sum() / max(seg.sum(), 1e-9))
        return self._viterbi(cands, seg), couverture

    def _transition(self, c1, c2):
        """Distance sur le réseau entre deux candidats (même tronçon, tronçon suivant, ou un tronçon entre les
        deux), en respectant les virages autorisés ; (None, None) si impossible. Renvoie aussi le tronçon
        intermédiaire éventuel."""
        (e1, s1, _), (e2, s2, _) = c1, c2
        R = self.R
        if e1 == e2:
            return (s2 - s1, None) if s2 >= s1 - 3 else (None, None)
        reste = R.longueur[e1] - s1
        if e2 in self._aval[e1]:
            return reste + s2, None
        for f in R.aval[e1]:
            if e2 in self._aval[f]:
                return reste + R.longueur[f] + s2, f
        return None, None

    def _viterbi(self, cands, seg):
        """Chemin le plus probable (modèle de Markov caché) : émission gaussienne sur la distance au tronçon
        (sigma 10 m), transition exponentielle sur l'écart entre distance réseau et distance parcourue sur le
        tracé (beta 15 m). Quand aucune transition n'est possible (passage hors réseau), la chaîne repart."""
        if not hasattr(self, "_aval"):
            self._aval = [set(a) for a in self.R.aval]
        chemin = []

        def emission(c):
            return -0.5 * (c[2] / 10.0) ** 2

        i, n = 0, len(cands)
        while i < n:
            if not cands[i]:
                i += 1
                continue
            # Nouvelle chaîne à partir du point i
            score = [emission(c) for c in cands[i]]
            retour = []                      # par point : pour chaque candidat, (indice précédent, intermédiaire)
            j, trace = i, 0.0
            while j + 1 < n and cands[j + 1]:
                trace = seg[j]
                nouveau, pred = [], []
                for c2 in cands[j + 1]:
                    meilleur, arg = -np.inf, None
                    for k, c1 in enumerate(cands[j]):
                        if score[k] == -np.inf:
                            continue
                        dist, f = self._transition(c1, c2)
                        if dist is None:
                            continue
                        v = score[k] - abs(dist - trace) / 15.0
                        if v > meilleur:
                            meilleur, arg = v, (k, f)
                    nouveau.append(meilleur + emission(c2) if arg else -np.inf)
                    pred.append(arg)
                if max(nouveau) == -np.inf:
                    break                    # rupture : la chaîne s'arrête au point j
                score = nouveau
                retour.append(pred)
                j += 1
            # Remontée
            k = int(np.argmax(score))
            morceau = [cands[j][k][0]]
            for pas in range(len(retour) - 1, -1, -1):
                k_prec, f = retour[pas][k]
                if f is not None:
                    morceau.append(f)
                morceau.append(cands[i + pas][k_prec][0])
                k = k_prec
            for e in reversed(morceau):
                if not chemin or chemin[-1] != e:
                    chemin.append(int(e))
            i = j + 1
        return chemin

    def fractions(self, points, troncons):
        """Part de chaque tronçon réellement parcourue : le trajet commence et finit en général au milieu d'un
        tronçon, compter le premier et le dernier en entier allonge la longueur reconnue (~10 %)."""
        if not troncons or len(points) < 2:
            return [1.0] * len(troncons)
        xy = self.projeter([points[0], points[-1]])
        e0, e1 = troncons[0], troncons[-1]
        l0, l1 = self.lignes[e0], self.lignes[e1]
        s0 = l0.project(Point(xy[0])) / max(l0.length, 1e-9)
        s1 = l1.project(Point(xy[1])) / max(l1.length, 1e-9)
        fr = [1.0] * len(troncons)
        if len(troncons) == 1:
            fr[0] = max(s1 - s0, 0.0)
        else:
            fr[0], fr[-1] = 1.0 - s0, s1
        return [float(min(max(f, 0.01), 1.0)) for f in fr]

    def _cap_local(self, e, p):
        ligne = self.lignes[e]
        s = ligne.project(Point(p))
        a, b = ligne.interpolate(max(s - 5, 0)), ligne.interpolate(min(s + 5, ligne.length))
        return _cap(b.x - a.x, b.y - a.y)

    def distance_au_trace(self, points_trace, geometrie_lonlat):
        """Distance (m) entre un tracé [(lat, lon)] et une géométrie GeoJSON (Point / LineString en lon, lat)."""
        trace = LineString(self.projeter(points_trace)) if len(points_trace) > 1 else Point(self.projeter(points_trace)[0])
        coords = geometrie_lonlat["coordinates"]
        if geometrie_lonlat["type"] == "Point":
            coords = [coords]
        xy = self.projeter([(la, lo) for lo, la in coords])
        geom = Point(xy[0]) if len(xy) == 1 else LineString(xy)
        return float(trace.distance(geom))
