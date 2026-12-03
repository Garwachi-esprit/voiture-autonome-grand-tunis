// Écran 2 : carte des itinéraires + cartes de détail (durée, prévision, bouchon, risque), profil modifiable.
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';
import 'package:material_ui/material_ui.dart';

import '../api.dart';
import '../reglages.dart';
import 'navigation.dart';
import 'recherche.dart' show profils;

const couleursRoutes = [Color(0xFF1A73E8), Color(0xFF8E24AA), Color(0xFF00897B), Color(0xFFEF6C00)];
const coulIa = Color(0xFFD81B60);

Color couleurRoute(int index, Itineraire it) => it.estIa ? coulIa : couleursRoutes[index % couleursRoutes.length];

Color couleurRisque(String niveau) => switch (niveau) {
      'eleve' => const Color(0xFFC62828),
      'moyen' => const Color(0xFFEF6C00),
      _ => const Color(0xFF2E7D32),
    };

TileLayer coucheOsm() => TileLayer(
      urlTemplate: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
      userAgentPackageName: 'tn.esprit.voitureautonome',
      maxZoom: 19,
    );

Widget attributionOsm() => SimpleAttributionLayer.singleLink(text: '© contributeurs OpenStreetMap');

class ResultatsEcran extends StatefulWidget {
  const ResultatsEcran({super.key, required this.reglages, required this.depart, required this.arrivee, required this.profil});
  final Reglages reglages;
  final Lieu depart;
  final Lieu arrivee;
  final String profil;

  @override
  State<ResultatsEcran> createState() => _ResultatsEcranState();
}

class _ResultatsEcranState extends State<ResultatsEcran> {
  final _carte = MapController();
  late String _profil = widget.profil;
  Resultat? _resultat;
  String? _erreur;
  bool _charge = true;
  int _choisi = 0;

  @override
  void initState() {
    super.initState();
    _calculer();
  }

  Future<void> _calculer() async {
    setState(() {
      _charge = true;
      _erreur = null;
    });
    try {
      final r = await widget.reglages.api.itineraires(widget.depart.position, widget.arrivee.position, _profil);
      if (!mounted) return;
      final reco = r.itineraires.indexWhere((i) => i.recommandee);
      setState(() {
        _resultat = r;
        _choisi = reco < 0 ? 0 : reco;
      });
      WidgetsBinding.instance.addPostFrameCallback((_) => _cadrer());
    } on ApiException catch (e) {
      if (mounted) setState(() => _erreur = e.message);
    } finally {
      if (mounted) setState(() => _charge = false);
    }
  }

  void _cadrer() {
    final r = _resultat;
    if (r == null) return;
    final pts = [for (final i in r.itineraires) ...i.points];
    if (pts.length < 2) return;
    try {
      _carte.fitCamera(CameraFit.bounds(
          bounds: LatLngBounds.fromPoints(pts), padding: const EdgeInsets.fromLTRB(32, 32, 32, 280)));
    } catch (_) {
      // carte pas encore affichée
    }
  }

  void _demarrer(Itineraire it, Color couleur) {
    Navigator.of(context).push(MaterialPageRoute(
      builder: (_) => NavigationEcran(reglages: widget.reglages, itineraire: it, couleur: couleur, arrivee: widget.arrivee),
    ));
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text('${widget.depart.nom} → ${widget.arrivee.nom}', overflow: TextOverflow.ellipsis),
        bottom: PreferredSize(
          preferredSize: const Size.fromHeight(52),
          child: Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: SegmentedButton<String>(
              segments: [for (final e in profils.entries) ButtonSegment(value: e.key, label: Text(e.value))],
              selected: {_profil},
              onSelectionChanged: _charge
                  ? null
                  : (s) {
                      setState(() => _profil = s.first);
                      _calculer();
                    },
            ),
          ),
        ),
      ),
      body: _corps(),
    );
  }

  Widget _corps() {
    if (_charge && _resultat == null) {
      return const Center(
        child: Padding(
          padding: EdgeInsets.all(24),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            CircularProgressIndicator(),
            SizedBox(height: 16),
            Text('Calcul en cours : trafic TomTom, prévision de notre ANN et itinéraire de l\'agent IA…',
                textAlign: TextAlign.center),
          ]),
        ),
      );
    }
    if (_erreur != null && _resultat == null) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            Icon(Icons.cloud_off, size: 48, color: Theme.of(context).colorScheme.error),
            const SizedBox(height: 12),
            Text(_erreur!, textAlign: TextAlign.center),
            const SizedBox(height: 16),
            Wrap(spacing: 8, children: [
              FilledButton.icon(onPressed: _calculer, icon: const Icon(Icons.refresh), label: const Text('Réessayer')),
              OutlinedButton.icon(
                onPressed: () => Navigator.of(context)
                    .push(MaterialPageRoute(builder: (_) => ReglagesEcran(reglages: widget.reglages))),
                icon: const Icon(Icons.settings),
                label: const Text('Réglages'),
              ),
            ]),
          ]),
        ),
      );
    }
    final r = _resultat!;
    final its = r.itineraires;
    // L'itinéraire choisi est dessiné en dernier (au-dessus des autres)
    final ordre = [for (var i = 0; i < its.length; i++) if (i != _choisi) i, _choisi];
    return Stack(children: [
      FlutterMap(
        mapController: _carte,
        options: MapOptions(
          initialCenter: widget.depart.position,
          initialZoom: 12,
          onMapReady: _cadrer,
        ),
        children: [
          coucheOsm(),
          PolylineLayer(polylines: [
            for (final i in ordre)
              Polyline(
                points: its[i].points,
                strokeWidth: i == _choisi ? 7 : 4,
                color: couleurRoute(i, its[i]).withValues(alpha: i == _choisi ? 1 : 0.45),
                borderStrokeWidth: i == _choisi ? 2 : 0,
                borderColor: Colors.white,
              ),
          ]),
          MarkerLayer(markers: [
            Marker(point: widget.depart.position, width: 36, height: 36,
                child: const Icon(Icons.trip_origin, color: Color(0xFF1B5E20), size: 28)),
            Marker(point: widget.arrivee.position, width: 40, height: 40, alignment: Alignment.topCenter,
                child: const Icon(Icons.place, color: Color(0xFFC62828), size: 40)),
            for (final raison in its[_choisi].raisons)
              if (raison.position != null)
                Marker(
                  point: raison.position!,
                  width: 22,
                  height: 22,
                  child: Tooltip(
                    message: raison.detail,
                    child: Icon(Icons.warning_rounded, size: 20, color: couleurRisque(its[_choisi].niveauRisque)),
                  ),
                ),
          ]),
          attributionOsm(),
        ],
      ),
      if (_charge) const LinearProgressIndicator(),
      DraggableScrollableSheet(
        initialChildSize: 0.42,
        minChildSize: 0.18,
        maxChildSize: 0.9,
        builder: (context, scroll) => Material(
          elevation: 8,
          borderRadius: const BorderRadius.vertical(top: Radius.circular(20)),
          color: Theme.of(context).colorScheme.surface,
          child: ListView(
            controller: scroll,
            padding: const EdgeInsets.fromLTRB(12, 8, 12, 24),
            children: [
              Center(
                child: Container(
                  width: 40,
                  height: 4,
                  margin: const EdgeInsets.only(bottom: 8),
                  decoration: BoxDecoration(color: Colors.grey.shade400, borderRadius: BorderRadius.circular(2)),
                ),
              ),
              if (_erreur != null) _bandeau(_erreur!, Icons.error_outline),
              for (final a in r.avertissements) _bandeau(a, Icons.info_outline),
              for (var i = 0; i < its.length; i++)
                CarteItineraire(
                  itineraire: its[i],
                  couleur: couleurRoute(i, its[i]),
                  choisi: i == _choisi,
                  onChoisir: () => setState(() => _choisi = i),
                  onDemarrer: () => _demarrer(its[i], couleurRoute(i, its[i])),
                ),
            ],
          ),
        ),
      ),
    ]);
  }

  Widget _bandeau(String texte, IconData icone) => Card(
        color: Theme.of(context).colorScheme.secondaryContainer,
        child: ListTile(dense: true, leading: Icon(icone), title: Text(texte)),
      );
}

class CarteItineraire extends StatelessWidget {
  const CarteItineraire({
    super.key,
    required this.itineraire,
    required this.couleur,
    required this.choisi,
    required this.onChoisir,
    required this.onDemarrer,
  });
  final Itineraire itineraire;
  final Color couleur;
  final bool choisi;
  final VoidCallback onChoisir;
  final VoidCallback onDemarrer;

  @override
  Widget build(BuildContext context) {
    final it = itineraire;
    final t = Theme.of(context).textTheme;
    final bouchon = it.probaBouchon == null ? '—' : '${(it.probaBouchon! * 100).round()} %';
    return Card(
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(14),
        side: BorderSide(color: choisi ? couleur : Colors.transparent, width: 2),
      ),
      child: InkWell(
        borderRadius: BorderRadius.circular(14),
        onTap: onChoisir,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(14, 12, 14, 6),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [
              Container(width: 6, height: 22, decoration: BoxDecoration(color: couleur, borderRadius: BorderRadius.circular(3))),
              const SizedBox(width: 8),
              Expanded(child: Text(it.nom, style: t.titleMedium)),
            ]),
            const SizedBox(height: 6),
            Wrap(spacing: 6, runSpacing: 4, children: [
              if (it.recommandee) const Badge2(texte: 'Recommandé', couleur: Color(0xFF1B5E20)),
              Badge2(texte: libelleRisque(it.niveauRisque), couleur: couleurRisque(it.niveauRisque)),
            ]),
            const SizedBox(height: 6),
            Text('${it.source} · ${formatDistance(it.distanceM)}', style: t.bodySmall),
            const SizedBox(height: 4),
            Text(formatDuree(it.dureeMaintenantS), style: t.headlineMedium?.copyWith(fontWeight: FontWeight.bold)),
            Text('Dans 15 min : ${formatDuree(it.dureePrevueS['15'])} · dans 30 min : ${formatDuree(it.dureePrevueS['30'])}'),
            Text('Retard trafic : ${formatDuree(it.retardS)} · Bouchon : $bouchon'),
            Text('Virages à gauche sans feu : ${it.gauchesSansFeu}'),
            Theme(
              data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
              child: ExpansionTile(
                tilePadding: EdgeInsets.zero,
                childrenPadding: const EdgeInsets.only(bottom: 4),
                title: Text('Risque : ${it.pointsRisque.toStringAsFixed(1)} points', style: t.bodyMedium),
                children: [
                  if (it.raisons.isEmpty) const ListTile(dense: true, title: Text('Aucun point de risque particulier')),
                  for (final r in it.raisons)
                    ListTile(
                      dense: true,
                      contentPadding: EdgeInsets.zero,
                      leading: Icon(Icons.warning_amber, color: couleurRisque(it.niveauRisque)),
                      title: Text(r.detail),
                      trailing: Text('+${r.points.toStringAsFixed(1)}'),
                    ),
                ],
              ),
            ),
            Align(
              alignment: Alignment.centerRight,
              child: FilledButton.icon(
                onPressed: it.points.length < 2 ? null : onDemarrer,
                icon: const Icon(Icons.navigation),
                label: const Text('Démarrer'),
              ),
            ),
          ]),
        ),
      ),
    );
  }
}

class Badge2 extends StatelessWidget {
  const Badge2({super.key, required this.texte, required this.couleur});
  final String texte;
  final Color couleur;

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
        decoration: BoxDecoration(color: couleur, borderRadius: BorderRadius.circular(12)),
        child: Text(texte, style: const TextStyle(color: Colors.white, fontSize: 12, fontWeight: FontWeight.w600)),
      );
}

/// Pour le cadrage et la navigation : LatLng -> distance (m)
const Distance distanceGeo = Distance();
