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

## Phase 2 : simulateur + ANN + agents sur OSM ✅
- [x] Env générique (K actions, masque par virage, position normalisée, OD 3-15 km, journée réutilisée 20 épisodes)
- [x] Coût restant par tronçon sur le graphe des virages (demi-tours interdits respectés) pour l'état, l'a priori et les GPS
- [x] Calage sur TomTom : vitesse fluide = limite x 0,87 ; demande x 0,741 -> congestion 8 h = 1,42 (`python -m experiences.calibrer_osm`)
- [x] Historique (NPZ, 25 % des tronçons / 5 min) + ANN avec prédictions à la demande ; `--rapide` OK
- [x] DQN, D3QN, D3QN résiduel avec ANN : `--rapide` OK ; comparaison `--rapide` OK ; grille inchangée (vérifié)
- [x] `services/quota.py` (compteur SQLite) + `services/tomtom.py`
- [x] Validation TomTom (20 trajets, départ jeudi 8 h) : sim/TomTom = 1,00 (médiane 1,02), r = 0,86 ; temps libre 1,00 ; congestion 1,42 / 1,42
- [x] Entraînements complets : historique 21 j, ANN (R² 0,997), D3QN résiduel + ANN x 3 graines (3000 épisodes)
- [x] Comparaison complète (400 trajets) : agent 17,84 min vs Dijkstra recalcul 17,47 (-2,5 %) ; oracle 17,30 (marge ~1 %)
- [x] Scénario perturbé (`--scenario perturbe`) : agent 20,25 vs recalcul 19,88 ; oracle seulement 0,96 % devant -> pas d'affinage

## Phase 3 : API backend ✅
- [x] `.env` (TOMTOM_KEY, ORS_KEY) ; quotas journaliers SQLite (TomTom 2000, ORS itinéraires 1800, ORS géocodage 2800) ; cache 10 min
- [x] `services/` : tomtom (itinéraire, tracé imposé, flux, incidents), ors (Pelias + directions sur api.heigit.org), meteo, correspondance (HMM / Viterbi + nearest_edges), itineraires
- [x] `GET /api/lieux`, `GET /api/geocode`, `POST /api/itineraires`, `POST /api/suivi`, `GET /api/sante`
- [x] Durée prévue 5/15/30 min (TomTom x évolution ANN), proba bouchon, risque + raisons, gauches sans feu, recommandation par profil
- [x] Itinéraire IA (D3QN résiduel, poids du risque selon le profil) chronométré par TomTom sur le tracé imposé
- [x] Carte web `app/static/osm.html` (`python -m app.serveur --source osm`) ; 10 tests pytest (appels externes simulés)
- Constat : TomTom Traffic Flow ne couvre pas la Tunisie (« Point too far », même sur l'A1) -> désactivé automatiquement
- Constat : Traffic Incidents non plus (0 sur le Grand Tunis, 114 sur Paris au même moment) -> `API["incidents_tomtom"] = False`
- [x] Appariement : premier / dernier tronçons rognés au départ / à l'arrivée réels (+10-13 % -> +3-6 % vs TomTom)

## Phase 4 : application Flutter (`mobile/`, tn.esprit.voitureautonome) ✅ (Android)
- [x] Recherche (autocomplétion /api/lieux, Ma position) -> carte + cartes d'itinéraires (profil modifiable) -> Démarrer
      (suivi GPS + prochaine instruction, ou appli de navigation), re-vérification /api/suivi toutes les 3 min
- [x] Réglages : adresse du serveur modifiable + « Tester la connexion » ; `flutter analyze` propre, 6 tests
- [x] APK release `mobile/VoitureAutonome.apk` ; `lancer_serveur.bat` ; guide `mobile/INSTALL_TELEPHONE.md`
- [ ] Test sur téléphone réel (utilisateur)

## Phase 5 : documentation
- [ ] README (FR) : installation, `.env`, ordre d'exécution, architecture, reste à faire pour iOS
