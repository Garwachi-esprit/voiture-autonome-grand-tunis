// Écran 1 : départ / arrivée (autocomplétion via /api/lieux) et profil de conduite.
import 'dart:async';

import 'package:latlong2/latlong.dart';
import 'package:material_ui/material_ui.dart';

import '../api.dart';
import '../position.dart';
import '../reglages.dart';
import 'resultats.dart';

const profils = {'rapide': 'Rapide', 'equilibre': 'Équilibré', 'sur': 'Sûr'};

class RechercheEcran extends StatefulWidget {
  const RechercheEcran({super.key, required this.reglages});
  final Reglages reglages;

  @override
  State<RechercheEcran> createState() => _RechercheEcranState();
}

class _RechercheEcranState extends State<RechercheEcran> {
  Lieu? _depart;
  Lieu? _arrivee;
  String _profil = 'equilibre';
  final _cleDepart = GlobalKey<ChampLieuState>();
  final _cleArrivee = GlobalKey<ChampLieuState>();

  void _exemple() {
    _cleDepart.currentState?.choisir(Lieu(nom: 'Bab Bhar', libelle: 'Bab Bhar, Tunis', position: const LatLng(36.7995, 10.1797)));
    _cleArrivee.currentState?.choisir(
        Lieu(nom: 'Aéroport Tunis-Carthage', libelle: 'Aéroport Tunis-Carthage', position: const LatLng(36.8478, 10.2179)));
  }

  void _calculer() {
    if (_depart == null || _arrivee == null) return;
    FocusScope.of(context).unfocus();
    Navigator.of(context).push(MaterialPageRoute(
      builder: (_) => ResultatsEcran(reglages: widget.reglages, depart: _depart!, arrivee: _arrivee!, profil: _profil),
    ));
  }

  @override
  Widget build(BuildContext context) {
    final pret = _depart != null && _arrivee != null;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Itinéraires Grand Tunis'),
        actions: [
          IconButton(
            tooltip: 'Réglages',
            icon: const Icon(Icons.settings),
            onPressed: () => Navigator.of(context)
                .push(MaterialPageRoute(builder: (_) => ReglagesEcran(reglages: widget.reglages))),
          ),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Text('Trafic en direct, prévision par notre réseau de neurones et risque de chaque trajet.',
              style: Theme.of(context).textTheme.bodyMedium),
          const SizedBox(height: 16),
          ChampLieu(
            key: _cleDepart,
            label: 'Départ',
            icone: Icons.trip_origin,
            reglages: widget.reglages,
            avecMaPosition: true,
            onChoisi: (l) => setState(() => _depart = l),
          ),
          const SizedBox(height: 12),
          ChampLieu(
            key: _cleArrivee,
            label: 'Arrivée',
            icone: Icons.place,
            reglages: widget.reglages,
            onChoisi: (l) => setState(() => _arrivee = l),
          ),
          const SizedBox(height: 16),
          Text('Profil', style: Theme.of(context).textTheme.titleSmall),
          const SizedBox(height: 8),
          SegmentedButton<String>(
            segments: [
              for (final e in profils.entries) ButtonSegment(value: e.key, label: Text(e.value)),
            ],
            selected: {_profil},
            onSelectionChanged: (s) => setState(() => _profil = s.first),
          ),
          const SizedBox(height: 4),
          Text(
            switch (_profil) {
              'rapide' => 'Le plus court en temps, le risque compte peu.',
              'sur' => 'Évite les manoeuvres dangereuses quitte à perdre quelques minutes.',
              _ => 'Compromis entre durée et risque.',
            },
            style: Theme.of(context).textTheme.bodySmall,
          ),
          const SizedBox(height: 20),
          FilledButton.icon(
            key: const Key('bouton_calculer'),
            onPressed: pret ? _calculer : null,
            icon: const Icon(Icons.alt_route),
            label: const Text('Calculer les itinéraires'),
          ),
          const SizedBox(height: 8),
          TextButton(onPressed: _exemple, child: const Text('Exemple : Bab Bhar → Aéroport Tunis-Carthage')),
        ],
      ),
    );
  }
}

/// Champ texte avec suggestions (≥ 3 lettres, 400 ms après la dernière frappe).
class ChampLieu extends StatefulWidget {
  const ChampLieu({
    super.key,
    required this.label,
    required this.icone,
    required this.reglages,
    required this.onChoisi,
    this.avecMaPosition = false,
  });
  final String label;
  final IconData icone;
  final Reglages reglages;
  final ValueChanged<Lieu?> onChoisi;
  final bool avecMaPosition;

  @override
  State<ChampLieu> createState() => ChampLieuState();
}

class ChampLieuState extends State<ChampLieu> {
  final _ctrl = TextEditingController();
  Timer? _minuteur;
  List<Lieu> _suggestions = [];
  bool _charge = false;
  String? _erreur;
  int _requete = 0;

  @override
  void dispose() {
    _minuteur?.cancel();
    _ctrl.dispose();
    super.dispose();
  }

  void choisir(Lieu l) {
    _minuteur?.cancel();
    setState(() {
      _ctrl.text = l.libelle;
      _suggestions = [];
      _erreur = null;
    });
    widget.onChoisi(l);
  }

  void _saisie(String texte) {
    widget.onChoisi(null);
    _minuteur?.cancel();
    if (texte.trim().length < 3) {
      setState(() => _suggestions = []);
      return;
    }
    _minuteur = Timer(const Duration(milliseconds: 400), () => _chercher(texte));
  }

  Future<void> _chercher(String texte) async {
    final n = ++_requete;
    setState(() {
      _charge = true;
      _erreur = null;
    });
    try {
      final r = await widget.reglages.api.lieux(texte);
      if (n != _requete || !mounted) return;
      setState(() => _suggestions = r);
      if (r.isEmpty) setState(() => _erreur = 'Aucun lieu trouvé');
    } on ApiException catch (e) {
      if (n == _requete && mounted) setState(() => _erreur = e.message);
    } finally {
      if (n == _requete && mounted) setState(() => _charge = false);
    }
  }

  Future<void> _maPosition() async {
    setState(() {
      _charge = true;
      _erreur = null;
    });
    try {
      final p = await positionActuelle();
      choisir(Lieu(nom: 'Ma position', libelle: 'Ma position', position: p));
    } on ApiException catch (e) {
      if (mounted) setState(() => _erreur = e.message);
    } finally {
      if (mounted) setState(() => _charge = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        TextField(
          controller: _ctrl,
          onChanged: _saisie,
          textInputAction: TextInputAction.search,
          decoration: InputDecoration(
            border: const OutlineInputBorder(),
            labelText: widget.label,
            hintText: 'Tapez au moins 3 lettres',
            prefixIcon: Icon(widget.icone),
            errorText: _erreur,
            errorMaxLines: 3,
            suffixIcon: _charge
                ? const Padding(
                    padding: EdgeInsets.all(12),
                    child: SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2)))
                : widget.avecMaPosition
                    ? IconButton(tooltip: 'Ma position', icon: const Icon(Icons.my_location), onPressed: _maPosition)
                    : null,
          ),
        ),
        if (_suggestions.isNotEmpty)
          Card(
            margin: const EdgeInsets.only(top: 4),
            child: Column(children: [
              for (final l in _suggestions)
                ListTile(
                  dense: true,
                  leading: const Icon(Icons.location_on_outlined),
                  title: Text(l.nom),
                  subtitle: l.libelle != l.nom ? Text(l.libelle) : null,
                  onTap: () => choisir(l),
                ),
            ]),
          ),
      ],
    );
  }
}
