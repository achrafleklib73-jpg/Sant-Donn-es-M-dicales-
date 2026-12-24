# Architecture technique — MedChain

## 1. Vue en couches (diagramme de composants)

```mermaid
flowchart TB
  subgraph APP["Couche application"]
    FHIR["Passerelle FHIR simulée<br/>fhir.py"]
    WALLET["Portefeuille patient<br/>(clés de déchiffrement)"]
    ID["Identités & pseudonymes<br/>identity.py"]
  end
  subgraph EXEC["Couche exécution"]
    STATE["WorldState<br/>consentements, break-glass,<br/>journal d'audit — execution.py"]
    SC["Smart contracts Solidity<br/>ERC-721 dossiers · ERC-20 consentement<br/>ConsentManager · AccessAuditLog"]
  end
  subgraph CONS["Couche consensus"]
    CTX["Détection de contexte<br/>context.py"]
    SCHED["Ordonnanceur contextuel<br/>simulation.py"]
    ENG["Moteur CMC<br/>consensus/engine.py"]
    POL["Politiques URGENCE / STANDARD / STRICT<br/>consensus/policies.py"]
    REP["Réputation multi-critères<br/>reputation.py"]
  end
  subgraph NET["Couche réseau"]
    P2P["Réseau P2P simulé<br/>latences + comptage messages<br/>network.py"]
    NODES["Nœuds validateurs<br/>(1 par établissement) — node.py"]
  end
  subgraph STO["Couche stockage"]
    CHAIN["Blockchain + Merkle<br/>core/"]
    OFF["Stockage off-chain chiffré<br/>adressé par contenu — storage.py"]
  end
  FHIR --> OFF
  FHIR --> CTX
  CTX --> SCHED --> ENG
  POL --> ENG
  REP <--> ENG
  ENG <--> P2P <--> NODES
  ENG --> CHAIN
  ENG --> STATE
  STATE -->|"événements de réputation"| REP
  WALLET -->|"vérifie l'accès on-chain"| STATE
```

Chaque couche est un module Python séparé : on peut remplacer le réseau simulé
par un vrai transport (sockets/libp2p) sans toucher au consensus.

## 2. Consensus Médical Contextuel (CMC)

### 2.1 Détection de contexte (règles formalisées)

| Règle | Condition | Mode |
|---|---|---|
| R1 | urgence déclarée (break-glass ou drapeau `emergency`) | **URGENCE** |
| R2 | donnée génétique **ou** risque ≥ 0,70 | **STRICT** |
| R3 | sinon | **STANDARD** |

risque = 0,6 × sensibilité normalisée + 0,2 × nombre d'acteurs normalisé + 0,2 × poids de l'opération.

### 2.2 Politiques de validation

| Mode | Comité | Réputation min. | Quorum | Phases | Usage |
|---|---|---|---|---|---|
| URGENCE | 4 nœuds les plus fiables | 0,6 | > 50 % du poids | 1 | urgence vitale (break-glass) |
| STANDARD | tous les éligibles | 0,3 | > 50 % du poids | 1 | données courantes (PoA pondéré) |
| STRICT | tous les éligibles | 0,5 | ≥ 2/3 du poids **et** ≥ 2f+1 votes | 2 (prepare + commit) | génétique / risque élevé (BFT léger) |

### 2.3 Ordonnanceur contextuel
- Les urgences ne font jamais la queue : réseau calme → bloc URGENCE dédié ;
  sous charge → en tête du bloc suivant (garanties au moins équivalentes).
- Les transactions STRICT sont regroupées en lots (≥ 25 tx ou attente ≥ 150 ms)
  pour amortir le coût O(n²) du BFT. Le lot est complété par des tx STANDARD.

### 2.4 Réputation des établissements

```
base  = 0,50 × conformité + 0,25 × certification + 0,25 × participation
score = base × (1 − min(1, incidents))
```

| Événement | Effet |
|---|---|
| vote correct | conformité et participation remontent lentement (+5 %) |
| absence de vote | participation −20 % |
| vote signé contraire à la validité objective du bloc | conformité × 0,6, incidents +0,25 |
| bloc falsifié proposé (faute prouvée) | incidents +1 → quarantaine immédiate |
| tentative d'accès non autorisée d'un praticien | incidents +0,05 pour son établissement |
| break-glass jugé abusif | incidents +0,30 pour l'établissement |
| certification expirée | certification = 0 |

Score < 0,35 → **quarantaine** pendant 30 tours, puis période probatoire
(conformité plafonnée à 0,5 → exclu du mode STRICT tant qu'il n'a pas regagné la confiance).

## 3. Diagrammes de séquence

### 3.1 Dépôt d'un dossier et accès sous consentement

```mermaid
sequenceDiagram
  participant Dr as Praticien
  participant GW as Passerelle FHIR
  participant OFF as Stockage off-chain
  participant P as Patient (portefeuille)
  participant BC as MedChain (CMC)
  participant Dr2 as Praticien destinataire
  Dr->>GW: ressource FHIR (Observation)
  GW->>GW: chiffre AES-256-GCM (clé fraîche)
  GW->>OFF: dépose le chiffré → CID
  GW->>P: clé scellée pour le patient (X25519)
  Dr->>BC: ADD_RECORD (CID + hash) → mode STANDARD
  P->>BC: GRANT_CONSENT (destinataire, finalité, durée, nb d'accès)
  Dr2->>BC: ACCESS_REQUEST → GRANTED (journalisé)
  Dr2->>P: demande de clé
  P->>BC: vérifie has_access(Dr2, dossier)
  P-->>Dr2: clé re-scellée pour Dr2
  Dr2->>OFF: récupère le chiffré, vérifie le hash, déchiffre
```

### 3.2 Break-glass (urgence vitale)

```mermaid
sequenceDiagram
  participant U as Urgentiste
  participant BC as MedChain
  participant C as Comité URGENCE (top-4 réputation)
  participant N as Patient / Établissement / Auditeur
  participant A as Auditeur
  U->>BC: BREAK_GLASS (dossier, justification)
  BC->>C: bloc URGENCE (1 phase, > 50 %)
  C-->>BC: votes signés → finalisé
  BC->>N: notifications multi-parties
  BC-->>U: accès pendant 1 h (audit CRITIQUE)
  A->>BC: REVIEW_BREAK_GLASS (JUSTIFIED / ABUSIVE)
  alt abusif
    BC->>BC: confiance du praticien −0,4, réputation de l'établissement pénalisée
  end
```

## 4. Déploiement (prototype)

```mermaid
flowchart LR
  subgraph PC["Machine de démonstration"]
    PY["Processus Python<br/>N nœuds validateurs simulés<br/>+ stockage off-chain"]
    HH["Nœud Hardhat local<br/>(EVM) — contrats Solidity"]
    EXP["Scripts d'expérimentation<br/>→ CSV / RESULTS.md"]
  end
  PY -. "intégration web3 prévue (S4)" .-> HH
  EXP --> PY
```

## 5. Limites actuelles (assumées pour le prototype)
- Réseau P2P simulé en mémoire (latences modélisées, pas de sockets réels).
- La chaîne Python et les contrats Solidity appliquent les mêmes règles mais ne sont pas encore reliés (pont web3 prévu en S4).
- ZKP / chiffrement homomorphe simplifié : prévu en S4.
- Temps de calcul mesuré réellement : légère variance entre deux exécutions (moyenne sur 5 graines prévue).
