"""Réseau routier réel du Grand Tunis (OpenStreetMap), avec la même interface que simulateur.reseau.Reseau.

Construction (une seule fois, résultat mis en cache dans data/grand_tunis.graphml) :
  1. téléchargement osmnx des routes autoroute..tertiaire (+ bretelles) des 4 gouvernorats ;
  2. relevé des feux / stops / cédez-le-passage OSM (noeuds highway=traffic_signals|stop|give_way) ;
  3. simplification, projection UTM, consolidation des carrefours (~15 m) ;
  4. un seul tronçon par couple (u, v) (le plus court), au plus K routes sortantes par carrefour ;
  5. plus grande composante fortement connexe *en tenant compte des virages* (demi-tours interdits) :
     depuis n'importe quel tronçon, on peut atteindre n'importe quel autre en respectant le code de la route ;
  6. vitesse, voies et capacité par classe quand OSM ne les renseigne pas.

Les actions d'un agent sont les routes sortantes du carrefour, triées par cap (sens horaire depuis le nord)
et complétées jusqu'à K avec None (masquées). Le virage est déduit de l'angle entre le cap d'arrivée et le cap
de départ : tout droit (< 30°), à droite, à gauche, demi-tour (masqué sauf impasse).

Usage : python -m simulateur.reseau_osm [--forcer]   (construction + vérification Bab Bhar -> aéroport)
"""
import argparse
import heapq
import math
import re
import time
from collections import Counter, OrderedDict

import numpy as np
import networkx as nx
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

import config
from simulateur.reseau import Reseau

P = config.RESEAU_OSM
ORDRE_CLASSES = ["motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link",
                 "secondary", "secondary_link", "tertiary", "tertiary_link"]
RANG = {c: i for i, c in enumerate(ORDRE_CLASSES)}
TOUT_DROIT, DROITE, GAUCHE, DEMI_TOUR = 0, 1, 2, 3
NOMS_VIRAGE = {TOUT_DROIT: "tout droit", DROITE: "à droite", GAUCHE: "à gauche", DEMI_TOUR: "demi-tour"}
LIEUX_TEST = {"Bab Bhar": (36.7995, 10.1797), "Aéroport Tunis-Carthage": (36.8478, 10.2179)}


# ============================================================ outils
def _liste(v):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return []
    if isinstance(v, (list, tuple, set)):
        return [x for x in v if x is not None]
    return [v]


def _classe(highway):
    """Classe la plus importante parmi les valeurs (un tronçon simplifié peut fusionner plusieurs voies OSM)."""
    vals = [h for h in _liste(highway) if h in RANG]
    return min(vals, key=RANG.get) if vals else "tertiary"


def _nombres(v):
    out = []
    for x in _liste(v):
        for morceau in str(x).split(";"):
            m = re.search(r"\d+(\.\d+)?", morceau)
            if m:
                n = float(m.group())
                out.append(n * 1.609 if "mph" in morceau else n)
    return out


def _vitesse(maxspeed, classe):
    s = " ".join(str(x) for x in _liste(maxspeed)).lower()
    vals = _nombres(maxspeed)
    if vals:
        return float(np.clip(np.mean(vals), 20, 130))
    if "motorway" in s:
        return 110.0
    if "rural" in s:
        return 90.0
    if "urban" in s:
        return 50.0
    return float(P["vitesse_kmh"][classe])


def _voies_par_sens(lanes, classe, sens_unique):
    vals = _nombres(lanes)
    if not vals:
        return P["voies"][classe]
    total = int(round(max(vals)))
    return max(1, total if sens_unique else total // 2)


def _cap(dx, dy):
    """Cap en degrés, sens horaire depuis le nord."""
    return math.degrees(math.atan2(dx, dy)) % 360


def caps_geometrie(ligne, longueur_cap=P["longueur_cap_m"]):
    """(cap au départ, cap à l'arrivée) d'une LineString en mètres, mesurés sur les premiers / derniers mètres."""
    L = ligne.length
    if L < 1e-6:
        return 0.0, 0.0
    d = min(longueur_cap, L)
    a, b = ligne.interpolate(0), ligne.interpolate(d)
    c, e = ligne.interpolate(L - d), ligne.interpolate(L)
    return _cap(b.x - a.x, b.y - a.y), _cap(e.x - c.x, e.y - c.y)


def type_virage(cap_arrivee, cap_depart, retour_meme_noeud):
    if retour_meme_noeud:
        return DEMI_TOUR
    delta = (cap_depart - cap_arrivee + 540) % 360 - 180        # dans [-180, 180) ; > 0 : vers la droite
    if abs(delta) >= P["angle_demi_tour"]:
        return DEMI_TOUR
    if abs(delta) < P["angle_tout_droit"]:
        return TOUT_DROIT
    return DROITE if delta > 0 else GAUCHE


def _transformateur(vers_projete=True):
    from pyproj import Transformer
    a, b = ("EPSG:4326", P["crs_projete"]) if vers_projete else (P["crs_projete"], "EPSG:4326")
    return Transformer.from_crs(a, b, always_xy=True)


def chemin_cache():
    return config.DOSSIER_DATA / P["fichier"]


# ============================================================ construction (téléchargement OSM)
def _filtre_overpass():
    classes = "|".join(P["classes"])
    return (f'["highway"~"^({classes})(_link)?$"]["area"!~"yes"]["access"!~"private|no"]'
            f'["motor_vehicle"!~"no"]["service"!~"parking|parking_aisle|driveway"]')


def construire_graphe(forcer=False):
    """Télécharge et prépare le graphe ; écrit data/grand_tunis.graphml. Renvoie le chemin."""
    import osmnx as ox
    from shapely.geometry import LineString
    from shapely.ops import transform

    fichier = chemin_cache()
    if fichier.exists() and not forcer:
        return fichier
    config.DOSSIER_DATA.mkdir(exist_ok=True)
    ox.settings.cache_folder = str(config.DOSSIER_DATA / "cache_osmnx")
    ox.settings.use_cache = True
    ox.settings.log_console = False
    ox.settings.requests_timeout = 600
    t0 = time.time()
    print("Téléchargement OSM (Overpass) :", ", ".join(P["lieux"]))
    G = ox.graph_from_place(P["lieux"], network_type="drive", custom_filter=_filtre_overpass(),
                            simplify=False, retain_all=True, truncate_by_edge=True)
    print(f"  brut : {G.number_of_nodes():,} noeuds, {G.number_of_edges():,} arcs ({time.time() - t0:.0f} s)")

    # Signalisation OSM : relevée avant la simplification (un feu peut être sur un noeud intermédiaire)
    vers_m = _transformateur(True)
    signalisation = []
    for _, d in G.nodes(data=True):
        hw = " ".join(str(x) for x in _liste(d.get("highway")))
        typ = "feu" if "traffic_signals" in hw else "stop" if "stop" in hw else "cedez" if "give_way" in hw else None
        if typ:
            x, y = vers_m.transform(d["x"], d["y"])
            signalisation.append((x, y, typ))
    print(f"  signalisation OSM : {Counter(s[2] for s in signalisation)}")

    G = ox.simplify_graph(G)
    Gp = ox.project_graph(G, to_crs=P["crs_projete"])
    Gc = ox.consolidate_intersections(Gp, tolerance=P["tolerance_consolidation_m"], rebuild_graph=True,
                                      dead_ends=False, reconnect_edges=True)
    print(f"  consolidé : {Gc.number_of_nodes():,} noeuds, {Gc.number_of_edges():,} arcs")

    # Un seul arc par (u, v) : le plus court. Attributs normalisés.
    pos = {n: (d["x"], d["y"]) for n, d in Gc.nodes(data=True)}
    aretes = {}
    for u, v, d in Gc.edges(data=True):
        if u == v:
            continue
        geom = d.get("geometry") or LineString([pos[u], pos[v]])
        longueur = max(float(d.get("length", geom.length)), 1.0)
        if (u, v) in aretes and aretes[(u, v)]["length"] <= longueur:
            continue
        classe = _classe(d.get("highway"))
        sens_unique = any(str(x).lower() in ("true", "yes", "1") for x in _liste(d.get("oneway")))
        voies = _voies_par_sens(d.get("lanes"), classe, sens_unique)
        noms = [str(x) for x in _liste(d.get("name"))]
        aretes[(u, v)] = {
            "length": longueur, "classe": classe, "geometry": geom, "oneway": sens_unique,
            "nom": " / ".join(dict.fromkeys(noms)), "ref": " / ".join(dict.fromkeys(str(x) for x in _liste(d.get("ref")))),
            "vitesse_kmh": _vitesse(d.get("maxspeed"), classe), "voies": voies,
            "capacite": float(voies * P["capacite_voie"][classe]),
        }

    # Au plus K routes sortantes : on garde les plus importantes (classe, puis la plus longue)
    K = P["k_max_actions"]
    par_noeud = {}
    for (u, v), a in aretes.items():
        par_noeud.setdefault(u, []).append((RANG[a["classe"]], -a["length"], v))
    retirees = 0
    for u, lst in par_noeud.items():
        if len(lst) > K:
            for _, _, v in sorted(lst)[K:]:
                del aretes[(u, v)]
                retirees += 1
    if retirees:
        print(f"  {retirees} routes sortantes retirées (carrefours à plus de {K} sorties)")

    # Plus grande composante fortement connexe en respectant les virages (graphe des tronçons)
    cles = list(aretes)
    caps = {k: caps_geometrie(aretes[k]["geometry"]) for k in cles}
    sortants = {}
    for k in cles:
        sortants.setdefault(k[0], []).append(k)
    LG = nx.DiGraph()
    LG.add_nodes_from(cles)
    for k in cles:
        u, v = k
        suivants = sortants.get(v, [])
        types = [(f, type_virage(caps[k][1], caps[f][0], f[1] == u)) for f in suivants]
        ok = [f for f, t in types if t != DEMI_TOUR]
        for f in (ok or [f for f, _ in types]):     # demi-tour autorisé seulement en impasse
            LG.add_edge(k, f)
    comp = max(nx.strongly_connected_components(LG), key=len)
    aretes = {k: aretes[k] for k in cles if k in comp}
    noeuds = sorted({n for k in aretes for n in k})
    print(f"  composante connexe (virages respectés) : {len(noeuds):,} carrefours, {len(aretes):,} tronçons")

    # Contrôle des carrefours : feu / stop / cédez OSM à moins de rayon_signalisation_m
    arbre = cKDTree(np.array([s[:2] for s in signalisation])) if signalisation else None
    controle = {}
    for n in noeuds:
        types = set()
        if arbre is not None:
            types = {signalisation[i][2] for i in arbre.query_ball_point(pos[n], P["rayon_signalisation_m"])}
        controle[n] = next((t for t in ("feu", "stop", "cedez") if t in types), "")

    # Graphe final en lon/lat (format osmnx), attributs supplémentaires conservés
    vers_ll = _transformateur(False)
    H = nx.MultiDiGraph(crs="epsg:4326")
    for n in noeuds:
        lon, lat = vers_ll.transform(*pos[n])
        H.add_node(n, x=lon, y=lat, x_m=pos[n][0], y_m=pos[n][1], controle_osm=controle[n])
    for (u, v), a in aretes.items():
        geom_ll = transform(lambda x, y, z=None: vers_ll.transform(x, y), a["geometry"])
        H.add_edge(u, v, key=0, **{**a, "geometry": geom_ll})
    ox.save_graphml(H, fichier)
    print(f"  -> {fichier} ({time.time() - t0:.0f} s)")
    return fichier


# ============================================================ coûts libres à la demande
class CoutsLibres:
    """cout[e, j] = temps libre minimal pour rejoindre la destination j après avoir parcouru le tronçon e
    (virages respectés). Calculé par destination à la demande (cache LRU) : une matrice complète ne tiendrait
    pas en mémoire sur le réseau réel."""

    def __init__(self, fonction, taille_cache=512):
        self.fonction, self.taille = fonction, taille_cache
        self._cache = OrderedDict()

    def colonne(self, j):
        j = int(j)
        if j in self._cache:
            self._cache.move_to_end(j)
            return self._cache[j]
        col = self.fonction(j)
        self._cache[j] = col
        if len(self._cache) > self.taille:
            self._cache.popitem(last=False)
        return col

    def __getitem__(self, cle):
        i, j = cle
        return self.colonne(j)[i]


# ============================================================ réseau
class ReseauOSM(Reseau):
    """Graphe réel. Mêmes attributs et méthodes que Reseau (grille) :
    troncons, sortants, t_libre, capacite, longueur, u, v, coords, controle, type_arrivee, feu_vert, feu_debut,
    prio_entrants, delai_fixe, delai_max, aval, cout_libre[i, j], cout_vers, plus_court_chemin, manoeuvre...
    En plus : nb_actions (K), geometries (tracé réel lat/lon de chaque tronçon), virages, masque_sortie,
    noeud_proche, plus_court_chemin_virages (Dijkstra sur les tronçons, virages et demi-tours respectés)."""

    source = "osm"

    def __init__(self, graine=config.GRAINE, fichier=None, p=config.CARREFOURS):
        import osmnx as ox
        rng = np.random.default_rng(graine)
        fichier = fichier or construire_graphe()
        G = ox.load_graphml(fichier, node_dtypes={"x_m": float, "y_m": float, "controle_osm": str},
                            edge_dtypes={"vitesse_kmh": float, "voies": int, "capacite": float,
                                         "classe": str, "nom": str, "ref": str})
        self.K = self.nb_actions = int(P["k_max_actions"])
        osm_ids = sorted(G.nodes)
        idx = {n: i for i, n in enumerate(osm_ids)}
        self.nb_noeuds = len(osm_ids)
        self.osm_ids = osm_ids
        self.coords = {idx[n]: (G.nodes[n]["y"], G.nodes[n]["x"]) for n in osm_ids}
        self.xy = np.array([(G.nodes[n]["x_m"], G.nodes[n]["y_m"]) for n in osm_ids])
        self.lignes = self.colonnes = None   # pas de grille

        # Sens « vers le centre » : distance au pôle d'attraction le plus proche
        vers_m = _transformateur(True)
        centres = np.array([vers_m.transform(lon, lat) for lat, lon in P["centres"].values()])
        d_centre = np.min(np.linalg.norm(self.xy[:, None, :] - centres[None, :, :], axis=2), axis=1)

        # Tronçons
        self.troncons, self.geometries = [], []
        self.G = nx.DiGraph()
        self.G.add_nodes_from(range(self.nb_noeuds))
        aretes = sorted(((idx[u], idx[v], d) for u, v, d in G.edges(data=True)), key=lambda t: (t[0], t[1]))
        cap_debut, cap_fin = [], []
        for u, v, d in aretes:
            geom = d["geometry"]
            ligne_m = _projeter_ligne(geom, vers_m)
            c0, c1 = caps_geometrie(ligne_m)
            cap_debut.append(c0)
            cap_fin.append(c1)
            longueur = float(d["length"])
            classe = d["classe"]
            # Vitesse réellement pratiquée en trafic fluide : limite OSM x facteur (calé sur TomTom)
            vitesse = float(d["vitesse_kmh"]) * P["facteur_vitesse"]
            dv = d_centre[v] - d_centre[u]
            sens = -1 if dv > 0.3 * longueur else (1 if dv < -0.3 * longueur else 0)
            axe = classe in P["classes_axe"]
            e = len(self.troncons)
            self.troncons.append({
                "id": e, "u": u, "v": v, "direction": None, "longueur": longueur,
                "vitesse_libre": vitesse, "capacite": float(d["capacite"]),
                "voies": int(d["voies"]), "t_libre": longueur / (vitesse / 3.6) / 60,
                "axe": axe, "classe": classe, "nom": d.get("nom", "") or "", "ref": d.get("ref", "") or "",
                "sens_centre": sens, "sens_unique": bool(d.get("oneway", False)),
                "attractivite": float(rng.uniform(0.8, 1.2) * (1.15 if axe else 1.0)),
            })
            self.geometries.append([(lat, lon) for lon, lat in geom.coords])
            self.G.add_edge(u, v, id=e, longueur=longueur)
        self.nb_troncons = E = len(self.troncons)
        self.cap_debut, self.cap_fin = np.array(cap_debut), np.array(cap_fin)
        self.t_libre = np.array([t["t_libre"] for t in self.troncons])
        self.capacite = np.array([t["capacite"] for t in self.troncons], dtype=float)
        self.longueur = np.array([t["longueur"] for t in self.troncons])
        self.u = np.array([t["u"] for t in self.troncons])
        self.v = np.array([t["v"] for t in self.troncons])
        self.rang = np.array([RANG[t["classe"]] for t in self.troncons])
        self.horizontal = None
        self._arete = {(int(a), int(b)): e for e, (a, b) in enumerate(zip(self.u, self.v))}

        # Actions : routes sortantes triées par cap, complétées par None jusqu'à K
        self.sortants = {n: [] for n in range(self.nb_noeuds)}
        for e in range(E):
            self.sortants[int(self.u[e])].append(e)
        for n, lst in self.sortants.items():
            lst.sort(key=lambda e: self.cap_debut[e])
            assert len(lst) <= self.K
            for a, e in enumerate(lst):
                self.troncons[e]["direction"] = a
            self.sortants[n] = lst + [None] * (self.K - len(lst))
        self.entrants = {n: [] for n in range(self.nb_noeuds)}
        for e in range(E):
            self.entrants[int(self.v[e])].append(e)

        # Virages : virages[e, a] = type du virage pour passer de e à la route a du carrefour d'arrivée (-1 : aucune)
        self.virages = np.full((E, self.K), -1, dtype=np.int8)
        for e in range(E):
            for a, f in enumerate(self.sortants[int(self.v[e])]):
                if f is not None:
                    self.virages[e, a] = type_virage(self.cap_fin[e], self.cap_debut[f], self.v[f] == self.u[e])
        # Demi-tour masqué, sauf s'il n'y a pas d'autre issue (impasse)
        valide = self.virages >= 0
        self.sortie_autorisee = valide & (self.virages != DEMI_TOUR)
        impasse = ~self.sortie_autorisee.any(axis=1)
        self.sortie_autorisee[impasse] = valide[impasse]

        self._regler_carrefours_osm(G, osm_ids, rng, p)
        self._preparer_matrices()
        # Transitions autorisées e -> f et ralentissement du virage (graphe des tronçons)
        tr = [(e, self.sortants[int(self.v[e])][a]) for e in range(E) for a in np.flatnonzero(self.sortie_autorisee[e])]
        self._tr_e = np.array([a for a, _ in tr])
        self._tr_f = np.array([b for _, b in tr])
        self._tr_ralenti = np.array([self.manoeuvre(a, b)[1] for a, b in tr])
        poids_libre = self.t_libre + self.delai_fixe
        self.cout_libre = CoutsLibres(lambda j: self.couts_apres_troncons(poids_libre, j))
        # Borne de normalisation : plus grand coût libre observé vers 25 destinations tirées au hasard
        self.cout_libre_max = 0.0
        for j in rng.choice(self.nb_noeuds, size=min(25, self.nb_noeuds), replace=False):
            c = self.cout_libre.colonne(j)
            self.cout_libre_max = max(self.cout_libre_max, float(c[np.isfinite(c)].max()))
        # aval[e] = tronçons dans lesquels e se déverse (sorties autorisées depuis e) ; amont = l'inverse
        self.aval = [[self.sortants[int(self.v[e])][a] for a in np.flatnonzero(self.sortie_autorisee[e])]
                     for e in range(E)]
        self.amont_liste = [[] for _ in range(E)]
        for e, fs in enumerate(self.aval):
            for f in fs:
                self.amont_liste[f].append(e)
        self._aval_idx = np.full((E, self.K), E, dtype=np.int64)     # E = colonne de 1 (pas d'aval)
        for e, fs in enumerate(self.aval):
            self._aval_idx[e, :len(fs)] = fs
        self._arbre = cKDTree(self.xy)
        self._xy_min, self._xy_ech = self.xy.min(0), np.maximum(self.xy.max(0) - self.xy.min(0), 1.0)

    # ------------------------------------------------------------ carrefours
    def _regler_carrefours_osm(self, G, osm_ids, rng, p):
        """Feu (OSM, sinon repli : croisement de deux routes principales), stop (OSM) ou cédez-le-passage.

        Aux carrefours sans feu, la route d'arrivée la plus importante (et celles dans son alignement) est
        prioritaire ; les autres attendent un créneau comme au stop de la grille. Un noeud qui n'est qu'un
        coude de la route (2 voisins au plus) n'a pas de contrôle.
        """
        cycle = p["feu_cycle_s"]
        self.controle = []
        E = self.nb_troncons
        self.type_arrivee = np.zeros(E, int)     # 0 aucun, 1 feu, 2 stop / cédez, 3 prioritaire
        self.feu_vert = np.zeros(E)
        self.feu_debut = np.zeros(E)
        self.stop_base_s = np.zeros(E)
        self.prio_entrants = [[] for _ in range(E)]
        delai_s = np.zeros(E)
        cl_repli = {c for c in P["classes_feu_repli"]}
        for n in range(self.nb_noeuds):
            entrants = self.entrants[n]
            voisins = {int(self.u[e]) for e in entrants} | {int(self.v[e]) for e in self.sortants[n] if e is not None}
            osm = G.nodes[osm_ids[n]].get("controle_osm", "") or ""
            if len(voisins) <= 2 and osm != "feu":
                self.controle.append({"type": "aucun", "source": "geometrie"})
                continue
            # Axe prioritaire : l'arrivée de meilleure classe ; on lui associe les arrivées alignées (± 30°)
            principal = min(entrants, key=lambda e: (self.rang[e], -self.longueur[e]))
            axe_cap = self.cap_fin[principal] % 180

            def aligne(e):
                d = abs(self.cap_fin[e] % 180 - axe_cap)
                return min(d, 180 - d) < P["angle_tout_droit"]
            groupe_a = [e for e in entrants if aligne(e)]
            groupe_b = [e for e in entrants if not aligne(e)]
            typ, source = osm, "osm"
            if not typ:
                # Repli : feu si deux routes principales / secondaires d'axes différents se croisent
                cl = lambda e: self.troncons[e]["classe"].replace("_link", "") in cl_repli
                typ = "feu" if any(map(cl, groupe_a)) and any(map(cl, groupe_b)) else "cedez"
                source = "repli" if typ == "feu" else "regle"
            if typ == "feu" and groupe_b:
                rang_a = min(self.rang[e] for e in groupe_a)
                rang_b = min(self.rang[e] for e in groupe_b)
                part_a = p["feu_vert_axe"] if rang_a < rang_b else 0.5
                ct = {"type": "feu", "source": source, "cycle": cycle, "vert_h": part_a,
                      "decalage": float(rng.uniform(0, cycle))}
                for e in entrants:
                    dans_a = e in groupe_a
                    vert = (part_a if dans_a else 1 - part_a) * cycle
                    self.type_arrivee[e] = 1
                    self.feu_vert[e] = vert
                    self.feu_debut[e] = (ct["decalage"] + (0 if dans_a else part_a * cycle)) % cycle
                    rouge = cycle - vert
                    delai_s[e] = rouge ** 2 / (2 * cycle) + p["feu_perte_s"] * rouge / cycle
            elif typ == "feu":
                # Feu sur une seule direction (passage piéton) : rouge court
                ct = {"type": "feu", "source": source, "cycle": cycle, "vert_h": 0.75,
                      "decalage": float(rng.uniform(0, cycle))}
                for e in entrants:
                    self.type_arrivee[e] = 1
                    self.feu_vert[e] = 0.75 * cycle
                    self.feu_debut[e] = ct["decalage"]
                    rouge = 0.25 * cycle
                    delai_s[e] = rouge ** 2 / (2 * cycle) + p["feu_perte_s"] * rouge / cycle
            else:
                ct = {"type": typ, "source": source}
                base = p["stop_base_s"] if typ == "stop" else P["cedez_base_s"]
                for e in groupe_a:
                    self.type_arrivee[e] = 3
                for e in groupe_b:
                    self.type_arrivee[e] = 2
                    self.prio_entrants[e] = list(groupe_a)
                    self.stop_base_s[e] = base
                    delai_s[e] = base
            self.controle.append(ct)
        self.delai_fixe = delai_s / 60
        self.delai_max = (cycle + p["feu_perte_s"] + p["stop_attente_max_s"]) / 60

    def delais_moyens(self, volume, capacite, p=config.CARREFOURS):
        """Comme la grille, avec l'arrêt de base propre à chaque tronçon (stop 6 s, cédez 3 s)."""
        d = np.broadcast_to(self.delai_fixe, volume.shape).copy()
        x = volume / np.maximum(capacite, 1e-6)
        for e in np.flatnonzero(self.type_arrivee == 2):
            xp = np.minimum(x[:, self.prio_entrants[e]].max(axis=1), 1.5) if self.prio_entrants[e] else 0
            d[:, e] = np.minimum(self.stop_base_s[e] + p["stop_coef_s"] * xp ** 2, p["stop_attente_max_s"]) / 60
        return d

    # ------------------------------------------------------------ virages
    def virage(self, e_in, e_out):
        return int(self.virages[e_in, self.troncons[e_out]["direction"]])

    def masque_sortie(self, e_in, noeud):
        """Routes autorisées au carrefour `noeud` en arrivant par e_in (None au départ : toutes)."""
        if e_in is None:
            return np.array([e is not None for e in self.sortants[noeud]])
        return self.sortie_autorisee[e_in].copy()

    def manoeuvre(self, e_in, e_out, pv=config.VIRAGES, ps=config.SECURITE):
        """(type, ralentissement en minutes, points de risque hors incident), comme sur la grille."""
        if e_in is None:
            return "départ", 0.0, 0
        t = self.virage(e_in, e_out)
        ctrl = self.controle[self.v[e_in]]["type"]
        if t == TOUT_DROIT:
            s, r = 0, 0
        elif t == DROITE:
            s, r = pv["droite_s"], ps["droite"]
        else:   # à gauche ou demi-tour (impasse) : on coupe le flux d'en face
            s = pv["gauche_s"] * (1.5 if t == DEMI_TOUR else 1)
            r = ps["gauche_feu"] if ctrl == "feu" else ps["gauche_sans_feu"]
        if ctrl == "aucun":       # simple coude de la route : pas de trafic à couper
            r = 0
        if self.type_arrivee[e_in] == 2:
            r += ps["sortie_stop"]
        return NOMS_VIRAGE[t], s / 60, r

    # ------------------------------------------------------------ plus courts chemins
    def _preparer_matrices(self):
        """Structure CSR calculée une fois : changer les poids ne demande qu'une permutation."""
        N, E = self.nb_noeuds, self.nb_troncons
        for nom, (a, b) in {"_m": (self.u, self.v), "_mt": (self.v, self.u)}.items():
            m = csr_matrix((np.arange(1, E + 1, dtype=float), (a, b)), shape=(N, N))
            m.sort_indices()
            setattr(self, nom, (m.indices.copy(), m.indptr.copy(), m.data.astype(int) - 1))

    def _csr(self, poids, nom):
        ind, ptr, perm = getattr(self, nom)
        # poids nuls interdits dans une matrice creuse (l'arc disparaîtrait) : plancher minuscule
        return csr_matrix((np.maximum(np.asarray(poids, float)[perm], 1e-9), ind, ptr),
                          shape=(self.nb_noeuds, self.nb_noeuds))

    def matrice(self, poids):
        return self._csr(poids, "_m")

    def couts_vers_toutes_destinations(self, poids):
        raise MemoryError("matrice N x N trop grande sur le réseau réel : utiliser cout_vers / cout_libre[i, j]")

    def cout_vers(self, poids, destination):
        return dijkstra(self._csr(poids, "_mt"), directed=True, indices=int(destination))

    def plus_court_chemin(self, poids, origine, destination):
        _, pred = dijkstra(self._csr(poids, "_m"), directed=True, indices=int(origine), return_predecessors=True)
        chemin, n = [], int(destination)
        while n != origine:
            q = pred[n]
            if q < 0:
                return None
            chemin.append(self._arete[(int(q), n)])
            n = int(q)
        return chemin[::-1]

    def troncon_entre(self, u, v):
        return self._arete[(int(u), int(v))]

    def couts_apres_troncons(self, poids, destination, avec_virages=True):
        """cout[e] = coût minimal pour rejoindre la destination une fois le tronçon e parcouru, en respectant
        les demi-tours interdits (et en comptant le ralentissement des virages). Dijkstra inverse sur le graphe
        des tronçons, depuis un noeud virtuel relié aux tronçons qui arrivent à la destination."""
        E = self.nb_troncons
        arrivee = np.array(self.entrants[int(destination)], dtype=np.int64)
        lignes = np.concatenate([self._tr_f, np.full(len(arrivee), E)])
        colonnes = np.concatenate([self._tr_e, arrivee])
        w = np.asarray(poids, float)[self._tr_f] + (self._tr_ralenti if avec_virages else 0.0)
        data = np.concatenate([np.maximum(w, 1e-9), np.full(len(arrivee), 1e-9)])
        m = csr_matrix((data, (lignes, colonnes)), shape=(E + 1, E + 1))
        cout = dijkstra(m, directed=True, indices=E)[:E]
        cout[arrivee] = 0.0
        return cout

    def cout_libre_apres(self, e, destination):
        return self.cout_libre[e, destination]

    def plus_court_chemin_virages(self, poids, origine, destination, e_entrant=None, avec_virages=True):
        """Dijkstra sur les tronçons : respecte les demi-tours interdits et compte le ralentissement des virages."""
        tas, meilleur, pred = [], {}, {}
        masque = self.masque_sortie(e_entrant, origine)
        for a, e in enumerate(self.sortants[int(origine)]):
            if e is not None and masque[a]:
                c = poids[e] + (self.manoeuvre(e_entrant, e)[1] if avec_virages else 0)
                meilleur[e], pred[e] = c, None
                heapq.heappush(tas, (c, e))
        while tas:
            c, e = heapq.heappop(tas)
            if c > meilleur[e]:
                continue
            if self.v[e] == destination:
                chemin = [e]
                while pred[chemin[-1]] is not None:
                    chemin.append(pred[chemin[-1]])
                return chemin[::-1]
            for a in np.flatnonzero(self.sortie_autorisee[e]):
                f = self.sortants[int(self.v[e])][a]
                c2 = c + poids[f] + (self.manoeuvre(e, f)[1] if avec_virages else 0)
                if c2 < meilleur.get(f, np.inf):
                    meilleur[f], pred[f] = c2, e
                    heapq.heappush(tas, (c2, f))
        return None

    # ------------------------------------------------------------ géographie
    def noeud_proche(self, lat, lon):
        x, y = _transformateur(True).transform(lon, lat)
        dist, n = self._arbre.query((x, y))
        return int(n), float(dist)

    def distance_m(self, a, b):
        return float(np.linalg.norm(self.xy[a] - self.xy[b]))

    def position(self, n):
        raise NotImplementedError("pas de ligne / colonne sur le réseau réel : utiliser position_norm ou coords")

    def position_norm(self, n):
        """(x, y) dans [0, 1] sur l'emprise du Grand Tunis (y vers le sud, comme les lignes de la grille)."""
        x, y = (self.xy[n] - self._xy_min) / self._xy_ech
        return float(x), float(1 - y)

    def nom_action(self, a, e):
        """Libellé de la route sortante e (action a) : direction cardinale + nom de la rue."""
        cap = ["N", "NE", "E", "SE", "S", "SO", "O", "NO"][int(((self.cap_debut[e] + 22.5) % 360) // 45)]
        nom = self.troncons[e]["nom"] or self.troncons[e]["ref"]
        return f"{cap} · {nom}" if nom else cap

    # ------------------------------------------------------------ trafic
    def ratio_aval_max(self, temps, lignes=None, bloc=240):
        """Congestion maximale (temps / temps libre) des tronçons aval, pour chaque minute (ou les lignes données)."""
        t = temps if lignes is None else temps[lignes]
        out = np.empty(t.shape, dtype=t.dtype)
        un = np.ones((1, 1), dtype=t.dtype)
        for i in range(0, t.shape[0], bloc):
            r = t[i:i + bloc] / self.t_libre.astype(t.dtype)
            pad = np.concatenate([r, np.broadcast_to(un, (r.shape[0], 1))], axis=1)
            out[i:i + bloc] = pad[:, self._aval_idx].max(axis=2)
        return out


def _projeter_ligne(geom, transformateur):
    from shapely.geometry import LineString
    return LineString([transformateur.transform(x, y) for x, y in geom.coords])


# ============================================================ vérification
def verifier(R):
    print(f"Réseau OSM : {R.nb_noeuds:,} carrefours, {R.nb_troncons:,} tronçons, "
          f"{R.longueur.sum() / 1000:,.0f} km, K = {R.K} actions")
    deg = Counter(sum(e is not None for e in R.sortants[n]) for n in range(R.nb_noeuds))
    print("  routes sortantes par carrefour :", dict(sorted(deg.items())))
    print("  tronçons par classe :", dict(Counter(t["classe"] for t in R.troncons).most_common()))
    print("  contrôle des carrefours :", dict(Counter((c["type"], c["source"]) for c in R.controle).most_common()))
    vir = Counter(NOMS_VIRAGE[int(t)] for t in R.virages[R.virages >= 0])
    print("  virages possibles :", dict(vir))
    assert nx.is_strongly_connected(R.G), "le graphe doit être fortement connexe"

    (la0, lo0), (la1, lo1) = LIEUX_TEST.values()
    o, d_o = R.noeud_proche(la0, lo0)
    d, d_d = R.noeud_proche(la1, lo1)
    print(f"  Bab Bhar -> noeud {o} ({d_o:.0f} m) ; aéroport -> noeud {d} ({d_d:.0f} m)")
    t0 = time.time()
    ch_dist = R.plus_court_chemin(R.longueur, o, d)
    ch_temps = R.plus_court_chemin(R.t_libre + R.delai_fixe, o, d)
    ch_vir = R.plus_court_chemin_virages(R.t_libre + R.delai_fixe, o, d)
    dt = time.time() - t0
    km = R.longueur[ch_dist].sum() / 1000
    vol = math.dist(*(np.array(R.xy[[o, d]]))) / 1000
    print(f"  Dijkstra distance : {km:.2f} km ({len(ch_dist)} tronçons), vol d'oiseau {vol:.2f} km, "
          f"détour x{km / vol:.2f}")
    t_vir = (R.t_libre + R.delai_fixe)[ch_vir].sum() + sum(R.manoeuvre(a, b)[1] for a, b in zip(ch_vir, ch_vir[1:]))
    gauches = sum(R.manoeuvre(a, b)[0] == "à gauche" for a, b in zip(ch_vir, ch_vir[1:]))
    print(f"  Dijkstra temps libre : {R.longueur[ch_temps].sum() / 1000:.2f} km ; avec virages : "
          f"{R.longueur[ch_vir].sum() / 1000:.2f} km, {t_vir:.1f} min, {gauches} virages à gauche ({dt:.2f} s)")
    noms = [R.troncons[e]["nom"] for e in ch_vir if R.troncons[e]["nom"]]
    print("  via :", " > ".join(dict.fromkeys(noms))[:200])
    # Le chemin tenant compte des virages doit être suivable avec les masques d'actions
    for a, b in zip(ch_vir, ch_vir[1:]):
        assert R.masque_sortie(a, int(R.v[a]))[R.troncons[b]["direction"]], "transition interdite dans le chemin"
    assert 6 <= km <= 14, f"distance Bab Bhar -> aéroport hors plage plausible (6-14 km) : {km:.2f}"
    print("OK  distance plausible (6-14 km) et chemin suivable (aucun demi-tour interdit)")


def main():
    import sys
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # noms de rues en arabe dans la console Windows
    ap = argparse.ArgumentParser()
    ap.add_argument("--forcer", action="store_true", help="retélécharger et reconstruire le graphe")
    args = ap.parse_args()
    construire_graphe(forcer=args.forcer)
    t0 = time.time()
    R = ReseauOSM()
    print(f"Chargement du réseau : {time.time() - t0:.1f} s")
    verifier(R)


if __name__ == "__main__":
    main()
