// Localisation du téléphone (geolocator), avec messages d'erreur en français.
import 'package:geolocator/geolocator.dart';
import 'package:latlong2/latlong.dart';

import 'api.dart';

const LocationSettings reglagesPosition = LocationSettings(accuracy: LocationAccuracy.high, distanceFilter: 5);

Future<void> verifierAutorisation() async {
  if (!await Geolocator.isLocationServiceEnabled()) {
    throw ApiException('La localisation est désactivée sur le téléphone. Activez-la puis réessayez.');
  }
  var p = await Geolocator.checkPermission();
  if (p == LocationPermission.denied) p = await Geolocator.requestPermission();
  if (p == LocationPermission.denied) throw ApiException('Autorisation de localisation refusée.');
  if (p == LocationPermission.deniedForever) {
    throw ApiException('Localisation refusée définitivement : autorisez-la dans les paramètres Android de l\'appli.');
  }
}

Future<LatLng> positionActuelle() async {
  await verifierAutorisation();
  final p = await Geolocator.getCurrentPosition(locationSettings: reglagesPosition)
      .timeout(const Duration(seconds: 20), onTimeout: () => throw ApiException('Position GPS introuvable (délai dépassé).'));
  return LatLng(p.latitude, p.longitude);
}

Stream<LatLng> fluxPosition() =>
    Geolocator.getPositionStream(locationSettings: reglagesPosition).map((p) => LatLng(p.latitude, p.longitude));
