// Client du backend (app/serveur.py --source osm) et modèles de données.
// L'application n'a aucune clé d'API : tout passe par notre serveur.
import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;
import 'package:latlong2/latlong.dart';

/// Erreur affichable telle quelle à l'utilisateur (en français).
class ApiException implements Exception {
  ApiException(this.message);
  final String message;
  @override
  String toString() => message;
}

class Lieu {
  Lieu({required this.nom, required this.libelle, required this.position});
  final String nom;
  final String libelle;
  final LatLng position;

  factory Lieu.fromJson(Map<String, dynamic> j) => Lieu(
        nom: (j['nom'] ?? '') as String,
        libelle: (j['libelle'] ?? j['nom'] ?? '') as String,
        position: LatLng((j['lat'] as num).toDouble(), (j['lon'] as num).toDouble()),
      );
}

class RaisonRisque {
  RaisonRisque({required this.type, required this.points, required this.detail, this.position});
  final String type;
  final double points;
  final String detail;
  final LatLng? position;

  factory RaisonRisque.fromJson(Map<String, dynamic> j) => RaisonRisque(
        type: (j['type'] ?? '') as String,
        points: (j['points'] as num? ?? 0).toDouble(),
        detail: (j['detail'] ?? '') as String,
        position: j['lat'] != null && j['lon'] != null
            ? LatLng((j['lat'] as num).toDouble(), (j['lon'] as num).toDouble())
            : null,
      );
}

class Instruction {
  Instruction({required this.texte, required this.position, this.distanceM});
  final String texte;
  final LatLng position;
  final double? distanceM;

  factory Instruction.fromJson(Map<String, dynamic> j) => Instruction(
        texte: (j['texte'] ?? 'Continuez') as String,
        position: LatLng((j['lat'] as num).toDouble(), (j['lon'] as num).toDouble()),
        distanceM: (j['distance_m'] as num?)?.toDouble(),
      );
}

class Itineraire {
  Itineraire({
    required this.id,
    required this.nom,
    required this.source,
    required this.points,
    required this.distanceM,
    required this.dureeMaintenantS,
    required this.dureePrevueS,
    required this.retardS,
    required this.probaBouchon,
    required this.gauchesSansFeu,
    required this.niveauRisque,
    required this.pointsRisque,
    required this.raisons,
    required this.instructions,
    required this.troncons,
    required this.recommandee,
  });

  final String id;
  final String nom;
  final String source;
  final List<LatLng> points;
  final double distanceM;
  final int? dureeMaintenantS;
  final Map<String, int?> dureePrevueS; // clés "5", "15", "30"
  final int? retardS;
  final double? probaBouchon;
  final int gauchesSansFeu;
  final String niveauRisque; // faible | moyen | eleve
  final double pointsRisque;
  final List<RaisonRisque> raisons;
  final List<Instruction> instructions;
  final List<int> troncons;
  final bool recommandee;

  bool get estIa => id == 'ia';

  factory Itineraire.fromJson(Map<String, dynamic> j) {
    final risque = (j['risque'] ?? const <String, dynamic>{}) as Map<String, dynamic>;
    final prevue = (j['duree_prevue_s'] ?? const <String, dynamic>{}) as Map<String, dynamic>;
    return Itineraire(
      id: (j['id'] ?? '') as String,
      nom: (j['nom'] ?? 'Itinéraire') as String,
      source: (j['source'] ?? '') as String,
      points: [
        for (final p in (j['polyline'] ?? const []) as List)
          LatLng(((p as List)[0] as num).toDouble(), (p[1] as num).toDouble()),
      ],
      distanceM: (j['distance_m'] as num? ?? 0).toDouble(),
      dureeMaintenantS: (j['duree_maintenant_s'] as num?)?.round(),
      dureePrevueS: {for (final e in prevue.entries) e.key: (e.value as num?)?.round()},
      retardS: (j['retard_s'] as num?)?.round(),
      probaBouchon: (j['proba_bouchon'] as num?)?.toDouble(),
      gauchesSansFeu: (j['gauches_sans_feu'] as num? ?? 0).round(),
      niveauRisque: (risque['niveau'] ?? 'faible') as String,
      pointsRisque: (risque['points'] as num? ?? 0).toDouble(),
      raisons: [
        for (final r in (risque['raisons'] ?? const []) as List) RaisonRisque.fromJson(r as Map<String, dynamic>),
      ],
      instructions: [
        for (final i in (j['instructions'] ?? const []) as List)
          if ((i as Map)['lat'] != null && i['lon'] != null) Instruction.fromJson(i as Map<String, dynamic>),
      ],
      troncons: [for (final t in (j['troncons'] ?? const []) as List) (t as num).toInt()],
      recommandee: (j['recommandee'] ?? false) as bool,
    );
  }
}

class Resultat {
  Resultat({required this.itineraires, required this.avertissements, required this.profil});
  final List<Itineraire> itineraires;
  final List<String> avertissements;
  final String profil;

  factory Resultat.fromJson(Map<String, dynamic> j) => Resultat(
        itineraires: [
          for (final i in (j['itineraires'] ?? const []) as List) Itineraire.fromJson(i as Map<String, dynamic>),
        ],
        avertissements: [for (final a in (j['avertissements'] ?? const []) as List) a.toString()],
        profil: (j['profil'] ?? 'equilibre') as String,
      );
}

class Suivi {
  Suivi({required this.alerte, required this.messages, this.minutesRestantes, this.ratio15});
  final bool alerte;
  final List<String> messages;
  final double? minutesRestantes;
  final double? ratio15;

  factory Suivi.fromJson(Map<String, dynamic> j) => Suivi(
        alerte: (j['alerte'] ?? false) as bool,
        messages: [for (final m in (j['messages'] ?? const []) as List) m.toString()],
        minutesRestantes: (j['minutes_restantes'] as num?)?.toDouble(),
        ratio15: (j['ratio_15min'] as num?)?.toDouble(),
      );
}

class Sante {
  Sante({required this.ann, required this.agentIa, required this.carrefours});
  final bool ann;
  final bool agentIa;
  final int carrefours;

  factory Sante.fromJson(Map<String, dynamic> j) => Sante(
        ann: (j['ann'] ?? false) as bool,
        agentIa: (j['agent_ia'] ?? false) as bool,
        carrefours: ((j['reseau'] ?? const {})['carrefours'] as num? ?? 0).toInt(),
      );
}

class ApiClient {
  ApiClient(String baseUrl, {http.Client? client})
      : baseUrl = normaliserUrl(baseUrl),
        _client = client ?? http.Client();

  final String baseUrl;
  final http.Client _client;

  /// « 192.168.1.20 » -> « http://192.168.1.20:5000 » ; retire le « / » final.
  static String normaliserUrl(String saisie) {
    var u = saisie.trim();
    if (u.isEmpty) return u;
    if (!u.startsWith('http://') && !u.startsWith('https://')) u = 'http://$u';
    final uri = Uri.tryParse(u);
    if (uri != null && !uri.hasPort && uri.scheme == 'http') u = uri.replace(port: 5000).toString();
    while (u.endsWith('/')) {
      u = u.substring(0, u.length - 1);
    }
    return u;
  }

  Future<dynamic> _envoyer(Future<http.Response> Function() requete, Duration delai) async {
    http.Response rep;
    try {
      rep = await requete().timeout(delai);
    } on TimeoutException {
      throw ApiException('Le serveur met trop de temps à répondre. Réessayez dans un instant.');
    } on SocketException {
      throw ApiException('Serveur injoignable ($baseUrl). Vérifiez que lancer_serveur.bat tourne sur le PC, '
          'que le téléphone est sur le même Wi-Fi, et l\'adresse dans Réglages.');
    } on http.ClientException {
      throw ApiException('Connexion impossible au serveur ($baseUrl). Vérifiez l\'adresse dans Réglages.');
    } on HandshakeException {
      throw ApiException('Erreur de connexion sécurisée : utilisez une adresse en http://');
    }
    dynamic corps;
    try {
      corps = jsonDecode(utf8.decode(rep.bodyBytes));
    } on FormatException {
      corps = null;
    }
    if (rep.statusCode >= 200 && rep.statusCode < 300) return corps;
    final msg = corps is Map && corps['erreur'] != null ? corps['erreur'].toString() : 'erreur ${rep.statusCode}';
    if (msg.toLowerCase().contains('quota')) {
      throw ApiException('Quota journalier des services de cartographie atteint. Réessayez demain.');
    }
    if (rep.statusCode == 503) throw ApiException('Service externe indisponible : $msg');
    if (rep.statusCode == 404) throw ApiException('Ce serveur ne connaît pas cette fonction (lancé sans --source osm ?)');
    if (msg.contains('aucun itinéraire')) throw ApiException('Aucun itinéraire trouvé entre ces deux points.');
    if (msg.contains('hors du Grand Tunis')) throw ApiException('Départ ou arrivée hors du Grand Tunis.');
    if (msg.contains('trop proches')) throw ApiException('Départ et arrivée sont trop proches.');
    throw ApiException(msg);
  }

  Future<Sante> sante() async =>
      Sante.fromJson(await _envoyer(() => _client.get(Uri.parse('$baseUrl/api/sante')), const Duration(seconds: 8))
          as Map<String, dynamic>);

  Future<List<Lieu>> lieux(String texte) async {
    if (texte.trim().length < 3) return [];
    final uri = Uri.parse('$baseUrl/api/lieux').replace(queryParameters: {'q': texte.trim()});
    final rep = await _envoyer(() => _client.get(uri), const Duration(seconds: 10));
    if (rep is! List) return [];
    return [for (final l in rep) Lieu.fromJson(l as Map<String, dynamic>)];
  }

  Future<Resultat> itineraires(LatLng origine, LatLng destination, String profil) async {
    final corps = jsonEncode({
      'origine': {'lat': origine.latitude, 'lon': origine.longitude},
      'destination': {'lat': destination.latitude, 'lon': destination.longitude},
      'profil': profil,
    });
    final rep = await _envoyer(
        () => _client.post(Uri.parse('$baseUrl/api/itineraires'),
            headers: {'Content-Type': 'application/json'}, body: corps),
        const Duration(seconds: 90));
    final r = Resultat.fromJson(rep as Map<String, dynamic>);
    if (r.itineraires.isEmpty) throw ApiException('Aucun itinéraire trouvé entre ces deux points.');
    return r;
  }

  Future<Suivi> suivi(List<int> troncons, LatLng position) async {
    final corps = jsonEncode({
      'troncons': troncons,
      'position': {'lat': position.latitude, 'lon': position.longitude},
    });
    final rep = await _envoyer(
        () => _client.post(Uri.parse('$baseUrl/api/suivi'), headers: {'Content-Type': 'application/json'}, body: corps),
        const Duration(seconds: 30));
    return Suivi.fromJson(rep as Map<String, dynamic>);
  }
}

// ------------------------------------------------------------------ formats
String formatDuree(int? secondes) {
  if (secondes == null) return '—';
  final m = (secondes / 60).round();
  if (m < 60) return '$m min';
  return '${m ~/ 60} h ${(m % 60).toString().padLeft(2, '0')}';
}

String formatDistance(double metres) {
  if (metres < 1000) return '${(metres / 10).round() * 10} m';
  return '${(metres / 1000).toStringAsFixed(1).replaceAll('.', ',')} km';
}

String libelleRisque(String niveau) => switch (niveau) {
      'eleve' => 'Risque élevé',
      'moyen' => 'Risque moyen',
      _ => 'Risque faible',
    };
