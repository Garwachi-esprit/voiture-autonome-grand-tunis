// Guidage le long d'un tracé : position -> distance parcourue, prochaine instruction, écart au tracé.
// Pur Dart (testable sans téléphone).
import 'dart:math' as math;

import 'package:latlong2/latlong.dart';

import 'api.dart';

class Etape {
  Etape(this.instruction, this.abscisse);
  final Instruction instruction;
  final double abscisse; // distance depuis le départ, le long du tracé (m)
}

class EtatGuidage {
  EtatGuidage({required this.parcouru, required this.restant, required this.ecart, this.prochaine, this.distanceProchaine});
  final double parcouru;
  final double restant;
  final double ecart; // distance entre la position et le tracé (m)
  final Instruction? prochaine;
  final double? distanceProchaine;
  bool get arrive => restant < 30;
  bool get horsTrace => ecart > 60;
}

class Guidage {
  Guidage(this.points, List<Instruction> instructions) : assert(points.length >= 2) {
    _cumul = [0];
    for (var i = 1; i < points.length; i++) {
      _cumul.add(_cumul.last + _d(points[i - 1], points[i]));
    }
    // Abscisse de chaque instruction = point du tracé le plus proche (fonctionne pour TomTom, IA et ORS)
    etapes = [for (final ins in instructions) Etape(ins, _projeter(ins.position, 0, points.length - 1).$1)]
      ..sort((a, b) => a.abscisse.compareTo(b.abscisse));
  }

  final List<LatLng> points;
  late final List<double> _cumul;
  late final List<Etape> etapes;
  int _segment = 0; // dernier segment trouvé : la recherche part de là (on avance sur le trajet)

  static const Distance _distance = Distance();
  double get longueur => _cumul.last;

  double _d(LatLng a, LatLng b) => _distance.as(LengthUnit.Meter, a, b);

  /// Projection sur les segments [debut, fin) : (abscisse, écart, indice du segment).
  (double, double, int) _projeter(LatLng p, int debut, int fin) {
    var meilleur = (0.0, double.infinity, debut);
    for (var i = debut; i < fin; i++) {
      final a = points[i], b = points[i + 1];
      // Repère local plan (mètres) autour de a : suffisant sur quelques centaines de mètres
      final kx = 111320.0 * _cosDeg(a.latitude), ky = 110540.0;
      final bx = (b.longitude - a.longitude) * kx, by = (b.latitude - a.latitude) * ky;
      final px = (p.longitude - a.longitude) * kx, py = (p.latitude - a.latitude) * ky;
      final l2 = bx * bx + by * by;
      final t = l2 == 0 ? 0.0 : ((px * bx + py * by) / l2).clamp(0.0, 1.0);
      final dx = px - t * bx, dy = py - t * by;
      final ecart = _racine(dx * dx + dy * dy);
      if (ecart < meilleur.$2) meilleur = (_cumul[i] + t * (_cumul[i + 1] - _cumul[i]), ecart, i);
    }
    return meilleur;
  }

  EtatGuidage mettreAJour(LatLng position) {
    // Fenêtre autour du dernier segment ; si on est loin, recherche sur tout le tracé
    final n = points.length - 1;
    var r = _projeter(position, (_segment - 5).clamp(0, n - 1), (_segment + 40).clamp(1, n));
    if (r.$2 > 60) r = _projeter(position, 0, n);
    _segment = r.$3;
    final parcouru = r.$1;
    Etape? suivante;
    for (final e in etapes) {
      if (e.abscisse > parcouru + 15) {
        suivante = e;
        break;
      }
    }
    return EtatGuidage(
      parcouru: parcouru,
      restant: (longueur - parcouru).clamp(0, longueur).toDouble(),
      ecart: r.$2,
      prochaine: suivante?.instruction,
      distanceProchaine: suivante == null ? null : suivante.abscisse - parcouru,
    );
  }
}

double _cosDeg(double deg) => math.cos(deg * math.pi / 180);

double _racine(double v) => v <= 0 ? 0 : math.sqrt(v);
