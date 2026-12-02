# Plan : passage au réseau réel du Grand Tunis

Environnement : `.venv312` (Python 3.12). `config.RESEAU["source"]` = `"grille"` (défaut, résultats historiques) | `"osm"`.

## Phase 1 : graphe réel ✅
- [x] `simulateur/reseau_osm.py` : téléchargement osmnx (4 gouvernorats, autoroute..tertiaire + bretelles), cache `data/grand_tunis.graphml`
- [x] Consolidation des carrefours (15 m, UTM 32N), 1 tronçon par (u, v), au plus K = 6 sorties
- [x] Plus grande composante fortement connexe **en respectant les virages** (demi-tours masqués sauf impasse)
- [x] Vitesse / voies / capacité par classe si OSM ne les donne pas ; feux / stops / cédez OSM, repli feu au croisement de 2 routes principales
- [x] Même interface que `Reseau` (+ `nb_actions`, `geometries`, `masque_sortie`, `plus_court_chemin_virages`, `noeud_proche`)
- [x] `creer_reseau()` selon `config.RESEAU["source"]`
- [x] Vérification : `python -m simulateur.reseau_osm` (Bab Bhar -> aéroport : 7,4 km, plage 6-14 km)

## Phase 2 : simulateur + ANN + agents sur OSM
- [ ] Env générique (K actions, masque par virage, position en coordonnées normalisées, OD >= 3 km)
- [ ] Demande : pointe vers médina / Lac le matin, vers l'extérieur le soir ; calibrage sur OSM
- [ ] Historique + ANN par tronçon OSM (MAE / RMSE / R² vs naïf), `--rapide`
- [ ] DQN, D3QN, D3QN résiduel avec ANN (`--rapide` seulement), comparaison sur OSM

## Phase 3 : API backend
- [ ] `.env` (TOMTOM_KEY, ORS_KEY), compteur journalier par service (refus au-delà des quotas), cache 10 min
- [ ] `/api/lieux`, `/api/geocode`, `/api/itineraires` (TomTom + repli ORS, score ANN + risque, itinéraire IA)
- [ ] Risque : manoeuvres, km d'axes principaux, bouchons TomTom, incidents, pluie Open-Meteo
- [ ] Carte web sur les vraies géométries ; tests pytest (appels externes simulés)

## Phase 4 : application Flutter (`mobile/`, tn.esprit.voitureautonome)
- [ ] Recherche -> cartes d'itinéraires -> carte -> Démarrer (suivi ou appli de navigation), re-vérification 3 min

## Phase 5 : documentation
- [ ] README (FR) : installation, `.env`, ordre d'exécution, architecture, reste à faire pour iOS
