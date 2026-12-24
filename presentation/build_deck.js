// Génère presentation/MedChain_Avancement.pptx  —  node build_deck.js
// Les graphiques sont natifs et alimentés par node/experiments/results/*.csv
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const Fa = require("react-icons/fa6");

// jszip est fourni avec pptxgenjs
const JSZip = require(require.resolve("jszip", { paths: [require.resolve("pptxgenjs")] }));

const RES = path.join(__dirname, "..", "node", "experiments", "results");
const OUT = path.join(__dirname, "MedChain_Avancement.pptx");

// ------------------------------------------------------------------ thème
const HEX = {
  dk1: "1A1A1A", lt1: "FFFFFF", dk2: "0F2E3D", lt2: "EAF4F5",
  accent1: "0E7C86", accent2: "E0574A", accent3: "5B4BB7", accent4: "C98A12", accent5: "257DE0", accent6: "00B894",
  hlink: "0E7C86", folHlink: "5B4BB7",
};
const THEME = { name: "MedChain", headFontFace: "Cambria", bodyFontFace: "Calibri", colors: HEX };
const GRAY = "666666";
const CHART = ["257DE0", "F47230", "00B894"];           // palette catégorielle validée (ordre fixe)

// ------------------------------------------------------------------ données
function readCsv(name) {
  const [head, ...rows] = fs.readFileSync(path.join(RES, `${name}.csv`), "utf8").trim().split(/\r?\n/);
  const cols = head.split(",");
  return rows.map((r) => Object.fromEntries(r.split(",").map((v, i) => [cols[i], v])));
}
const E1 = readCsv("E1_charge_progressive");
const E2 = readCsv("E2_byzantins").filter((r) => r.faute === "byzantine");
const E3 = readCsv("E3_adaptatif_vs_fixe");
const n = (x) => Number(x);
const fr = (x, d = 0) => n(x).toFixed(d).replace(".", ",");
const pct = (a, b) => Math.round((100 * (n(a) - n(b))) / n(b));
const e3 = (load, cfg) => E3.find((r) => r.charge_tx_s === String(load) && r.configuration === cfg);
const A100 = e3(100, "adaptatif (CMC)"), S100 = e3(100, "tout STRICT");
const A400 = e3(400, "adaptatif (CMC)"), S400 = e3(400, "tout STRICT");
const e2 = (p, rep) => 100 * n(E2.find((r) => r.proportion === p && r.reputation === rep).taux_finalite_blocs);
const e1 = (load) => E1.find((r) => r.charge_tx_s === String(load));

// ------------------------------------------------------------------ icônes
async function icon(Comp, color, size = 256) {
  const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(Comp, { color: "#" + color, size }));
  const png = await sharp(Buffer.from(svg)).resize(size, size).png().toBuffer();
  return "image/png;base64," + png.toString("base64");
}

async function main() {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5 in
  pres.title = "MedChain — Point d'avancement";
  pres.author = "Équipe MedChain";
  pres.subject = "Projet 2 Santé — Consensus Médical Contextuel";
  pres.company = "Équipe MedChain";
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  const C = pres.SchemeColor;
  const S = pres.shapes;
  const MODE = { URGENCE: C.accent2, STANDARD: C.accent1, STRICT: C.accent3 };
  const MODE_HEX = { URGENCE: HEX.accent2, STANDARD: HEX.accent1, STRICT: HEX.accent3 };

  // --- layouts -------------------------------------------------------------
  const footer = (dark) => ({
    text: {
      text: "MedChain · Point d'avancement · 25 décembre 2026",
      options: { x: 0.6, y: 7.0, w: 8, h: 0.3, fontSize: 10, color: dark ? C.background2 : GRAY, margin: 0 },
    },
  });
  pres.defineSlideMaster({
    title: "TITRE",
    background: { color: C.text2 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 2.0, w: 11.7, h: 1.3, fontSize: 54, bold: true, color: C.background1, valign: "bottom", margin: 0 }, text: "" } },
      { placeholder: { options: { name: "body", type: "body", x: 0.8, y: 3.45, w: 11.0, h: 1.4, fontSize: 24, color: C.background2, valign: "top", margin: 0 }, text: "" } },
    ],
  });
  pres.defineSlideMaster({
    title: "CONTENU",
    background: { color: C.background1 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.35, w: 12.1, h: 0.85, fontSize: 32, bold: true, color: C.text2, valign: "middle", margin: 0 }, text: "" } },
      footer(false),
    ],
    slideNumber: { x: 12.2, y: 7.0, w: 0.5, h: 0.3, fontSize: 10, color: GRAY, align: "right" },
  });
  pres.defineSlideMaster({
    title: "CONTENU_SOMBRE",
    background: { color: C.text2 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.35, w: 12.1, h: 0.85, fontSize: 32, bold: true, color: C.background1, valign: "middle", margin: 0 }, text: "" } },
      footer(true),
    ],
    slideNumber: { x: 12.2, y: 7.0, w: 0.5, h: 0.3, fontSize: 10, color: C.background2, align: "right" },
  });

  // --- helpers ---------------------------------------------------------------
  const txt = (slide, text, o) => slide.addText(text, { isTextBox: true, margin: 0, valign: "top", fontSize: 15, color: C.text1, ...o });
  const card = (slide, o) => slide.addShape(S.ROUNDED_RECTANGLE, { rectRadius: 0.08, fill: { color: C.background2 }, line: { type: "none" }, ...o });
  const disc = async (slide, Comp, x, y, d, fillColor, iconHex = "FFFFFF", name = "icône") => {
    slide.addShape(S.OVAL, { x, y, w: d, h: d, fill: { color: fillColor }, line: { type: "none" }, objectName: name + " (cercle)" });
    const pad = d * 0.24;
    slide.addImage({ data: await icon(Comp, iconHex), x: x + pad, y: y + pad, w: d - 2 * pad, h: d - 2 * pad, altText: name, objectName: name });
  };
  const arrow = (slide, x, y, w, color = C.accent1) =>
    slide.addShape(S.LINE, { x, y, w, h: 0, line: { color, width: 2.25, endArrowType: "triangle" }, objectName: "flèche" });
  const chartText = {
    catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", dataLabelFontFace: "+mn-lt", legendFontFace: "+mn-lt", titleFontFace: "+mn-lt",
    catAxisLabelFontSize: 12, valAxisLabelFontSize: 11, dataLabelFontSize: 11, legendFontSize: 12,
    catAxisLabelColor: "404040", valAxisLabelColor: GRAY, dataLabelColor: "1A1A1A", legendColor: "1A1A1A",
    valGridLine: { color: "E6E6E6", size: 0.5 }, catGridLine: { style: "none" },
    catAxisLineShow: true, valAxisLineShow: false,
  };
  const stat = (slide, x, y, w, value, label, color) => {
    txt(slide, value, { x, y, w, h: 0.85, fontSize: 44, bold: true, color, fontFace: "Cambria", valign: "bottom" });
    txt(slide, label, { x, y: y + 0.9, w, h: 0.7, fontSize: 14, color: C.text1 });
  };

  // ======================================================== 1. Titre
  pres.addSection({ title: "Introduction" });
  let s = pres.addSlide({ masterName: "TITRE", sectionTitle: "Introduction" });
  s.addText("MedChain", { placeholder: "title" });
  s.addText("Blockchain à Consensus Médical Contextuel pour le partage sécurisé et le contrôle fin des données de santé", { placeholder: "body" });
  txt(s, "Projet 2 · Santé et données médicales — Point d'avancement du 25 décembre 2026", { x: 0.8, y: 5.35, w: 11.0, h: 0.4, fontSize: 16, color: C.background2 });
  txt(s, "Membre 1 · Membre 2 · Membre 3 · Membre 4", { x: 0.8, y: 5.8, w: 11.0, h: 0.4, fontSize: 16, bold: true, color: C.background1 });
  await disc(s, Fa.FaHeartPulse, 11.2, 0.8, 1.3, C.accent1, "FFFFFF", "Icône santé");
  s.addNotes("Bonjour. Nous présentons l'avancement du projet 2, santé : MedChain, une blockchain légère dont le consensus s'adapte au contexte clinique de chaque transaction. Nous couvrons les trois premières semaines, du 4 au 24 décembre, sur un projet qui se termine le 8 janvier.");

  // ======================================================== 2. Problème
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Introduction" });
  s.addText("Une seule règle de validation pour des besoins opposés", { placeholder: "title" });
  const probs = [
    [Fa.FaTruckMedical, MODE.URGENCE, "Urgence vitale", "Un urgentiste doit lire le dossier d'un patient inconscient en quelques centaines de millisecondes."],
    [Fa.FaDna, MODE.STRICT, "Données génétiques", "Définitives et partagées avec la famille : elles exigent une validation bien plus stricte."],
    [Fa.FaUserShield, MODE.STANDARD, "Contrôle du patient", "Le patient doit choisir qui accède, pour quelle finalité, combien de temps, et voir chaque accès."],
  ];
  for (let i = 0; i < 3; i++) {
    const x = 0.6 + i * 4.175;
    card(s, { x, y: 1.5, w: 3.75, h: 3.55, objectName: `Carte ${probs[i][2]}` });
    await disc(s, probs[i][0], x + 0.3, 1.8, 0.85, probs[i][1], "FFFFFF", probs[i][2]);
    txt(s, probs[i][2], { x: x + 0.3, y: 2.85, w: 3.15, h: 0.5, fontSize: 20, bold: true, color: C.text2 });
    txt(s, probs[i][3], { x: x + 0.3, y: 3.4, w: 3.15, h: 1.5, fontSize: 15 });
  }
  s.addShape(S.ROUNDED_RECTANGLE, { x: 0.6, y: 5.4, w: 12.1, h: 1.2, rectRadius: 0.08, fill: { color: C.text2 }, line: { type: "none" }, objectName: "Question de recherche" });
  txt(s, "Comment adapter la validation au contexte clinique de chaque transaction, sans sacrifier la sûreté, tout en laissant le contrôle au patient ?",
    { x: 0.95, y: 5.4, w: 11.4, h: 1.2, fontSize: 19, italic: true, color: C.background1, valign: "middle" });
  s.addNotes("Les systèmes actuels appliquent la même validation à toutes les transactions. Un BFT systématique est sûr mais lent pour les urgences ; un consensus léger est rapide mais insuffisant pour la génétique. Notre question : adapter la validation à chaque transaction sans perdre la sûreté.");

  // ======================================================== 3. Avancement
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Introduction" });
  s.addText("Trois semaines sur cinq : le cœur du projet fonctionne", { placeholder: "title" });
  const stats = [["46", "tests automatisés au vert\n(28 Python + 18 Solidity)"], ["4", "smart contracts\n(ERC-721, ERC-20, consentement, audit)"],
    ["3", "modes de consensus\nchoisis par contexte"], [`${fr(e2("33 %", "oui"))} %`, "de blocs finalisés avec\n33 % de nœuds byzantins"]];
  stats.forEach(([v, l], i) => stat(s, 0.6 + i * 3.1, 1.45, 2.8, v, l, C.accent1));
  // frise
  const weeks = [["S1", "4–10 déc.", "Analyse et architecture", true], ["S2", "11–17 déc.", "Cœur blockchain, contrats", true],
    ["S3", "18–24 déc.", "Consensus, réputation, tests", true], ["S4", "25–31 déc.", "ZKP, API, campagne", false], ["S5", "1–8 janv.", "Rapport, soutenance", false]];
  weeks.forEach(([k, d, t, done], i) => {
    const x = 0.6 + i * 2.44;
    s.addShape(S.ROUNDED_RECTANGLE, { x, y: 4.45, w: 2.3, h: 1.85, rectRadius: 0.08, fill: { color: done ? C.accent1 : C.background1 }, line: { color: C.accent1, width: 1.25 }, objectName: `Semaine ${k}` });
    txt(s, k, { x: x + 0.2, y: 4.6, w: 1.0, h: 0.45, fontSize: 20, bold: true, color: done ? C.background1 : C.accent1 });
    txt(s, done ? "fait" : "à venir", { x: x + 1.1, y: 4.65, w: 1.0, h: 0.35, fontSize: 12, align: "right", color: done ? C.background1 : GRAY });
    txt(s, d, { x: x + 0.2, y: 5.1, w: 1.95, h: 0.35, fontSize: 14, bold: true, color: done ? C.background1 : C.text2 });
    txt(s, t, { x: x + 0.2, y: 5.45, w: 1.95, h: 0.75, fontSize: 14, color: done ? C.background1 : C.text1 });
  });
  s.addShape(S.LINE, { x: 7.89, y: 4.2, w: 0, h: 2.35, line: { color: C.accent2, width: 2, dashType: "dash" }, objectName: "Repère aujourd'hui" });
  txt(s, "aujourd'hui", { x: 7.0, y: 3.85, w: 1.78, h: 0.3, fontSize: 12, bold: true, align: "center", color: C.accent2 });
  s.addNotes("En chiffres : 46 tests automatisés passent, 4 smart contracts sont écrits et testés, les 3 modes de consensus fonctionnent, et le système reste à 100 % de blocs finalisés avec un tiers de nœuds malveillants. Les semaines 1 à 3 sont terminées ; il reste la ZKP, l'API web, la campagne finale et le rapport.");

  // ======================================================== 4. Architecture
  pres.addSection({ title: "Conception" });
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Conception" });
  s.addText("Architecture : cinq couches strictement séparées", { placeholder: "title" });
  const layers = [
    ["Application", ["Passerelle FHIR", "Portefeuille patient", "Identités pseudonymes"]],
    ["Exécution", ["Consentements et break-glass", "Journal d'audit", "Smart contracts Solidity"]],
    ["Consensus", ["Détection de contexte", "Ordonnanceur", "Moteur CMC", "Réputation"]],
    ["Réseau", ["P2P simulé (latences, messages)", "Nœuds validateurs"]],
    ["Stockage", ["Chaîne + arbre de Merkle", "Off-chain chiffré (CID)"]],
  ];
  layers.forEach(([name, mods], i) => {
    const y = 1.45 + i * 1.05;
    card(s, { x: 0.6, y, w: 12.1, h: 0.9, objectName: `Couche ${name}` });
    txt(s, name, { x: 0.85, y, w: 2.0, h: 0.9, fontSize: 18, bold: true, color: C.text2, valign: "middle" });
    const bw = (9.4 - (mods.length - 1) * 0.2) / mods.length;
    mods.forEach((m, j) => {
      const x = 3.05 + j * (bw + 0.2);
      s.addShape(S.ROUNDED_RECTANGLE, { x, y: y + 0.15, w: bw, h: 0.6, rectRadius: 0.06, fill: { color: i === 2 ? C.accent1 : C.background1 }, line: { color: C.accent1, width: 1 }, objectName: `Module ${m}` });
      txt(s, m, { x, y: y + 0.15, w: bw, h: 0.6, fontSize: 14, align: "center", valign: "middle", color: i === 2 ? C.background1 : C.text1, bold: i === 2 });
    });
  });
  s.addNotes("Le code est découpé en cinq couches, chacune dans son module Python, comme l'exige l'énoncé. La couche consensus, en couleur, porte notre contribution. Le réseau est simulé, mais son interface est isolée : on pourra brancher un vrai transport sans toucher au consensus.");

  // ======================================================== 5. Contexte -> mode
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Conception" });
  s.addText("Chaque transaction choisit sa propre validation", { placeholder: "title" });
  txt(s, "1. Signaux détectés", { x: 0.6, y: 1.45, w: 3.6, h: 0.4, fontSize: 18, bold: true, color: C.accent1 });
  const sig = [[Fa.FaBell, "Urgence déclarée"], [Fa.FaFileMedical, "Type de donnée"], [Fa.FaUsers, "Nombre d'acteurs"], [Fa.FaGears, "Type d'opération"]];
  for (let i = 0; i < sig.length; i++) {
    const y = 2.05 + i * 1.0;
    await disc(s, sig[i][0], 0.6, y, 0.7, C.background2, HEX.accent1, sig[i][1]);
    txt(s, sig[i][1], { x: 1.5, y, w: 2.6, h: 0.7, fontSize: 16, valign: "middle" });
  }
  arrow(s, 4.1, 3.6, 0.6);
  txt(s, "2. Score de risque", { x: 4.9, y: 1.45, w: 3.6, h: 0.4, fontSize: 18, bold: true, color: C.accent1 });
  card(s, { x: 4.9, y: 2.05, w: 3.6, h: 3.6, objectName: "Formule du risque" });
  txt(s, [
    { text: "ρ = 0,6 · sensibilité", options: { breakLine: true } },
    { text: "    + 0,2 · acteurs", options: { breakLine: true } },
    { text: "    + 0,2 · opération", options: {} },
  ], { x: 5.15, y: 2.3, w: 3.2, h: 1.3, fontSize: 17, bold: true, color: C.text2 });
  txt(s, "Sensibilité : administrative 1, clinique ou imagerie 2, génétique 3.\nRègles formalisées, appliquées à chaque transaction.",
    { x: 5.15, y: 3.8, w: 3.2, h: 1.7, fontSize: 14, color: C.text1 });
  arrow(s, 8.6, 3.6, 0.6);
  txt(s, "3. Mode choisi", { x: 9.3, y: 1.45, w: 3.4, h: 0.4, fontSize: 18, bold: true, color: C.accent1 });
  const rules = [["R1", "urgence déclarée", "URGENCE"], ["R2", "génétique ou ρ ≥ 0,70", "STRICT"], ["R3", "sinon", "STANDARD"]];
  rules.forEach(([r, cond, m], i) => {
    const y = 2.05 + i * 1.25;
    s.addShape(S.ROUNDED_RECTANGLE, { x: 9.3, y, w: 3.4, h: 1.05, rectRadius: 0.08, fill: { color: MODE[m] }, line: { type: "none" }, objectName: `Règle ${r}` });
    txt(s, `${r} · ${cond}`, { x: 9.5, y: y + 0.1, w: 3.0, h: 0.35, fontSize: 14, color: C.background1 });
    txt(s, m, { x: 9.5, y: y + 0.45, w: 3.0, h: 0.5, fontSize: 20, bold: true, color: C.background1 });
  });
  s.addNotes("Pour chaque transaction, on détecte quatre signaux : urgence, type de donnée, nombre d'acteurs, type d'opération. On en tire un score de risque. Trois règles formalisées donnent le mode : une urgence passe en mode URGENCE, une donnée génétique ou un risque élevé en STRICT, le reste en STANDARD.");

  // ======================================================== 6. Politiques
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Conception" });
  s.addText("Trois politiques de validation, du plus rapide au plus sûr", { placeholder: "title" });
  const pols = [
    ["URGENCE", Fa.FaBolt, [["Comité", "4 établissements les plus fiables"], ["Quorum", "> 50 % du poids"], ["Phases", "1 (rapide)"], ["Usage", "break-glass, urgence vitale"]]],
    ["STANDARD", Fa.FaHospital, [["Comité", "tous les éligibles (réputation ≥ 0,3)"], ["Quorum", "> 50 % du poids de réputation"], ["Phases", "1 (PoA pondéré)"], ["Usage", "données cliniques courantes"]]],
    ["STRICT", Fa.FaShieldHalved, [["Comité", "tous les éligibles (réputation ≥ 0,5)"], ["Quorum", "≥ 2/3 du poids ET ≥ 2f+1 votes"], ["Phases", "2 (prepare + commit, BFT)"], ["Usage", "génétique, risque élevé"]]],
  ];
  for (let i = 0; i < 3; i++) {
    const [m, ic, rows] = pols[i];
    const x = 0.6 + i * 4.175;
    card(s, { x, y: 1.45, w: 3.75, h: 5.2, objectName: `Politique ${m}` });
    await disc(s, ic, x + 0.3, 1.7, 0.75, MODE[m], "FFFFFF", `Mode ${m}`);
    txt(s, m, { x: x + 1.2, y: 1.7, w: 2.4, h: 0.75, fontSize: 22, bold: true, color: MODE[m], valign: "middle" });
    rows.forEach(([k, v], j) => {
      const y = 2.75 + j * 0.95;
      txt(s, k.toUpperCase(), { x: x + 0.3, y, w: 3.2, h: 0.3, fontSize: 11, bold: true, color: GRAY, charSpacing: 1 });
      txt(s, v, { x: x + 0.3, y: y + 0.3, w: 3.2, h: 0.6, fontSize: 15 });
    });
  }
  s.addNotes("Les trois politiques. URGENCE : un comité restreint aux quatre établissements les plus fiables, une seule phase. STANDARD : preuve d'autorité pondérée par la réputation. STRICT : BFT léger en deux phases, qui exige à la fois deux tiers du poids et 2f+1 votes : un bloc invalide ne peut pas passer tant qu'il y a moins d'un tiers de byzantins.");

  // ======================================================== 7. Ordonnanceur
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Conception" });
  s.addText("L'urgence ne fait jamais la queue", { placeholder: "title" });
  const sched = [
    ["Réseau calme", "Une urgence part immédiatement dans un bloc URGENCE dédié : latence minimale."],
    ["Réseau chargé", "Elle passe en tête du prochain bloc, sans tour supplémentaire, avec des garanties au moins équivalentes."],
    ["Données sensibles", "Elles sont validées par lots (25 tx ou 150 ms d'attente) pour amortir le coût O(n²) du BFT."],
  ];
  sched.forEach(([h, b], i) => {
    const y = 1.55 + i * 1.65;
    s.addShape(S.OVAL, { x: 0.6, y, w: 0.75, h: 0.75, fill: { color: C.accent1 }, line: { type: "none" }, objectName: `Étape ${i + 1}` });
    txt(s, String(i + 1), { x: 0.6, y, w: 0.75, h: 0.75, fontSize: 22, bold: true, align: "center", valign: "middle", color: C.background1 });
    txt(s, h, { x: 1.6, y: y - 0.02, w: 5.8, h: 0.45, fontSize: 19, bold: true, color: C.text2 });
    txt(s, b, { x: 1.6, y: y + 0.45, w: 5.8, h: 0.95, fontSize: 15 });
  });
  card(s, { x: 8.0, y: 1.55, w: 4.7, h: 4.75, objectName: "Résultat ordonnanceur" });
  txt(s, "Mesuré (E1, 7 validateurs)", { x: 8.35, y: 1.85, w: 4.0, h: 0.4, fontSize: 14, bold: true, color: GRAY });
  stat(s, 8.35, 2.3, 4.0, `${fr(e1(25).lat_urgence_ms)} → ${fr(e1(800).lat_urgence_ms)} ms`, "latence d'une urgence, de 25 à 800 tx/s", C.accent2);
  stat(s, 8.35, 4.15, 4.0, `${fr(e1(800).lat_clinique_ms)} ms`, "latence clinique à 800 tx/s (saturation)", C.text2);
  s.addNotes("L'ordonnanceur applique trois règles. Réseau calme : l'urgence part tout de suite dans son propre bloc. Réseau chargé : elle passe en tête du bloc suivant. Les données génétiques sont regroupées pour payer le coût du BFT une seule fois. Résultat : à 800 transactions par seconde, quand le clinique sature à plus d'une seconde, l'urgence reste autour de 140 millisecondes.");

  // ======================================================== 8. Réputation
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Conception" });
  s.addText("Une réputation fondée sur des fautes prouvées", { placeholder: "title" });
  s.addShape(S.ROUNDED_RECTANGLE, { x: 0.6, y: 1.45, w: 5.6, h: 1.65, rectRadius: 0.08, fill: { color: C.text2 }, line: { type: "none" }, objectName: "Formule réputation" });
  txt(s, "Score d'un établissement", { x: 0.9, y: 1.6, w: 5.0, h: 0.35, fontSize: 14, color: C.background2 });
  txt(s, [{ text: "w = (0,50 conformité + 0,25 certification", options: { breakLine: true } },
    { text: "      + 0,25 participation) × (1 − incidents)" }],
    { x: 0.9, y: 2.0, w: 5.1, h: 1.0, fontSize: 17, bold: true, color: C.background1 });
  const flow = [["Faute prouvée", "vote signé contraire au bloc"], ["Score < 0,35", "dégradation rapide"], ["Quarantaine", "30 tours hors comité"], ["Probation", "exclu du mode STRICT"]];
  flow.forEach(([h, b], i) => {
    const y = 3.45 + i * 0.82;
    s.addShape(S.ROUNDED_RECTANGLE, { x: 0.6, y, w: 5.6, h: 0.68, rectRadius: 0.08, fill: { color: i === 2 ? C.accent2 : C.background2 }, line: { type: "none" }, objectName: `Étape ${h}` });
    txt(s, h, { x: 0.85, y, w: 2.1, h: 0.68, fontSize: 16, bold: true, valign: "middle", color: i === 2 ? C.background1 : C.text2 });
    txt(s, b, { x: 3.0, y, w: 3.1, h: 0.68, fontSize: 14, valign: "middle", color: i === 2 ? C.background1 : C.text1 });
  });
  const ev = [["Événement", "Effet sur la réputation"], ["Vote correct", "conformité +5 % (lent)"], ["Absence de vote", "participation −20 %"],
    ["Vote signé contraire au bloc", "conformité ×0,6, incidents +0,25"], ["Bloc falsifié proposé", "incidents +1 : quarantaine immédiate"],
    ["Accès refusé d'un praticien", "incidents +0,05 pour l'établissement"], ["Break-glass jugé abusif", "incidents +0,30 pour l'établissement"]];
  s.addTable(ev.map((r, i) => r.map((c) => ({ text: c, options: { bold: i === 0, color: i === 0 ? C.background1 : C.text1, fill: { color: i === 0 ? C.accent1 : (i % 2 ? C.background1 : C.background2) } } }))),
    { x: 6.6, y: 1.45, w: 6.1, colW: [2.75, 3.35], fontSize: 14, fontFace: "Calibri", rowH: 0.62, border: { type: "solid", pt: 0.5, color: "D5E6E8" }, valign: "middle", margin: 0.08, objectName: "Table des événements" });
  s.addNotes("La réputation combine conformité, certification, participation et incidents. Point clé : les votes sont signés, donc un vote contraire à la validité objective d'un bloc est une preuve. Personne ne peut faire baisser la réputation d'un autre en le dénonçant. La confiance se gagne lentement et se perd vite. Les incidents métier, accès refusés et break-glass abusifs, pèsent aussi sur l'établissement.");

  // ======================================================== 9. Patient
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Conception" });
  s.addText("Le patient garde le contrôle de ses données", { placeholder: "title" });
  const steps = [[Fa.FaLock, "Chiffré côté client", "AES-256-GCM, clé scellée pour le patient"], [Fa.FaLink, "Hash on-chain", "données chiffrées hors chaîne"],
    [Fa.FaFileSignature, "Consentement", "finalité, durée, nb d'accès"], [Fa.FaClipboardList, "Accès journalisé", "accordé ou refusé"], [Fa.FaKey, "Clé re-scellée", "seulement si l'accès est valide"]];
  for (let i = 0; i < steps.length; i++) {
    const x = 0.6 + i * 2.5;
    await disc(s, steps[i][0], x + 0.65, 1.5, 0.85, C.accent1, "FFFFFF", steps[i][1]);
    txt(s, steps[i][1], { x, y: 2.5, w: 2.15, h: 0.4, fontSize: 16, bold: true, align: "center", color: C.text2 });
    txt(s, steps[i][2], { x, y: 2.9, w: 2.15, h: 0.65, fontSize: 14, align: "center", color: C.text1 });
    if (i < steps.length - 1) arrow(s, x + 1.65, 1.92, 0.7);
  }
  card(s, { x: 0.6, y: 3.95, w: 5.9, h: 2.7, objectName: "Carte consentement" });
  txt(s, "Consentement dynamique", { x: 0.9, y: 4.15, w: 5.3, h: 0.45, fontSize: 19, bold: true, color: C.accent1 });
  txt(s, [
    { text: "Seul le patient accorde ou révoque", options: { bullet: true, breakLine: true } },
    { text: "Finalité limitée : soins ≠ recherche", options: { bullet: true, breakLine: true } },
    { text: "Génétique et recherche : consentement explicite", options: { bullet: true, breakLine: true } },
    { text: "Pseudonyme différent dans chaque établissement", options: { bullet: true } },
  ], { x: 0.9, y: 4.65, w: 5.4, h: 1.9, fontSize: 15, paraSpaceAfter: 4 });
  card(s, { x: 6.8, y: 3.95, w: 5.9, h: 2.7, objectName: "Carte break-glass" });
  txt(s, "Break-glass (urgence vitale)", { x: 7.1, y: 4.15, w: 5.3, h: 0.45, fontSize: 19, bold: true, color: C.accent2 });
  txt(s, [
    { text: "Accès immédiat pendant 1 h, justification obligatoire", options: { bullet: true, breakLine: true } },
    { text: "Audit CRITIQUE et notifications multi-parties", options: { bullet: true, breakLine: true } },
    { text: "Revue a posteriori par un auditeur", options: { bullet: true, breakLine: true } },
    { text: "2 abus : droit suspendu, établissement pénalisé", options: { bullet: true } },
  ], { x: 7.1, y: 4.65, w: 5.4, h: 1.9, fontSize: 15, paraSpaceAfter: 4 });
  s.addNotes("Côté données : la ressource FHIR est chiffrée côté client, seule son empreinte va sur la chaîne. Le patient accorde un consentement précis ; chaque accès est journalisé, même refusé ; et son portefeuille ne libère la clé que si la chaîne atteste un accès valide. Le break-glass donne un accès immédiat en urgence, mais il est audité, notifié et revu ensuite.");

  // ======================================================== 10. Smart contracts
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Conception" });
  s.addText("Quatre smart contracts Solidity, testés avec Hardhat", { placeholder: "title" });
  const scs = [
    [Fa.FaFileMedical, "MedicalRecordNFT", "ERC-721", "Un dossier = un jeton non transférable : empreinte, référence chiffrée, sensibilité. Vérification d'intégrité et droit à l'effacement."],
    [Fa.FaCoins, "ConsentToken", "ERC-20", "1 jeton = 1 accès autorisé, non transférable. Deux déploiements : accès aux soins (MAT) et droits de recherche (MRR)."],
    [Fa.FaFileContract, "ConsentManager", "Politiques", "Finalité, durée, nombre d'accès, révocation, expiration. Break-glass avec revue et suspension après 2 abus."],
    [Fa.FaBook, "AccessAuditLog", "Journal", "Append-only : aucune modification possible. Écriture réservée au ConsentManager, consultation par patient."],
  ];
  for (let i = 0; i < 4; i++) {
    const x = 0.6 + (i % 2) * 6.15, y = 1.45 + Math.floor(i / 2) * 2.45;
    card(s, { x, y, w: 5.95, h: 2.25, objectName: `Contrat ${scs[i][1]}` });
    await disc(s, scs[i][0], x + 0.3, y + 0.3, 0.8, C.accent1, "FFFFFF", scs[i][1]);
    txt(s, scs[i][1], { x: x + 1.3, y: y + 0.3, w: 3.2, h: 0.45, fontSize: 19, bold: true, color: C.text2 });
    txt(s, scs[i][2], { x: x + 4.3, y: y + 0.33, w: 1.4, h: 0.4, fontSize: 13, bold: true, align: "right", color: C.accent1 });
    txt(s, scs[i][3], { x: x + 1.3, y: y + 0.8, w: 4.4, h: 1.3, fontSize: 14 });
  }
  txt(s, "18 tests Hardhat au vert · Solidity 0.8.28 · OpenZeppelin 5 · rôles on-chain (RBAC)", { x: 0.6, y: 6.4, w: 12.1, h: 0.4, fontSize: 14, color: GRAY });
  s.addNotes("Les quatre contrats. Les dossiers sont des NFT ERC-721 liés au patient. Les consentements sont des jetons ERC-20 non transférables : un jeton égale un accès. Le ConsentManager porte les règles et le break-glass. Le journal d'audit est en ajout seul. Un détail important : un accès refusé ne fait pas revert, sinon la trace de la tentative disparaîtrait.");

  // ======================================================== 11. Méthodologie
  pres.addSection({ title: "Résultats" });
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Résultats" });
  s.addText("Méthodologie : un banc d'essai reproductible", { placeholder: "title" });
  card(s, { x: 0.6, y: 1.45, w: 5.2, h: 5.2, objectName: "Banc d'essai" });
  await disc(s, Fa.FaFlask, 0.9, 1.75, 0.75, C.accent1, "FFFFFF", "Banc d'essai");
  txt(s, "Banc d'essai", { x: 1.85, y: 1.75, w: 3.7, h: 0.75, fontSize: 20, bold: true, color: C.text2, valign: "middle" });
  txt(s, [
    { text: "7 à 10 validateurs, cryptographie réelle", options: { bullet: true, breakLine: true } },
    { text: "Réseau simulé : 20 ms + gigue 15 ms", options: { bullet: true, breakLine: true } },
    { text: "Arrivées de Poisson : 80 % clinique, 15 % génétique, 5 % urgence", options: { bullet: true, breakLine: true } },
    { text: "Byzantins : blocs falsifiés et votes inversés", options: { bullet: true, breakLine: true } },
    { text: "Avec et sans réputation, graine fixe", options: { bullet: true } },
  ], { x: 0.9, y: 2.75, w: 4.7, h: 3.7, fontSize: 15, paraSpaceAfter: 8 });
  const exps = [["E1", "Charge progressive", "25 à 800 tx/s"], ["E2", "Byzantins et crash", "10, 20, 33 %"],
    ["E3", "Adaptatif contre modes fixes", "tout STRICT, tout STANDARD"], ["E4", "Transitions et nœuds", "rafales, +2 / −1 validateurs"]];
  exps.forEach(([k, h, b], i) => {
    const x = 6.2 + (i % 2) * 3.3, y = 1.45 + Math.floor(i / 2) * 2.65;
    s.addShape(S.ROUNDED_RECTANGLE, { x, y, w: 3.1, h: 2.45, rectRadius: 0.08, fill: { color: C.background1 }, line: { color: C.accent1, width: 1.25 }, objectName: `Expérience ${k}` });
    txt(s, k, { x: x + 0.3, y: y + 0.25, w: 2.5, h: 0.7, fontSize: 36, bold: true, color: C.accent1, fontFace: "Cambria" });
    txt(s, h, { x: x + 0.3, y: y + 1.0, w: 2.6, h: 0.7, fontSize: 16, bold: true, color: C.text2 });
    txt(s, b, { x: x + 0.3, y: y + 1.7, w: 2.6, h: 0.6, fontSize: 14, color: GRAY });
  });
  s.addNotes("Méthode : de 7 à 10 validateurs dans un même processus, avec de vraies signatures et un vrai chiffrement. Le réseau est simulé avec des latences modélisées. Quatre expériences couvrent les scénarios exigés : charge, nœuds byzantins et en panne à 10, 20 et 33 %, comparaison avec des modes fixes, transitions et variation du nombre de nœuds. Tout se relance en une commande.");

  // ======================================================== 12. E2
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Résultats" });
  s.addText("Sans réputation, les nœuds byzantins ralentissent le réseau", { placeholder: "title" });
  const props = ["0 %", "10 %", "20 %", "33 %"];
  s.addChart(pres.charts.BAR, [
    { name: "Avec réputation (CMC)", labels: props, values: props.map((p) => e2(p, "oui")) },
    { name: "Sans réputation", labels: props, values: props.map((p) => e2(p, "non")) },
  ], {
    x: 0.6, y: 1.45, w: 7.6, h: 5.2, barDir: "col", barGrouping: "clustered", barGapWidthPct: 60, chartColors: CHART.slice(0, 2),
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0", valAxisMinVal: 0, valAxisMaxVal: 110, valAxisMajorUnit: 20,
    valAxisLabelFormatCode: "0", showLegend: true, legendPos: "t", showTitle: true, title: "Blocs finalisés (%) selon la part de byzantins",
    titleFontSize: 14, titleColor: "1A1A1A", showValAxisTitle: false, catAxisTitle: "Part de validateurs byzantins (10 validateurs)", showCatAxisTitle: true, catAxisTitleFontSize: 12, catAxisTitleColor: GRAY,
    ...chartText, objectName: "Graphique E2",
  });
  stat(s, 8.75, 1.55, 3.9, `${fr(e2("33 %", "non"), 1)} → ${fr(e2("33 %", "oui"))} %`, "blocs finalisés à 33 % de byzantins, grâce à la réputation", C.accent1);
  stat(s, 8.75, 3.25, 3.9, "0", "bloc invalide finalisé, dans toutes les configurations", C.text2);
  stat(s, 8.75, 4.95, 3.9, "0 à 1 tour", "pour détecter et isoler un nœud malveillant (≈\u00A030\u00A0ms)", C.accent2);
  s.addNotes(`Premier résultat. Sans réputation, chaque bloc falsifié est rejeté et doit être reproposé : la finalité tombe à ${fr(e2("33 %", "non"), 1)} % avec un tiers de byzantins. Avec la réputation, on reste à 100 % : les byzantins sont mis en quarantaine 0 à 1 tour après leur première faute. Et dans aucune configuration un bloc invalide n'a été accepté. Les pannes simples jusqu'à 33 % n'ont aucun effet sur la finalité.`);

  // ======================================================== 13. E3
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Résultats" });
  s.addText("Le mode adaptatif accélère l'urgence et réduit le coût", { placeholder: "title" });
  const classes = [["lat_urgence_ms", "Urgence"], ["lat_clinique_ms", "Clinique"], ["lat_genetique_ms", "Génétique"]];
  const cfgs = [["adaptatif (CMC)", "Adaptatif (CMC)"], ["tout STRICT", "Tout STRICT"], ["tout STANDARD", "Tout STANDARD"]];
  s.addChart(pres.charts.BAR, cfgs.map(([k, label]) => ({ name: label, labels: classes.map((c) => c[1]), values: classes.map(([c]) => Math.round(n(e3(100, k)[c]))) })), {
    x: 0.6, y: 1.45, w: 7.6, h: 5.2, barDir: "col", barGrouping: "clustered", barGapWidthPct: 50, chartColors: CHART,
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0", valAxisMinVal: 0, valAxisLabelFormatCode: "0",
    showLegend: true, legendPos: "t", showTitle: true, title: "Latence moyenne (ms) par classe, 100 tx/s, 10 validateurs",
    titleFontSize: 14, titleColor: "1A1A1A", ...chartText, objectName: "Graphique E3",
  });
  txt(s, "Par rapport à « tout STRICT », à débit égal", { x: 8.75, y: 1.5, w: 3.9, h: 0.4, fontSize: 14, bold: true, color: GRAY });
  stat(s, 8.75, 1.9, 1.85, `${pct(A100.lat_urgence_ms, S100.lat_urgence_ms)} %`, "latence urgence", C.accent1);
  stat(s, 10.8, 1.9, 1.85, `${pct(A100.msgs_par_tx, S100.msgs_par_tx)} %`, "messages par tx", C.accent1);
  stat(s, 8.75, 3.6, 1.85, `${pct(A100.lat_clinique_ms, S100.lat_clinique_ms)} %`, "latence clinique", C.accent1);
  stat(s, 10.8, 3.6, 1.85, `+${pct(A100.lat_genetique_ms, S100.lat_genetique_ms)} %`, "latence génétique (compromis)", C.accent2);
  txt(s, "« Tout STANDARD » est plus rapide, mais valide la génétique à la simple majorité : garantie insuffisante.",
    { x: 8.75, y: 5.45, w: 3.9, h: 1.1, fontSize: 14, italic: true, color: C.text1 });
  s.addNotes(`Deuxième résultat, à 100 transactions par seconde. Par rapport à une validation STRICT partout : urgence ${pct(A100.lat_urgence_ms, S100.lat_urgence_ms)} %, clinique ${pct(A100.lat_clinique_ms, S100.lat_clinique_ms)} %, et deux fois moins de messages. À 400 tx/s, l'urgence gagne ${pct(A400.lat_urgence_ms, S400.lat_urgence_ms)} %. Le compromis est sur la génétique, plus lente à cause de l'attente de regroupement : c'est le prix de l'amortissement du BFT, réglable par un paramètre. Tout STANDARD est plus rapide mais n'offre pas la garantie BFT exigée pour la génétique.`);

  // ======================================================== 14. E1
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Résultats" });
  s.addText("Sous forte charge, la latence d'urgence reste stable", { placeholder: "title" });
  const loads = E1.map((r) => r.charge_tx_s);
  s.addChart(pres.charts.LINE, [
    { name: "Urgence", labels: loads, values: E1.map((r) => Math.round(n(r.lat_urgence_ms))) },
    { name: "Clinique", labels: loads, values: E1.map((r) => Math.round(n(r.lat_clinique_ms))) },
    { name: "Génétique", labels: loads, values: E1.map((r) => Math.round(n(r.lat_genetique_ms))) },
  ], {
    x: 0.6, y: 1.45, w: 7.6, h: 5.2, chartColors: CHART, lineSize: 2, lineDataSymbol: "circle", lineDataSymbolSize: 8,
    valAxisLogScaleBase: 10, valAxisMinVal: 100, valAxisMaxVal: 2000, valAxisLabelFormatCode: "0",
    showLegend: true, legendPos: "t", showTitle: true, title: "Latence moyenne (ms, échelle log.) selon la charge (tx/s), 7 validateurs",
    titleFontSize: 14, titleColor: "1A1A1A", catAxisTitle: "Charge soumise (tx/s)", showCatAxisTitle: true, catAxisTitleFontSize: 12, catAxisTitleColor: GRAY,
    ...chartText, objectName: "Graphique E1",
  });
  stat(s, 8.75, 1.55, 3.9, `${fr(e1(400).tps)} TPS`, "soutenus à 400 tx/s ; saturation au-delà", C.accent1);
  stat(s, 8.75, 3.25, 3.9, `${fr(e1(800).lat_urgence_ms)} ms`, "pour une urgence, même à saturation (800 tx/s)", C.accent2);
  stat(s, 8.75, 4.95, 3.9, "100 %", "de finalité pendant les transitions de mode et l'ajout ou retrait de validateurs (E4)", C.text2);
  s.addNotes(`Troisième résultat. Le débit suit la charge jusqu'à 400 transactions par seconde, ${fr(e1(400).tps)} mesurées, puis sature. Au-delà, le clinique dépasse la seconde, mais l'urgence reste à ${fr(e1(800).lat_urgence_ms)} millisecondes. L'expérience E4 montre aussi que les basculements de mode et l'arrivée ou le départ de validateurs se font sans perte de finalité.`);

  // ======================================================== 15. Démo
  pres.addSection({ title: "Démonstration et suite" });
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Démonstration et suite" });
  s.addText("Démonstration : onze scénarios de bout en bout", { placeholder: "title" });
  const demo = ["Réseau de 7 établissements, dont 1 malveillant", "Praticiens inscrits, patient pseudonyme", "Dossier FHIR chiffré, hash on-chain", "Consentement : soins, 24 h, 2 accès",
    "Accès accordé et déchiffré ; recherche refusée", "Révocation : accès refusé, clé bloquée", "Break-glass en mode URGENCE + notifications", "Donnée génétique en mode STRICT",
    "Établissement malveillant mis en quarantaine", "Falsification détectée on-chain et off-chain", "Journal d'accès consulté par le patient"];
  const col = (items, start, x) => txt(s, items.map((t, i) => ({ text: t, options: { bullet: { type: "number", startAt: start }, breakLine: i < items.length - 1 } })),
    { x, y: 1.5, w: 4.0, h: 5.0, fontSize: 15, paraSpaceAfter: 9 });
  col(demo.slice(0, 6), 1, 0.6);
  col(demo.slice(6), 7, 4.75);
  s.addShape(S.ROUNDED_RECTANGLE, { x: 8.95, y: 1.5, w: 3.75, h: 3.75, rectRadius: 0.08, fill: { color: C.text2 }, line: { type: "none" }, objectName: "Commandes" });
  txt(s, "Commandes", { x: 9.25, y: 1.75, w: 3.2, h: 0.4, fontSize: 16, bold: true, color: C.background2 });
  txt(s, [
    { text: "cd node", options: { breakLine: true } }, { text: "python demo.py", options: { breakLine: true } }, { text: " ", options: { breakLine: true } },
    { text: "python -m pytest -q", options: { breakLine: true } }, { text: " ", options: { breakLine: true } },
    { text: "cd ../contracts", options: { breakLine: true } }, { text: "npx hardhat test", options: { breakLine: true } }, { text: " ", options: { breakLine: true } },
    { text: "cd ../node", options: { breakLine: true } }, { text: "python experiments/", options: { breakLine: true } }, { text: "  run_experiments.py", options: {} },
  ], { x: 9.25, y: 2.25, w: 3.25, h: 4.2, fontSize: 14, fontFace: "Courier New", color: C.background1 });
  s.addNotes("Nous lançons maintenant la démonstration : python demo.py. Elle déroule les onze scénarios, de l'inscription au journal du patient. Ensuite, si le temps le permet, nous lançons les deux suites de tests.");

  // ======================================================== 16. Équipe
  s = pres.addSlide({ masterName: "CONTENU", sectionTitle: "Démonstration et suite" });
  s.addText("Une personne, un domaine", { placeholder: "title" });
  const team = [
    [Fa.FaLayerGroup, "Membre 1", "Architecture", ["Chaîne, Merkle, stockage", "Réseau simulé", "Ordonnanceur, diagrammes"]],
    [Fa.FaScaleBalanced, "Membre 2", "Consensus et réputation", ["Détection de contexte", "3 politiques, moteur CMC", "Réputation, quarantaine"]],
    [Fa.FaFileContract, "Membre 3", "Smart contracts", ["ERC-721 et ERC-20", "Consentement, audit", "18 tests Hardhat"]],
    [Fa.FaChartLine, "Membre 4", "Expérimentation", ["Règles santé, FHIR", "Chiffrement, tests", "Campagne E1 à E4"]],
  ];
  for (let i = 0; i < 4; i++) {
    const cw = (12.133 - 3 * 0.2) / 4, x = 0.6 + i * (cw + 0.2);
    card(s, { x, y: 1.45, w: cw, h: 5.15, objectName: `Carte ${team[i][1]}` });
    await disc(s, team[i][0], x + 0.3, 1.75, 0.8, C.accent1, "FFFFFF", team[i][2]);
    txt(s, team[i][1], { x: x + 0.3, y: 2.75, w: 2.4, h: 0.45, fontSize: 20, bold: true, color: C.text2 });
    txt(s, team[i][2], { x: x + 0.3, y: 3.2, w: 2.4, h: 0.7, fontSize: 15, bold: true, color: C.accent1 });
    txt(s, team[i][3].map((t, j) => ({ text: t, options: { bullet: true, breakLine: j < 2 } })), { x: x + 0.3, y: 4.0, w: 2.45, h: 2.4, fontSize: 14, paraSpaceAfter: 6 });
  }
  s.addNotes("L'organisation est simple : une personne par domaine. Membre 1 est responsable d'architecture, Membre 4 responsable d'expérimentation, comme le recommande l'énoncé. Chaque membre présente rapidement sa partie si le jury le souhaite.");

  // ======================================================== 17. Suite
  s = pres.addSlide({ masterName: "CONTENU_SOMBRE", sectionTitle: "Démonstration et suite" });
  s.addText("D'ici au 8 janvier", { placeholder: "title" });
  const next = [
    ["S4 · 25–31 déc.", ["ZKP simplifiée : preuve de Schnorr d'un consentement valide", "API REST et tableau de bord web", "Pont web3.py entre la chaîne et les contrats", "Campagne finale : 5 graines, écarts-types, sensibilité"]],
    ["S5 · 1–8 janv.", ["Rapport LaTeX final (version d'avancement prête)", "Diagrammes définitifs", "Répétition de la démonstration", "Soutenance"]],
  ];
  next.forEach(([h, items], i) => {
    const x = 0.6 + i * 6.15;
    txt(s, h, { x, y: 1.5, w: 5.9, h: 0.5, fontSize: 22, bold: true, color: C.background1 });
    txt(s, items.map((t, j) => ({ text: t, options: { bullet: true, breakLine: j < items.length - 1 } })), { x, y: 2.1, w: 5.8, h: 2.8, fontSize: 17, color: C.background2, paraSpaceAfter: 10 });
  });
  txt(s, "Merci. Des questions ?", { x: 0.6, y: 5.4, w: 12.1, h: 0.9, fontSize: 36, bold: true, fontFace: "Cambria", color: C.background1 });
  s.addNotes("Pour les deux dernières semaines : la preuve à divulgation nulle demandée par l'énoncé, l'API et le tableau de bord, le pont entre la chaîne Python et les contrats, puis la campagne finale avec plusieurs graines. Le rapport LaTeX existe déjà en version d'avancement. Merci, nous sommes prêts pour vos questions.");

  await pres.writeFile({ fileName: OUT });
  await finalizeDeck(OUT, THEME);
  console.log("écrit :", OUT);
}

// Post-traitement du fichier écrit par pptxgenjs :
//  - écrit les couleurs et le nom du thème MedChain dans ppt/theme/theme1.xml
//    (pptxgenjs y laisse la palette Office par défaut) ;
//  - corrige <c:crossesAt val="autoZero"/>, que PowerPoint propose sinon de « réparer » ;
//  - retire les entrées « dossier » du ZIP (gênantes à l'ouverture depuis OneDrive).
const SLOTS = ["dk1", "lt1", "dk2", "lt2", "accent1", "accent2", "accent3", "accent4", "accent5", "accent6", "hlink", "folHlink"];

async function finalizeDeck(file, theme) {
  const src = await JSZip.loadAsync(fs.readFileSync(file));
  const scheme = `<a:clrScheme name="${theme.name}">` +
    SLOTS.map((k) => `<a:${k}><a:srgbClr val="${theme.colors[k]}"/></a:${k}>`).join("") + "</a:clrScheme>";
  const out = new JSZip();
  for (const name of Object.keys(src.files)) {
    const f = src.files[name];
    if (f.dir) continue;
    let data = await f.async("nodebuffer");
    if (name.endsWith(".xml")) {
      let xml = data.toString("utf8");
      if (name === "ppt/theme/theme1.xml") {
        xml = xml.replace(/<a:clrScheme\b[\s\S]*?<\/a:clrScheme>/, () => scheme)
          .replace(/(<a:(?:theme|fontScheme)\b[^>]*?\bname=")[^"]*"/g, (_, head) => `${head}${theme.name}"`);
      }
      xml = xml.replaceAll('<c:crossesAt val="autoZero"/>', '<c:crosses val="autoZero"/>');
      data = Buffer.from(xml, "utf8");
    }
    out.file(name, data, { createFolders: false });
  }
  fs.writeFileSync(file, await out.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
}

main().catch((e) => { console.error(e); process.exit(1); });
