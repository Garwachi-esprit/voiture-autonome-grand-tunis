import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:latlong2/latlong.dart';
import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:voitureautonome/api.dart';
import 'package:voitureautonome/ecrans/resultats.dart';
import 'package:voitureautonome/guidage.dart';
import 'package:voitureautonome/main.dart';
import 'package:voitureautonome/reglages.dart';

// Extrait d'une vraie réponse de POST /api/itineraires (Bab Bhar -> aéroport)
final reponseItineraires = {
  'profil': 'equilibre',
  'avertissements': [],
  'itineraires': [
    {
      'id': 'tomtom_0',
      'nom': 'Itinéraire 1',
      'source': 'TomTom (trafic en direct)',
      'distance_m': 8711,
      'duree_maintenant_s': 644,
      'duree_prevue_s': {'5': 644, '15': 700, '30': 760},
      'retard_s': 0,
      'proba_bouchon': 0.25,
      'gauches_sans_feu': 1,
      'recommandee': true,
      'polyline': [
        [36.79949, 10.18031],
        [36.8100, 10.1900],
        [36.8475, 10.2175],
      ],
      'troncons': [10, 11, 12],
      'instructions': [
        {'texte': 'Départ', 'lat': 36.79949, 'lon': 10.18031, 'distance_m': 0},
        {'texte': 'Tournez à gauche sur Avenue Mohamed V', 'lat': 36.8100, 'lon': 10.1900, 'distance_m': 1400},
        {'texte': 'Vous êtes arrivé', 'lat': 36.8475, 'lon': 10.2175, 'distance_m': 8711},
      ],
      'risque': {
        'niveau': 'moyen',
        'points': 5.8,
        'raisons': [
          {'type': 'virage_gauche_sans_feu', 'points': 3.0, 'detail': 'Virage à gauche sans feu', 'lat': 36.81, 'lon': 10.19},
          {'type': 'grands_axes', 'points': 0.82, 'detail': '2.7 km sur routes nationales', 'lat': null, 'lon': null},
        ],
      },
    },
  ],
};

void main() {
  test('URL du serveur normalisée (http, port 5000, sans / final)', () {
    expect(ApiClient.normaliserUrl('192.168.1.20'), 'http://192.168.1.20:5000');
    expect(ApiClient.normaliserUrl('http://192.168.1.20:8000/'), 'http://192.168.1.20:8000');
    expect(ApiClient.normaliserUrl(' http://10.0.0.5 '), 'http://10.0.0.5:5000');
  });

  test('lecture de la réponse /api/itineraires', () async {
    final client = MockClient((req) async {
      expect(req.url.path, '/api/itineraires');
      final corps = jsonDecode(req.body) as Map<String, dynamic>;
      expect(corps['profil'], 'sur');
      return http.Response.bytes(utf8.encode(jsonEncode(reponseItineraires)), 200,
          headers: {'content-type': 'application/json'});
    });
    final r = await ApiClient('http://pc:5000', client: client)
        .itineraires(const LatLng(36.7995, 10.1797), const LatLng(36.8478, 10.2179), 'sur');
    final it = r.itineraires.single;
    expect(it.recommandee, isTrue);
    expect(it.points, hasLength(3));
    expect(it.dureePrevueS['15'], 700);
    expect(it.niveauRisque, 'moyen');
    expect(it.raisons.first.position, isNotNull);
    expect(it.raisons.last.position, isNull);
    expect(it.instructions[1].texte, contains('gauche'));
  });

  test('messages d\'erreur en français (quota, hors zone)', () async {
    final quota = MockClient((_) async => http.Response('{"erreur": "quota journalier atteint (tomtom)"}', 503));
    await expectLater(ApiClient('http://pc', client: quota).lieux('Bab Bhar'),
        throwsA(isA<ApiException>().having((e) => e.message, 'message', contains('Quota'))));
    final hors = MockClient((_) async => http.Response('{"erreur": "origine ou destination hors du Grand Tunis"}', 400));
    await expectLater(
        ApiClient('http://pc', client: hors).itineraires(const LatLng(0, 0), const LatLng(1, 1), 'rapide'),
        throwsA(isA<ApiException>().having((e) => e.message, 'message', contains('hors du Grand Tunis'))));
  });

  test('guidage : distance parcourue et prochaine instruction', () {
    final it = Itineraire.fromJson((reponseItineraires['itineraires'] as List)[0] as Map<String, dynamic>);
    final g = Guidage(it.points, it.instructions);
    final e = g.mettreAJour(const LatLng(36.805, 10.185)); // entre le départ et le virage
    expect(e.prochaine?.texte, contains('gauche'));
    expect(e.distanceProchaine, greaterThan(0));
    expect(e.ecart, lessThan(200));
    final fin = g.mettreAJour(const LatLng(36.8475, 10.2175));
    expect(fin.arrive, isTrue);
  });

  test('formats', () {
    expect(formatDuree(644), '11 min');
    expect(formatDuree(3900), '1 h 05');
    expect(formatDistance(8711), '8,7 km');
    expect(libelleRisque('eleve'), 'Risque élevé');
  });

  testWidgets('écran de recherche puis carte d\'itinéraire', (tester) async {
    SharedPreferences.setMockInitialValues({});
    final reglages = await Reglages.charger();
    await tester.pumpWidget(VoitureAutonomeApp(reglages: reglages));
    expect(find.text('Itinéraires Grand Tunis'), findsOneWidget);
    expect(find.text('Départ'), findsOneWidget);
    final bouton = tester.widget<FilledButton>(find.byKey(const Key('bouton_calculer')));
    expect(bouton.onPressed, isNull); // départ et arrivée vides
    await tester.tap(find.textContaining('Exemple'));
    await tester.pump();
    expect(tester.widget<FilledButton>(find.byKey(const Key('bouton_calculer'))).onPressed, isNotNull);

    final it = Itineraire.fromJson((reponseItineraires['itineraires'] as List)[0] as Map<String, dynamic>);
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(
        body: SingleChildScrollView(
          child: CarteItineraire(
              itineraire: it, couleur: Colors.blue, choisi: true, onChoisir: () {}, onDemarrer: () {}),
        ),
      ),
    ));
    expect(find.text('Recommandé'), findsOneWidget);
    expect(find.text('Risque moyen'), findsOneWidget);
    expect(find.text('11 min'), findsOneWidget);
    expect(find.textContaining('Bouchon : 25 %'), findsOneWidget);
  });
}
