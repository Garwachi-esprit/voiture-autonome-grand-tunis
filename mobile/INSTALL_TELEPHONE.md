# Installer et tester l'application sur un téléphone Android

L'application (`tn.esprit.voitureautonome`) n'a aucune clé d'API : elle interroge le serveur Python qui tourne
sur le PC. **Le téléphone et le PC doivent être sur le même réseau Wi-Fi.**

## 1. Démarrer le serveur sur le PC

Si ce n'est pas déjà fait : `installer.bat` puis vos clés dans `.env` (voir le [README](../README.md)).
Double-cliquez ensuite sur **`lancer_serveur.bat`** (à la racine du projet). La fenêtre affiche l'adresse à utiliser,
par exemple :

```
   http://192.168.1.57:5000   (carte Wi-Fi)
...
Réseau OSM : 2502 carrefours ; ANN chargé ; D3QN résiduel chargé
```

Attendez la ligne « ANN chargé ; D3QN résiduel chargé » (30 s à 1 min). Laissez la fenêtre ouverte pendant le test.

## 2. Pare-feu Windows

Au premier lancement, Windows peut demander l'autorisation pour Python : cochez « Réseaux privés » puis Autoriser.
Si le téléphone n'arrive toujours pas à joindre le PC, lancez une seule fois dans un PowerShell
**ouvert en administrateur** :

```powershell
New-NetFirewallRule -DisplayName "Voiture Autonome (port 5000)" -Direction Inbound -Protocol TCP -LocalPort 5000 -Action Allow -Profile Any
```

Vérification depuis le PC : ouvrir `http://<adresse>:5000/api/sante` dans le navigateur.

## 3. Installer l'APK

Fichier : **`VoitureAutonome.apk`** (≈ 51 Mo), à télécharger dans la page **Releases** du dépôt GitHub.
Il pointe par défaut sur le PC de l'auteur : il faudra saisir l'adresse de **votre** PC (étape 4).

- **Par câble USB** : branchez le téléphone (mode « Transfert de fichiers »), copiez l'APK dans `Download`,
  puis ouvrez-le depuis l'application « Fichiers » du téléphone.
  (Avec le débogage USB activé : `adb install -r VoitureAutonome.apk`.)
- **Sans câble** : envoyez-vous l'APK (Google Drive, e-mail, WhatsApp…) et ouvrez-le sur le téléphone.

Android demande d'**autoriser l'installation d'applications inconnues** pour l'application qui ouvre l'APK
(Fichiers, Chrome, Drive…) : acceptez, puis « Installer ». Si Play Protect affiche un avertissement,
choisissez « Installer quand même » (l'APK est signé avec une clé de développement).

## 4. Saisir l'adresse du PC (obligatoire la première fois)

À refaire si l'adresse IP du PC change (autre box, autre Wi-Fi). Dans l'appli : **⚙ Réglages → Serveur**, saisissez
l'adresse affichée par `lancer_serveur.bat` (ex. `192.168.1.57`, le `http://` et le port 5000 sont ajoutés
tout seuls), **Enregistrer**, puis **Tester la connexion**.

## 5. Test en 5 étapes

1. **Connexion** : Réglages → Tester la connexion → « Connecté : réseau de 2502 carrefours, ANN chargée, agent IA chargé ».
2. **Recherche** : tapez « Bab Bhar » en Départ, choisissez une suggestion ; « Aéroport » en Arrivée
   (ou touchez « Exemple : Bab Bhar → Aéroport »). Testez aussi l'icône ⌖ « Ma position » (autoriser la localisation).
3. **Itinéraires** : « Calculer les itinéraires » → carte avec 3 tracés TomTom + l'itinéraire IA (rose), et
   les cartes : durée maintenant, dans 15 / 30 min, bouchon %, badge de risque, virages à gauche sans feu,
   « Recommandé ». Changez le profil Rapide / Équilibré / Sûr en haut : la recommandation peut changer.
4. **Démarrer** : sur une carte, « Démarrer » → votre position (point bleu) suit le tracé, bandeau avec la
   prochaine instruction et la distance ; le trafic est re-vérifié toutes les 3 min (bouton ⟳ pour forcer).
   L'icône ↗ en haut ouvre Google Maps / Waze vers l'arrivée.
5. **Erreurs** : arrêtez le serveur (fermer la fenêtre) puis relancez un calcul → message « Serveur injoignable… »
   avec « Réessayer » / « Réglages » ; relancez `lancer_serveur.bat` et réessayez.

## Reconstruire l'APK (si besoin)

```powershell
cd mobile
flutter build apk --release --dart-define=API_URL=http://<adresse-du-PC>:5000
copy build\app\outputs\flutter-apk\app-release.apk VoitureAutonome.apk
```
