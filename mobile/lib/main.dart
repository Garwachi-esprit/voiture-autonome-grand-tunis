import 'package:material_ui/material_ui.dart';

import 'ecrans/recherche.dart';
import 'reglages.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final reglages = await Reglages.charger();
  runApp(VoitureAutonomeApp(reglages: reglages));
}

class VoitureAutonomeApp extends StatelessWidget {
  const VoitureAutonomeApp({super.key, required this.reglages});
  final Reglages reglages;

  @override
  Widget build(BuildContext context) {
    const graine = Color(0xFF0B57D0);
    return MaterialApp(
      title: 'Voiture Autonome',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(colorScheme: ColorScheme.fromSeed(seedColor: graine), useMaterial3: true),
      darkTheme: ThemeData(
          colorScheme: ColorScheme.fromSeed(seedColor: graine, brightness: Brightness.dark), useMaterial3: true),
      home: RechercheEcran(reglages: reglages),
    );
  }
}
