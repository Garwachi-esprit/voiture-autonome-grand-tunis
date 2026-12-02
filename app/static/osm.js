// Carte du réseau réel : recherche (autocomplétion via le backend), itinéraires TomTom notés par l'ANN,
// itinéraire IA, risque. Aucune clé ici : tout passe par l'API du serveur.
"use strict";

const COULEURS = ["#0b57d0", "#7c4dff", "#00897b", "#e8710a"];
const NIVEAUX = { faible: "Risque faible", moyen: "Risque moyen", eleve: "Risque élevé" };
const carte = L.map("carte").setView([36.81, 10.18], 12);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19, attribution: "&copy; contributeurs OpenStreetMap",
}).addTo(carte);

const points = { origine: null, destination: null };
const marqueurs = {};
let couches = [], selection = null, dernier = null;

// ------------------------------------------------------------------ utilitaires
function el(tag, attrs = {}, ...enfants) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") n.className = v; else if (k === "style") n.style.cssText = v; else n.setAttribute(k, v);
  }
  for (const e of enfants) n.append(e instanceof Node ? e : document.createTextNode(String(e)));
  return n;
}
const minutes = (s) => (s == null ? "—" : `${Math.round(s / 60)} min`);
function etat(texte, erreur = false) {
  const n = document.getElementById("etat");
  n.textContent = texte;
  n.className = erreur ? "erreur" : "";
}

// ------------------------------------------------------------------ choix des lieux
function poser(qui, lat, lon, libelle) {
  points[qui] = { lat, lon };
  if (marqueurs[qui]) carte.removeLayer(marqueurs[qui]);
  marqueurs[qui] = L.marker([lat, lon], { title: qui === "origine" ? "Départ" : "Arrivée" })
    .bindTooltip(qui === "origine" ? "Départ" : "Arrivée", { permanent: true, direction: "top" }).addTo(carte);
  if (libelle) document.getElementById(qui).value = libelle;
  document.getElementById("calculer").disabled = !(points.origine && points.destination);
}

carte.on("click", (ev) => {
  const qui = !points.origine || (points.origine && points.destination) ? "origine" : "destination";
  if (qui === "origine" && points.destination) { points.destination = null; carte.removeLayer(marqueurs.destination); }
  poser(qui, ev.latlng.lat, ev.latlng.lng, `${ev.latlng.lat.toFixed(5)}, ${ev.latlng.lng.toFixed(5)}`);
});

// Autocomplétion : au moins 3 caractères, attente de 400 ms sans frappe avant d'appeler le serveur
function autocompletion(qui) {
  const champ = document.getElementById(qui), liste = document.getElementById(`sugg-${qui}`);
  let minuterie = null, requete = 0;
  champ.addEventListener("input", () => {
    clearTimeout(minuterie);
    points[qui] = null;
    document.getElementById("calculer").disabled = true;
    const q = champ.value.trim();
    if (q.length < 3) { liste.replaceChildren(); return; }
    minuterie = setTimeout(async () => {
      const id = ++requete;
      try {
        const r = await fetch(`/api/lieux?q=${encodeURIComponent(q)}`);
        const lieux = await r.json();
        if (id !== requete) return;                      // une frappe plus récente a déjà relancé
        if (!r.ok) { etat(lieux.erreur || "recherche indisponible", true); return; }
        liste.replaceChildren(...lieux.map((l) => {
          const li = el("li", {}, l.libelle || l.nom);
          li.addEventListener("mousedown", (e) => {
            e.preventDefault();
            poser(qui, l.lat, l.lon, l.libelle || l.nom);
            liste.replaceChildren();
            carte.panTo([l.lat, l.lon]);
          });
          return li;
        }));
      } catch { etat("serveur injoignable", true); }
    }, 400);
  });
  champ.addEventListener("blur", () => setTimeout(() => liste.replaceChildren(), 150));
}
autocompletion("origine");
autocompletion("destination");

// ------------------------------------------------------------------ itinéraires
document.getElementById("calculer").addEventListener("click", calculer);
document.querySelectorAll("input[name=profil]").forEach((r) => r.addEventListener("change", () => {
  if (points.origine && points.destination && dernier) calculer();
}));

async function calculer() {
  const depart = document.getElementById("depart").value;
  const profil = document.querySelector("input[name=profil]:checked").value;
  const bouton = document.getElementById("calculer");
  bouton.disabled = true;
  etat("Calcul en cours (TomTom, prévision ANN, itinéraire IA)…");
  try {
    const r = await fetch("/api/itineraires", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ origine: points.origine, destination: points.destination, depart: depart || null, profil }),
    });
    const d = await r.json();
    if (!r.ok) { etat(d.erreur || "erreur", true); return; }
    dernier = d;
    afficher(d);
    const dep = new Date(d.depart);
    etat(`Départ ${dep.toLocaleString("fr-FR", { weekday: "long", hour: "2-digit", minute: "2-digit" })}` +
         (d.pluie_mm_h ? ` · pluie ${d.pluie_mm_h} mm/h` : ""));
  } catch { etat("serveur injoignable", true); }
  finally { bouton.disabled = false; }
}

function afficher(d) {
  couches.forEach((c) => carte.removeLayer(c));
  couches = [];
  const zone = document.getElementById("resultats");
  zone.replaceChildren();
  for (const a of d.avertissements) zone.append(el("div", { class: "avert" }, a));
  const limites = L.latLngBounds([]);
  d.itineraires.forEach((it, i) => {
    const couleur = COULEURS[i % COULEURS.length];
    const ligne = L.polyline(it.polyline, {
      color: couleur, weight: it.recommandee ? 7 : 5, opacity: 0.85, dashArray: it.id === "ia" ? "10 8" : null,
    }).bindTooltip(it.nom).addTo(carte);
    ligne.on("click", () => choisir(i));
    couches.push(ligne);
    limites.extend(ligne.getBounds());
    zone.append(carteItineraire(it, i, couleur));
  });
  carte.fitBounds(limites, { padding: [30, 30] });
  choisir(d.itineraires.findIndex((it) => it.recommandee));
}

function carteItineraire(it, i, couleur) {
  const titre = el("h2", {}, it.nom);
  if (it.recommandee) titre.append(el("span", { class: "badge reco" }, "Recommandé"));
  titre.append(el("span", { class: `badge ${it.risque.niveau}` }, NIVEAUX[it.risque.niveau]));
  const p = it.duree_prevue_s;
  const raisons = el("ul", {}, ...it.risque.raisons.map((r) => el("li", {}, `${r.detail} (+${r.points})`)));
  const carteN = el("div", { class: "carte-itin", style: `--couleur:${couleur}` },
    titre,
    el("div", { class: "source" }, `${it.source} · ${(it.distance_m / 1000).toFixed(1)} km`),
    el("div", { class: "temps" }, minutes(it.duree_maintenant_s)),
    el("div", { class: "ligne" },
      el("span", {}, `Dans 15 min : ${minutes(p["15"])}`), el("span", {}, `30 min : ${minutes(p["30"])}`)),
    el("div", { class: "ligne" },
      el("span", {}, it.retard_s != null ? `Retard TomTom : ${minutes(it.retard_s)}` : `Durée : ${it.source_duree || "modèle"}`),
      el("span", {}, `Bouchon : ${it.proba_bouchon == null ? "—" : Math.round(it.proba_bouchon * 100) + " %"}`),
      el("span", {}, `Gauches sans feu : ${it.gauches_sans_feu}`)),
    el("details", {}, el("summary", {}, `Risque : ${it.risque.points} points (${it.risque.par_10km} / 10 km)`), raisons));
  carteN.addEventListener("click", () => choisir(i));
  return carteN;
}

function choisir(i) {
  selection = i;
  document.querySelectorAll(".carte-itin").forEach((c, k) => c.classList.toggle("selection", k === i));
  couches.forEach((c, k) => { if (c.setStyle) c.setStyle({ opacity: k === i ? 0.95 : 0.35 }); if (k === i) c.bringToFront(); });
  // Points de risque de l'itinéraire choisi
  couches.filter((c) => c.options && c.options.risque).forEach((c) => carte.removeLayer(c));
  couches = couches.filter((c) => !(c.options && c.options.risque));
  for (const r of dernier.itineraires[i].risque.raisons) {
    if (r.lat == null) continue;
    couches.push(L.circleMarker([r.lat, r.lon], { radius: 6, color: "#b3261e", fillOpacity: 0.8, risque: true })
      .bindTooltip(`${r.detail} (+${r.points})`).addTo(carte));
  }
}
