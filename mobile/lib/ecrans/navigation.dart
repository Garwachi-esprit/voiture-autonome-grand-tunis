// Écran 3 : suivi en route. Position GPS sur la carte, prochaine instruction, re-vérification toutes les
// 3 minutes (/api/suivi) avec alerte si un bouchon est prévu ; ou ouverture d'une appli de navigation.
import 'dart:async';

import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../api.dart';
import '../guidage.dart';
import '../position.dart';
import '../reglages.dart';
import 'resultats.dart' show attributionOsm, coucheOsm;

const periodeVerification = Duration(minutes: 3);

IconData iconeInstruction(String? texte) {
  final t = (texte ?? '').toLowerCase();
  if (t.contains('arriv')) return Icons.flag;
  if (t.contains('rond-point')) return Icons.roundabout_right;
  if (t.contains('demi-tour')) return Icons.u_turn_left;
  if (t.contains('légèrement à gauche') || t.contains('serrez à gauche')) return Icons.turn_slight_left;
  if (t.contains('légèrement à droite') || t.contains('serrez à droite')) return Icons.turn_slight_right;
  if (t.contains('gauche')) return Icons.turn_left;
  if (t.contains('droite')) return Icons.turn_right;
  return Icons.straight;
}

class NavigationEcran extends StatefulWidget {
  const NavigationEcran({
    super.key,
    required this.reglages,
    required this.itineraire,
    required this.couleur,
    required this.arrivee,
  });
  final Reglages reglages;
  final Itineraire itineraire;
  final Color couleur;
  final Lieu arrivee;

  @override
  State<NavigationEcran> createState() => _NavigationEcranState();
}

class _NavigationEcranState extends State<NavigationEcran> {
  final _carte = MapController();
  late final Guidage _guidage = Guidage(widget.itineraire.points, widget.itineraire.instructions);
  StreamSubscription<LatLng>? _abonnement;
  Timer? _minuteur;
  LatLng? _position;
  EtatGuidage? _etat;
  bool _suivre = true;
  String? _erreurGps;
  Suivi? _dernierSuivi;
  DateTime? _heureSuivi;
  bool _verification = false;

  @override
  void initState() {
    super.initState();
    _demarrerGps();
    _minuteur = Timer.periodic(periodeVerification, (_) => _verifier());
  }

  @override
  void dispose() {
    _abonnement?.cancel();
    _minuteur?.cancel();
    super.dispose();
  }

  Future<void> _demarrerGps() async {
    try {
      await verifierAutorisation();
      _abonnement = fluxPosition().listen(_nouvellePosition, onError: (Object e) {
        if (mounted) setState(() => _erreurGps = 'GPS indisponible : $e');
      });
    } on ApiException catch (e) {
      if (mounted) setState(() => _erreurGps = e.message);
    }
  }

  void _nouvellePosition(LatLng p) {
    final premiere = _position == null;
    setState(() {
      _position = p;
      _erreurGps = null;
      _etat = _guidage.mettreAJour(p);
    });
    if (_suivre) _carte.move(p, premiere ? 17 : _carte.camera.zoom);
    if (premiere) _verifier();
  }

  Future<void> _verifier() async {
    final p = _position;
    if (p == null || _verification || widget.itineraire.troncons.isEmpty) return;
    setState(() => _verification = true);
    try {
      final s = await widget.reglages.api.suivi(widget.itineraire.troncons, p);
      if (!mounted) return;
      setState(() {
        _dernierSuivi = s;
        _heureSuivi = DateTime.now();
      });
      if (s.alerte) _alerte(s.messages.join('\n'));
    } on ApiException catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Re-vérification impossible : ${e.message}')));
      }
    } finally {
      if (mounted) setState(() => _verification = false);
    }
  }

  void _alerte(String message) {
    showDialog<void>(
      context: context,
      builder: (c) => AlertDialog(
        icon: const Icon(Icons.traffic, color: Color(0xFFC62828), size: 36),
        title: const Text('Bouchon prévu sur votre route'),
        content: Text(message),
        actions: [
          TextButton(onPressed: () => Navigator.of(c).pop(), child: const Text('Continuer')),
          FilledButton(
            onPressed: () {
              Navigator.of(c).pop();
              Navigator.of(context).pop(); // retour aux itinéraires pour en choisir un autre
            },
            child: const Text('Voir les itinéraires'),
          ),
        ],
      ),
    );
  }

  Future<void> _appliExterne() async {
    final d = widget.arrivee.position;
    final google = Uri.parse('google.navigation:q=${d.latitude},${d.longitude}&mode=d');
    final geo = Uri.parse('geo:${d.latitude},${d.longitude}?q=${d.latitude},${d.longitude}(${Uri.encodeComponent(widget.arrivee.nom)})');
    for (final u in [google, geo]) {
      try {
        if (await launchUrl(u, mode: LaunchMode.externalApplication)) return;
      } catch (_) {
        // on essaie le suivant
      }
    }
    if (mounted) {
      ScaffoldMessenger.of(context)
          .showSnackBar(const SnackBar(content: Text('Aucune application de navigation trouvée sur le téléphone')));
    }
  }

  @override
  Widget build(BuildContext context) {
    final it = widget.itineraire;
    final e = _etat;
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(
        title: Text(it.nom),
        actions: [
          IconButton(
            tooltip: 'Ouvrir dans une appli de navigation',
            icon: const Icon(Icons.open_in_new),
            onPressed: _appliExterne,
          ),
        ],
      ),
      body: Column(children: [
        // Bandeau d'instruction
        Material(
          color: widget.couleur,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
            child: Row(children: [
              Icon(iconeInstruction(e?.arrive == true ? 'arrivé' : e?.prochaine?.texte), color: Colors.white, size: 36),
              const SizedBox(width: 12),
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text(
                    _texteInstruction(e),
                    style: theme.textTheme.titleMedium?.copyWith(color: Colors.white, fontWeight: FontWeight.bold),
                  ),
                  if (e?.distanceProchaine != null && !e!.arrive)
                    Text('dans ${formatDistance(e.distanceProchaine!)}',
                        style: theme.textTheme.bodyMedium?.copyWith(color: Colors.white)),
                ]),
              ),
            ]),
          ),
        ),
        if (_erreurGps != null)
          MaterialBanner(
            content: Text(_erreurGps!),
            leading: const Icon(Icons.gps_off),
            actions: [TextButton(onPressed: _demarrerGps, child: const Text('Réessayer'))],
          ),
        if (e != null && e.horsTrace && !e.arrive)
          MaterialBanner(
            content: Text('Vous êtes à ${formatDistance(e.ecart)} du trajet prévu.'),
            leading: const Icon(Icons.wrong_location),
            actions: [TextButton(onPressed: () => Navigator.of(context).pop(), child: const Text('Recalculer'))],
          ),
        Expanded(
          child: Stack(children: [
            FlutterMap(
              mapController: _carte,
              options: MapOptions(
                initialCenter: it.points.first,
                initialZoom: 15,
                onPositionChanged: (camera, geste) {
                  if (geste && _suivre) setState(() => _suivre = false);
                },
              ),
              children: [
                coucheOsm(),
                PolylineLayer(polylines: [
                  Polyline(points: it.points, strokeWidth: 7, color: widget.couleur, borderStrokeWidth: 2, borderColor: Colors.white),
                ]),
                MarkerLayer(markers: [
                  Marker(point: widget.arrivee.position, width: 40, height: 40, alignment: Alignment.topCenter,
                      child: const Icon(Icons.place, color: Color(0xFFC62828), size: 40)),
                  if (_position != null)
                    Marker(
                      point: _position!,
                      width: 26,
                      height: 26,
                      child: Container(
                        decoration: BoxDecoration(
                          color: const Color(0xFF1A73E8),
                          shape: BoxShape.circle,
                          border: Border.all(color: Colors.white, width: 3),
                          boxShadow: const [BoxShadow(blurRadius: 4, color: Colors.black26)],
                        ),
                      ),
                    ),
                ]),
                attributionOsm(),
              ],
            ),
            if (!_suivre)
              Positioned(
                right: 16,
                bottom: 16,
                child: FloatingActionButton.small(
                  tooltip: 'Recentrer',
                  onPressed: () {
                    setState(() => _suivre = true);
                    if (_position != null) _carte.move(_position!, 17);
                  },
                  child: const Icon(Icons.my_location),
                ),
              ),
          ]),
        ),
        // Pied : restant + état de la re-vérification
        Material(
          elevation: 8,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(16, 10, 16, 14),
            child: Row(children: [
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
                  Text(
                    e == null ? 'En attente du GPS…' : 'Reste ${formatDistance(e.restant)}'
                        '${_dernierSuivi?.minutesRestantes != null ? ' · ~${_dernierSuivi!.minutesRestantes!.round()} min' : ''}',
                    style: theme.textTheme.titleMedium,
                  ),
                  Text(
                    _heureSuivi == null
                        ? 'Trafic re-vérifié toutes les 3 min'
                        : 'Trafic vérifié à ${_heureSuivi!.hour.toString().padLeft(2, '0')}:'
                            '${_heureSuivi!.minute.toString().padLeft(2, '0')}'
                            '${_dernierSuivi!.alerte ? ' : bouchon prévu' : ' : rien à signaler'}',
                    style: theme.textTheme.bodySmall,
                  ),
                ]),
              ),
              IconButton.filledTonal(
                tooltip: 'Vérifier le trafic maintenant',
                onPressed: _verification ? null : _verifier,
                icon: _verification
                    ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                    : const Icon(Icons.refresh),
              ),
            ]),
          ),
        ),
      ]),
    );
  }

  String _texteInstruction(EtatGuidage? e) {
    if (e == null) return 'Rejoignez le point de départ';
    if (e.arrive) return 'Vous êtes arrivé';
    return e.prochaine?.texte ?? 'Continuez tout droit jusqu\'à l\'arrivée';
  }
}
