# Point d'avancement — 25 décembre 2026

**Projet 2 : Santé et données médicales.** Infrastructure blockchain à *Consensus Médical Contextuel* pour le partage sécurisé et le contrôle fin des données de santé.
Période couverte : **4 → 24 décembre** (3 semaines sur 5). Rendu final : **8 janvier 2027**.

## 1. Ce qui est réalisé

| Exigence de l'énoncé | État | Où |
|---|---|---|
| Blockchain légère modulaire (réseau / consensus / exécution / stockage / application) | ✅ | `node/medchain/` |
| Consensus Médical Contextuel : détection de contexte + 3 politiques | ✅ | `context.py`, `consensus/` |
| Réputation des établissements influençant les droits de validation | ✅ | `reputation.py` |
| Consentement dynamique (temporaire, par finalité, révocable, nombre d'accès) | ✅ | `execution.py`, `ConsentManager.sol` |
| Break-glass avec notifications multi-parties et revue a posteriori | ✅ | `execution.py`, `ConsentManager.sol` |
| Stockage hybride : hash on-chain, données chiffrées off-chain | ✅ | `storage.py`, `fhir.py` |
| Chiffrement côté client + déchiffrement conditionnel au consentement | ✅ | `fhir.py` (AES-256-GCM + X25519) |
| Pseudonymes patients + corrélation contrôlée | ✅ | `identity.py` |
| API d'intégration hospitalière (simulation HL7/FHIR) | 🟡 passerelle Python ; API REST en S4 | `fhir.py` |
| ERC-721 dossiers patients (avec sensibilité) | ✅ | `MedicalRecordNFT.sol` |
| ERC-20 consentement / accès temporaire / droit de recherche | ✅ | `ConsentToken.sol` (MAT, MRR) |
| Contrats d'audit et de journalisation | ✅ | `AccessAuditLog.sol` |
| Tests : nœuds byzantins, charge | ✅ | 28 tests pytest + 18 tests Hardhat, tous au vert |
| Évaluation : TPS, latence par mode, byzantins 10/20/33 %, équité, détection, coût | ✅ préliminaire | `node/experiments/` |
| ZKP / chiffrement homomorphe simplifié | ⏳ S4 | — |
| Rapport LaTeX | ⏳ S5 | — |

## 2. Contribution : le Consensus Médical Contextuel (CMC)

1. **Détection de contexte** par transaction : urgence déclarée, type de donnée (administrative, clinique, imagerie, génétique), nombre d'acteurs et type d'opération, combinés en un score de risque.
2. **Trois politiques** :
   - **URGENCE** : 4 établissements les plus fiables, 1 phase ;
   - **STANDARD** : PoA pondéré par la réputation ;
   - **STRICT** : BFT léger en 2 phases, avec 2/3 du poids **et** 2f+1 votes (données génétiques).
3. **Ordonnanceur contextuel** : les urgences ne font jamais la queue ; les données sensibles sont validées par lots pour amortir le coût O(n²) du BFT.
4. **Réputation fondée sur des preuves** : un vote est signé, donc un vote contraire à la validité objective d'un bloc est une faute *prouvée*. Les nœuds fautifs sont mis en quarantaine, puis passent par une période probatoire. Les incidents métier font aussi baisser la réputation de l'établissement (accès refusés, break-glass abusifs).

## 3. Premiers résultats (temps simulé, 10 validateurs)

Résultats complets : `node/experiments/results/RESULTS.md`. Ils sont régénérés à chaque exécution, avec une variance d'environ ±10 % due au temps de calcul mesuré.

**Nœuds byzantins (E2) : la réputation est décisive**

| Byzantins | Finalité sans réputation | Finalité avec réputation | Blocs invalides finalisés |
|---|---|---|---|
| 10 % | 88,7 % | **100 %** | 0 |
| 20 % | 77,4 % | **100 %** | 0 |
| 33 % | 63,5 % | **100 %** | 0 |

- Détection d'un nœud malveillant : 0 à 1 tour après sa première faute (≈ 25–35 ms).
- Nœuds en panne (crash) jusqu'à 33 % : finalité 100 % dans tous les cas.

**Adaptatif contre modes fixes (E3)**, comparé à « tout STRICT » à débit égal :

| Charge | Latence urgence | Latence clinique | Messages par tx | Latence génétique |
|---|---|---|---|---|
| 100 tx/s | **−15 %** | **−22 %** | **−51 %** | +34 % |
| 400 tx/s | **−19 %** | **−20 %** | **−36 %** | +19 % |

- « Tout STANDARD » est plus rapide, mais valide les données génétiques avec une simple majorité en une seule phase, ce qui n'est pas acceptable.
- Le surcoût sur les données génétiques vient de l'attente de regroupement (150 ms). Ce compromis sera étudié en S4.
- **Charge (E1)** : environ 380 TPS soutenus à 400 tx/s, saturation entre 400 et 800 tx/s. La latence d'urgence reste stable (100–140 ms) même à saturation.
- **Transitions (E4)** : avec des rafales d'urgences puis de données génétiques, et avec 2 validateurs ajoutés et 1 retiré en cours de route, la finalité reste à 100 % et il n'y a aucune violation de sûreté.

## 4. Démonstration (≈ 5 min)

```bash
cd node && python demo.py                       # 11 scénarios de bout en bout
cd node && python -m pytest -q                  # 28 tests
cd contracts && npx hardhat test                # 18 tests Solidity
cd node && python experiments/run_experiments.py   # ≈ 30 s
```

La démo montre :
- un patient pseudonyme et un dossier FHIR chiffré ;
- un consentement, puis un accès accordé et déchiffré ;
- un accès refusé (mauvaise finalité) ;
- une révocation, après laquelle la clé n'est plus libérée ;
- un break-glass en mode URGENCE avec notifications ;
- une donnée génétique validée en mode STRICT ;
- un établissement malveillant mis en quarantaine ;
- une falsification détectée, on-chain comme off-chain ;
- le journal du patient.

## 5. Limites actuelles et suite (25 déc → 8 jan)

- Le réseau P2P est simulé en mémoire. Les latences sont modélisées, mais la logique de consensus est réelle : signatures et votes vérifiés.
- La chaîne Python et les contrats Solidity ne sont pas encore reliés. Un pont web3.py est prévu.
- À faire : ZKP simplifié (preuve de Schnorr de détention d'un consentement), API REST et tableau de bord, campagne finale (5 graines, écarts-types, graphiques), rapport LaTeX, slides.

Répartition détaillée : voir `PLANNING.md`.
