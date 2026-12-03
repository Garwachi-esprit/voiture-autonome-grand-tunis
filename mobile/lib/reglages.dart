// Adresse du serveur : valeur de compilation (--dart-define=API_URL=...) modifiable dans l'appli.
import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'api.dart';

const String urlParDefaut = String.fromEnvironment('API_URL', defaultValue: 'http://192.168.1.10:5000');
const String _cle = 'serveur_url';

class Reglages extends ChangeNotifier {
  Reglages(this._prefs) : _url = _prefs.getString(_cle) ?? urlParDefaut;

  final SharedPreferences _prefs;
  String _url;

  String get url => _url;
  ApiClient get api => ApiClient(_url);

  static Future<Reglages> charger() async => Reglages(await SharedPreferences.getInstance());

  Future<void> definirUrl(String saisie) async {
    _url = ApiClient.normaliserUrl(saisie);
    await _prefs.setString(_cle, _url);
    notifyListeners();
  }

  Future<void> reinitialiser() async {
    _url = urlParDefaut;
    await _prefs.remove(_cle);
    notifyListeners();
  }
}

class ReglagesEcran extends StatefulWidget {
  const ReglagesEcran({super.key, required this.reglages});
  final Reglages reglages;

  @override
  State<ReglagesEcran> createState() => _ReglagesEcranState();
}

class _ReglagesEcranState extends State<ReglagesEcran> {
  late final TextEditingController _ctrl = TextEditingController(text: widget.reglages.url);
  bool _test = false;
  String? _resultat;
  bool _ok = false;

  @override
  void dispose() {
    _ctrl.dispose();
    super.dispose();
  }

  Future<void> _tester() async {
    setState(() {
      _test = true;
      _resultat = null;
    });
    try {
      final s = await ApiClient(_ctrl.text).sante();
      _ok = true;
      _resultat = 'Connecté : réseau de ${s.carrefours} carrefours, '
          'ANN ${s.ann ? 'chargée' : 'absente'}, agent IA ${s.agentIa ? 'chargé' : 'absent'}.';
    } on ApiException catch (e) {
      _ok = false;
      _resultat = e.message;
    } finally {
      if (mounted) setState(() => _test = false);
    }
  }

  Future<void> _enregistrer() async {
    await widget.reglages.definirUrl(_ctrl.text);
    _ctrl.text = widget.reglages.url;
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Adresse du serveur enregistrée')));
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(title: const Text('Réglages')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Text('Serveur', style: theme.textTheme.titleMedium),
          const SizedBox(height: 8),
          TextField(
            key: const Key('champ_serveur'),
            controller: _ctrl,
            keyboardType: TextInputType.url,
            decoration: const InputDecoration(
              border: OutlineInputBorder(),
              labelText: 'Adresse du serveur',
              hintText: 'http://192.168.1.20:5000',
              helperText: 'Adresse IPv4 du PC (ipconfig) et port 5000. Même Wi-Fi que le téléphone.',
            ),
          ),
          const SizedBox(height: 12),
          Wrap(spacing: 8, runSpacing: 8, children: [
            FilledButton.icon(onPressed: _enregistrer, icon: const Icon(Icons.save), label: const Text('Enregistrer')),
            OutlinedButton.icon(
              onPressed: _test ? null : _tester,
              icon: _test
                  ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                  : const Icon(Icons.wifi_tethering),
              label: const Text('Tester la connexion'),
            ),
            TextButton(
              onPressed: () async {
                await widget.reglages.reinitialiser();
                setState(() => _ctrl.text = widget.reglages.url);
              },
              child: const Text('Valeur par défaut'),
            ),
          ]),
          if (_resultat != null) ...[
            const SizedBox(height: 16),
            Card(
              color: _ok ? theme.colorScheme.primaryContainer : theme.colorScheme.errorContainer,
              child: ListTile(
                leading: Icon(_ok ? Icons.check_circle : Icons.error_outline),
                title: Text(_resultat!),
              ),
            ),
          ],
          const SizedBox(height: 24),
          Text('Par défaut : $urlParDefaut', style: theme.textTheme.bodySmall),
        ],
      ),
    );
  }
}
