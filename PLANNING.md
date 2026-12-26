# Planning et répartition des tâches — Projet 2 Santé (MedChain)

**Équipe :** 4 personnes · **Début :** 4 décembre 2026 · **Point d'avancement :** 25 décembre 2026 · **Rendu final :** 8 janvier 2027

> Remplacez « Membre 1…4 » par vos prénoms.

## Rôles (1 domaine = 1 personne)

| Membre | Rôle | Dossiers dont il/elle est responsable |
|---|---|---|
| **Membre 1** | Responsable architecture : cœur blockchain | `node/medchain/core/`, `storage.py`, `network.py`, `simulation.py`, `docs/architecture.md` |
| **Membre 2** | Consensus et réputation | `context.py`, `consensus/`, `reputation.py`, `node.py` |
| **Membre 3** | Smart contracts | `contracts/` (Solidity, tests Hardhat, déploiement) |
| **Membre 4** | Responsable expérimentation : données de santé et tests | `execution.py`, `identity.py`, `fhir.py`, `node/tests/`, `node/experiments/` |

## Calendrier

| Semaine | Dates | Objectif | État |
|---|---|---|---|
| S1 | 4 → 10 déc | Analyse, état de l'art, architecture, formalisation du consensus | ✅ fait |
| S2 | 11 → 17 déc | Cœur blockchain + identités + crypto, contrats ERC-721 / ERC-20 | ✅ fait |
| S3 | 18 → 24 déc | Consensus contextuel, réputation, consentement, break-glass, tests, 1res mesures | ✅ fait |
| **Point** | **25 déc** | **Présentation de l'avancement + démo** | 🎯 |
| S4 | 25 → 31 déc | ZKP simplifié, API REST + tableau de bord web, pont Python ↔ contrats, campagne complète | ✅ fait |
| S5 | 1 → 8 jan | Rapport LaTeX, diagrammes finaux, slides, répétition de la démo, rendu | ✅ fait (répétition : voir `docs/demo_finale.md`) |

## Tâches par membre

### Membre 1 : architecture et cœur blockchain
**Fait (4 → 24 déc)**
- [x] Transactions signées Ed25519, blocs, arbre de Merkle, chaînage, vérification d'intégrité
- [x] Persistance JSON de la chaîne + stockage off-chain adressé par contenu (détection de falsification)
- [x] Réseau P2P simulé (latences, comptage des messages et des octets)
- [x] Façade `MedChain` + ordonnanceur contextuel (voie urgence, lots STRICT)
- [x] Diagrammes de composants, de séquence et de déploiement

**Fait (25 déc → 8 jan)**
- [x] API REST (`node/api.py`, http.server) : `/api/fhir`, `/api/chain`, `/api/audit/{patient}`, `/api/metrics`, etc.
- [x] Contrôle d'admission du mempool (rejeu, doublon en attente, signature, autorisation)
- [x] Tableau de bord web (`node/dashboard/`) : blocs, modes, réputations, journal patient
- [x] Rédiger la section « Architecture » du rapport

### Membre 2 : consensus et réputation
**Fait**
- [x] Détection de contexte (règles R1/R2/R3, score de risque)
- [x] 3 politiques : URGENCE (top-4, 1 phase), STANDARD (PoA pondéré), STRICT (BFT 2 phases, 2/3 + 2f+1)
- [x] Proposeur tiré au sort pondéré par la réputation, votes signés
- [x] Réputation multi-critères, quarantaine, probation, fautes prouvées par signature
- [x] Nœuds byzantins (falsification + votes inversés) et crash

**Fait (25 déc → 8 jan)**
- [x] Étude de sensibilité : seuils (0,35 / 0,70), `STRICT_MAX_WAIT_MS`, taille des comités
- [x] Attaque de réputation lente (nœud qui ne triche qu'une fois sur k) + nœud instable (E5d, E6)
- [x] Rédiger les sections « Contribution » et « Formalisation du consensus » du rapport

### Membre 3 : smart contracts
**Fait**
- [x] `MedicalRecordNFT` (ERC-721 non transférable, sensibilité, intégrité, droit à l'effacement)
- [x] `ConsentToken` (ERC-20 non transférable : accès soins MAT / droits de recherche MRR)
- [x] `ConsentManager` (finalité, durée, nombre d'accès, révocation, break-glass + revue)
- [x] `AccessAuditLog` (journal immuable consultable par le patient)
- [x] 18 tests Hardhat + script de déploiement

**Fait (25 déc → 8 jan)**
- [x] Rapport de gas (`REPORT_GAS=1 npx hardhat test`) → tableau de coûts pour le rapport
- [x] Pont Python ↔ contrats (`bridge.py`, web3.py) : 17/17 décisions identiques des deux côtés
- [x] Rédiger la section « Smart contracts » du rapport

### Membre 4 : expérimentation et données de santé
**Fait**
- [x] Règles métier : consentement granulaire, limitation de finalité, break-glass, revue, journal
- [x] Passerelle FHIR simulée + chiffrement côté client + déchiffrement conditionnel
- [x] Pseudonymes patients par établissement + corrélation contrôlée
- [x] 28 tests pytest + démo de bout en bout (48 tests au rendu final)
- [x] Expériences E1 à E4 (charge, byzantins 10/20/33 %, adaptatif vs fixe, transitions)

**Fait (25 déc → 8 jan)**
- [x] ZKP simplifié (`zkp.py`) : preuve de Schnorr en anneau « je détiens un consentement valide » sans révéler le dossier
- [x] Campagne finale E1–E8 : 5 graines par configuration, moyennes ± écart-type, graphiques
- [x] Scénarios d'attaque domaine : rejeu, usurpation, établissement qui abuse du break-glass
- [x] Rédiger les sections « Méthodologie » et « Résultats » du rapport

## Règles d'équipe (simples)
1. Chacun travaille sur une branche Git `prenom/tache` et ouvre une demande de fusion.
2. Avant chaque fusion : `python -m pytest` (dans `node/`) et `npx hardhat test` (dans `contracts/`) doivent passer.
3. Point d'équipe de 15 min tous les 2 jours. Chaque décision technique est notée dans `docs/decisions.md`.
