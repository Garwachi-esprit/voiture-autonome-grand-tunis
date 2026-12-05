# Voiture Autonome : itinéraires intelligents dans le Grand Tunis

Un réseau de neurones (ANN) prévoit le temps de parcours de chaque tronçon 5 minutes à l'avance, et un agent
d'apprentissage par renforcement (D3QN résiduel) choisit l'itinéraire sur le vrai réseau routier du Grand Tunis
(OpenStreetMap). Le trafic en direct vient de TomTom. On y accède par une carte web et par une application Android.

![Application Android : itinéraires puis guidage](docs/captures_application.jpg)

## Démarrage rapide (Windows, environ 15 min)

Il faut [Python 3.12](https://www.python.org/downloads/release/python-3126/) (cochez **« Add python.exe to PATH »**
à l'installation) et [Git](https://git-scm.com/download/win).

**1. Récupérer le projet**

```powershell
git clone https://github.com/Garwachi-esprit/voiture-autonome-grand-tunis.git
cd voiture-autonome-grand-tunis
```

**2. Installer** : double-cliquez sur **`installer.bat`**. Il crée l'environnement `.venv`, installe les
dépendances (5 à 10 min la première fois) et ouvre le fichier `.env` dans le Bloc-notes.

**3. Mettre vos clés d'API gratuites dans `.env`** (2 minutes chacune, sans carte bancaire) :

| Clé | Où l'obtenir |
|---|---|
| `TOMTOM_KEY` | [developer.tomtom.com](https://developer.tomtom.com) → *Register* → confirmer l'e-mail → *Dashboard* → *Keys* : copier la clé « My first API key » |
| `ORS_KEY` | [openrouteservice.org/dev](https://openrouteservice.org/dev/#/signup) → créer un compte → *Dashboard* → *Request a token* (type *Standard*) → copier la clé |

Le fichier doit ressembler à ceci, sans espaces ni guillemets :

```
TOMTOM_KEY=votre_cle_tomtom
ORS_KEY=votre_cle_ors
```

Chacun utilise ses propres clés : `.env` n'est jamais envoyé sur GitHub. Ne partagez pas vos clés.

**4. Lancer** : double-cliquez sur **`lancer_serveur.bat`**, attendez la ligne « ANN chargé ; D3QN résiduel chargé »
(30 s à 1 min), puis ouvrez **http://localhost:5000**. Laissez la fenêtre ouverte tant que vous utilisez l'application.

> Linux / macOS : `./installer.sh`, éditer `.env`, puis `./lancer_serveur.sh`.

Les modèles entraînés (`resultats/osm/modeles/`) et le réseau routier (`data/grand_tunis.graphml`) sont inclus dans le
dépôt : vous n'avez rien à entraîner ni à télécharger en plus.

## Application Android

1. Téléchargez **`VoitureAutonome.apk`** dans la page
   [**Releases**](https://github.com/Garwachi-esprit/voiture-autonome-grand-tunis/releases) du dépôt, copiez-le sur le
   téléphone et ouvrez-le. Autorisez « l'installation d'applications inconnues », puis choisissez « Installer quand
   même » si Play Protect avertit (l'APK est signé avec une clé de développement).
2. Le téléphone et le PC doivent être sur **le même Wi-Fi**. Lancez `lancer_serveur.bat` : il affiche l'adresse du PC,
   par exemple `http://192.168.1.57:5000`.
3. Dans l'appli : **⚙ → Serveur**, saisissez cette adresse, **Enregistrer**, puis **Tester la connexion**.
   L'APK pointe par défaut sur le PC de l'auteur, donc cette étape est obligatoire.
4. Si la connexion échoue : quand Windows demande l'autorisation pour Python, cochez « Réseaux privés ». Sinon,
   lancez une fois dans un PowerShell **administrateur** :

   ```powershell
   New-NetFirewallRule -DisplayName "Voiture Autonome (port 5000)" -Direction Inbound -Protocol TCP -LocalPort 5000 -Action Allow -Profile Any
   ```

   Les Wi-Fi publics ou d'école isolent souvent les appareils entre eux. Dans ce cas, utilisez un partage de connexion.

Le test complet en 5 étapes est dans [`mobile/INSTALL_TELEPHONE.md`](mobile/INSTALL_TELEPHONE.md).

## Ce que fait l'application

- **Recherche** de lieux (autocomplétion OpenRouteService) ou bouton « Ma position ».
- **Itinéraires** : 3 trajets TomTom (trafic en direct) et l'itinéraire de notre agent IA. Pour chacun : durée
  maintenant, dans 15 min et dans 30 min (prévision de l'ANN), part de bouchon, risque (virages à gauche sans feu,
  stops…). Le trajet recommandé dépend du profil Rapide / Équilibré / Sûr.
- **Guidage** : suivi GPS sur le tracé, prochaine instruction, trafic revérifié toutes les 3 min (alerte si un
  bouchon se forme), ou ouverture de Google Maps / Waze.

## Pour aller plus loin

```powershell
.venv\Scripts\activate
python -m pytest                                                          # tests (appels externes simulés)
python -m simulateur.historique --source osm                              # historique de trafic simulé, ~2 min (210 Mo, non versionné)
python -m prediction.ann --source osm                                     # entraîner l'ANN, ~4 min
python -m experiences.entrainer --source osm --agents d3qnr_ann           # agents D3QN résiduels x 3 graines, ~45 min (CPU)
python -m experiences.comparer --source osm                               # comparaison + test de Wilcoxon
python -m experiences.comparer --source osm --scenario perturbe           # même chose en scénario perturbé
```

Recompiler l'APK (avec [Flutter](https://docs.flutter.dev/get-started/install/windows/mobile) 3.50 et le SDK Android) :

```powershell
cd mobile
flutter build apk --release --dart-define=API_URL=http://<adresse-du-PC>:5000
```

## Organisation du code

| Dossier | Rôle |
|---|---|
| `simulateur/` | réseau OSM du Grand Tunis, demande de trafic (pointes, incidents, propagation), environnement RL, historique |
| `prediction/` | ANN PyTorch : temps de chaque tronçon à t+5 min |
| `agents/` | DQN, D3QN, D3QN résiduel, références Dijkstra |
| `experiences/` | entraînement, comparaison, calage et validation TomTom |
| `services/` | clients TomTom et ORS, appariement GPS→tronçons (HMM/Viterbi), cache, quotas journaliers |
| `app/` | serveur Flask (API REST et carte web Leaflet) |
| `mobile/` | application Android Flutter |
| `resultats/osm/` | modèles entraînés, tableaux et figures |

Le détail des choix de modélisation est dans [`RAPPORT.md`](RAPPORT.md) et l'avancement dans [`PLAN.md`](PLAN.md).

## Résultats

- **Calage sur TomTom** (20 trajets, jeudi 8 h) : rapport simulé/TomTom = 1,00 (médiane 1,02), corrélation r = 0,86.
- **ANN** : R² = 0,997 sur le test (modèle naïf : 0,996). Sur les situations qui évoluent : 0,914 contre 0,890.
- **Temps moyen de trajet** (minutes, 400 trajets de test identiques pour toutes les méthodes) :

| Méthode | Normal | Perturbé |
|---|---:|---:|
| Dijkstra distance | 19,48 | 23,51 |
| Dijkstra trafic actuel | 17,52 | 20,20 |
| Dijkstra recalcul (trafic actuel) | 17,47 | 19,88 |
| Dijkstra recalcul (prédictions ANN) | 17,48 | 19,87 |
| **D3QN résiduel + ANN** | 17,84 | 20,25 |
| Oracle (futur connu) | 17,30 | 19,69 |

Bilan honnête : l'agent fait 8 à 14 % mieux que le plus court chemin en distance et reste à environ 2 % de
Dijkstra sur le trafic actuel. Il est un peu derrière un Dijkstra recalculé à chaque carrefour. Ce recalcul est
déjà à environ 1 % de l'oracle, donc il reste peu de marge à gagner sur ce réseau.

## Quotas gratuits et limites connues

- Quotas gratuits par jour : TomTom 2 500 requêtes, ORS 2 000 itinéraires et 3 000 recherches. Le serveur s'arrête un
  peu avant (2 000 / 1 800 / 2 800, compteur dans `data/quotas_api.sqlite`) et garde en cache pendant 10 min les
  requêtes identiques. Un calcul d'itinéraire coûte quelques requêtes TomTom. Si le quota TomTom est épuisé,
  le serveur passe par ORS.
- TomTom ne publie pas d'incidents de trafic pour la Tunisie : ils sont désactivés (`config.API["incidents_tomtom"]`).
- Sur une connexion Internet lente, un calcul peut prendre près d'une minute, et seul l'itinéraire IA s'affiche
  quand TomTom ne répond pas.
- La zone couverte est le Grand Tunis. Un lieu en dehors donne le message « hors du Grand Tunis ».
