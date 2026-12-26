# MedChain : ce que chaque membre a fait, et comment ça marche

**Projet 2 – Santé et données médicales.** Travail du 4 décembre 2026 au 8 janvier 2027 : point d'avancement le 25 décembre, rendu final et soutenance le 8 janvier.

Ce fichier explique **tout le projet**, partie par partie, pour que chaque membre puisse :
- comprendre son propre travail ;
- l'expliquer au jury ;
- répondre aux questions sur le travail des autres.

> Remplacez « Membre 1…4 » par vos prénoms, ici et dans [PLANNING.md](PLANNING.md), le rapport et la présentation.

## Sommaire

0. [Les bases que tout le monde doit connaître](#0-les-bases-que-tout-le-monde-doit-connaître)
1. [Membre 1 : architecture et cœur blockchain](#membre-1--architecture-et-cœur-blockchain)
2. [Membre 2 : Consensus Médical Contextuel et réputation](#membre-2--consensus-médical-contextuel-et-réputation)
3. [Membre 3 : smart contracts](#membre-3--smart-contracts)
4. [Membre 4 : données de santé, tests et expérimentation](#membre-4--données-de-santé-tests-et-expérimentation)
5. [Le parcours complet d'un dossier, de bout en bout](#5-le-parcours-complet-dun-dossier-de-bout-en-bout)
6. [Répartition de l'oral et du rapport](#6-répartition-de-loral-et-du-rapport)
7. [Glossaire](#7-glossaire)

### Vue d'ensemble

| Membre | Rôle | Fichiers principaux | Tests | Diapositives |
|---|---|---|---|---|
| **Membre 1** | Responsable architecture | `core/`, `crypto.py`, `storage.py`, `network.py`, `simulation.py`, `api.py`, `dashboard/` | 7 (`test_core.py`) + 5 (`test_api.py`) | 1–4, 7, 12, 22 |
| **Membre 2** | Consensus et réputation | `context.py`, `consensus/`, `reputation.py`, `node.py` | 12 (`test_consensus.py`) | 5, 6, 8, 15, 18, 19 |
| **Membre 3** | Smart contracts | `contracts/` (4 contrats, tests, gas), `bridge.py`, `bridge_demo.py` | 18 (Hardhat) + 1 (`test_bridge.py`) | 10, 13, 23 |
| **Membre 4** | Responsable expérimentation | `execution.py`, `identity.py`, `fhir.py`, `zkp.py`, `scenario.py`, `demo.py`, `experiments/` | 12 (`test_consent_and_access.py`) + 11 (`test_zkp_and_attacks.py`) | 9, 11, 14, 16, 17, 20, 21 |

Les chemins Python sont dans `node/medchain/`, sauf `api.py`, `dashboard/`, `demo.py`, `bridge_demo.py` et `experiments/`, qui sont dans `node/`. Au total : **48 tests Python + 18 tests Solidity**.

---

## 0. Les bases que tout le monde doit connaître

### Le problème
Plusieurs hôpitaux et laboratoires veulent partager des dossiers médicaux. Ils ne se font pas totalement confiance, et le patient doit garder le contrôle de ses données. Une blockchain répond à ce besoin : c'est un registre partagé, que personne ne peut modifier seul. Mais les transactions médicales n'ont pas toutes les mêmes besoins :

| Situation | Besoin principal |
|---|---|
| Urgence vitale | **vitesse** (quelques centaines de ms) |
| Donnée génétique | **sûreté maximale** (définitive, concerne aussi la famille) |
| Donnée clinique courante | un **équilibre** entre les deux |

**Notre idée, le Consensus Médical Contextuel (CMC) :** chaque transaction est validée avec une règle adaptée à son contexte.

### Six notions de base

1. **Hash (SHA-256).** C'est une « empreinte » de 64 caractères calculée à partir de n'importe quelle donnée. Si on change un seul octet, l'empreinte change complètement. Il est impossible de retrouver la donnée à partir de son empreinte. On s'en sert pour détecter toute modification.

2. **Signature numérique (Ed25519).** Chaque acteur possède deux clés :
   - une clé **privée**, qu'il garde secrète ;
   - une clé **publique**, que tout le monde connaît.

   Il signe avec sa clé privée, et n'importe qui vérifie la signature avec sa clé publique. Une signature prouve deux choses : **qui** a écrit le message, et que le message **n'a pas été modifié**.

3. **Bloc et chaîne.** Un bloc regroupe des transactions et contient le hash du bloc précédent. Si on modifie un ancien bloc, son hash change, et le lien avec le bloc suivant casse. C'est pour cela qu'on ne peut pas réécrire l'historique sans être détecté.

4. **Consensus.** C'est la règle qui décide quand un bloc est accepté par le réseau. Exemple : « plus de la moitié des validateurs ont voté oui ».

5. **Nœud byzantin.** C'est un nœud qui **triche** : il ment, falsifie ou vote n'importe comment. On le distingue d'un nœud en panne (*crash*), qui ne répond simplement plus. Un résultat théorique classique : on tolère **f** tricheurs si on a au moins **n = 3f + 1** nœuds, et qu'on exige **2f + 1** votes. Avec 10 nœuds, f = 3 et il faut 7 votes.

6. **Chiffrement.**
   - **Chiffrement symétrique (AES) :** la même clé chiffre et déchiffre.
   - **Chiffrement asymétrique (X25519) :** on chiffre pour quelqu'un avec sa clé publique, et lui seul peut ouvrir avec sa clé privée.

### Les cinq couches du projet (diapositive 4)

```
Application : passerelle FHIR · portefeuille patient · identités pseudonymes   (Membre 4)
Exécution   : consentements · break-glass · journal d'audit · smart contracts   (Membres 4 et 3)
Consensus   : détection de contexte · ordonnanceur · moteur CMC · réputation    (Membres 2 et 1)
Réseau      : P2P simulé · nœuds validateurs                                    (Membres 1 et 2)
Stockage    : chaîne + Merkle · stockage hors chaîne chiffré                    (Membre 1)
```

**Pourquoi un prototype en Python et des contrats Solidity séparés ?**
- Le prototype Python nous permet de concevoir **notre propre consensus**, ce qu'on ne peut pas faire sur Ethereum.
- Les contrats Solidity montrent la même logique dans un format standard (ERC-721 et ERC-20), comme le demande l'énoncé.
- Le pont web3.py (Membre 3) relie les deux : chaque opération de MedChain est rejouée sur les contrats.

---

## Membre 1 : architecture et cœur blockchain

### En une phrase
Membre 1 a construit **la chaîne elle-même** : comment une transaction est signée, comment les blocs sont reliés entre eux, où sont stockées les données, comment le réseau est simulé, et comment on choisit quel bloc produire ensuite.

### 1.1 Les transactions : `core/transaction.py`
Une transaction est une demande d'action sur la chaîne. Il en existe 7 types :

| Type | Sens |
|---|---|
| `REGISTER_IDENTITY` | inscrire un patient ou un praticien |
| `ADD_RECORD` | ajouter un dossier (seulement son empreinte et sa référence, jamais les données) |
| `GRANT_CONSENT` / `REVOKE_CONSENT` | le patient donne ou retire un consentement |
| `ACCESS_REQUEST` | un praticien demande à lire un dossier |
| `BREAK_GLASS` | accès d'urgence vitale |
| `REVIEW_BREAK_GLASS` | un auditeur juge l'accès d'urgence après coup |

Chaque transaction contient : le type, l'émetteur, sa clé publique, le contenu (`payload`), l'heure, un **nonce** et une **signature**.

- **L'identifiant `tx_id`** est le hash du contenu. Si on modifie la transaction, son identifiant change.
- **La signature** porte sur ce même contenu, mis sous une forme JSON *canonique* (clés triées) : tout le monde calcule exactement les mêmes octets.
- **Le nonce** est un compteur propre à chaque émetteur (1, 2, 3, …). La paire (émetteur, nonce) ne peut servir qu'une fois, ce qui empêche le **rejeu**, c'est-à-dire renvoyer une ancienne transaction valide.

### 1.2 Les blocs et l'arbre de Merkle : `core/block.py`
Un bloc contient : sa hauteur, le hash du bloc précédent, l'heure, le **mode de consensus utilisé**, le proposeur, les transactions et la **racine de Merkle**.

**L'arbre de Merkle** permet de résumer toutes les transactions en une seule empreinte. On hache les identifiants des transactions deux par deux, puis on recommence, jusqu'à n'avoir qu'un seul hash :

```
        racine = H(H12 + H34)
        /                 \
  H12 = H(t1+t2)     H34 = H(t3+t4)
   /     \             /     \
  t1     t2           t3     t4
```

Si une seule transaction change, la racine change. Le hash du bloc est calculé sur son **en-tête**, qui contient la racine : il « couvre » donc toutes les transactions.

Le bloc contient aussi la **signature du proposeur** et les **votes signés** des validateurs.

### 1.3 La chaîne : `core/chain.py`
- **`check_link(bloc)`** vérifie un nouveau bloc avant de l'ajouter :
  - sa hauteur est celle de la tête plus 1 ;
  - son `prev_hash` est bien le hash de la tête ;
  - son heure n'est pas antérieure à celle de la tête ;
  - sa racine de Merkle est cohérente.
- **`verify_integrity()`** rejoue toute la chaîne : les liens, les racines de Merkle et **toutes les signatures**. Elle renvoie la hauteur du premier bloc corrompu.
- Le premier bloc, la **genèse**, a un `prev_hash` composé de 64 zéros.

### 1.4 Le stockage : `storage.py`
C'est le **stockage hybride**, c'est-à-dire réparti entre la chaîne et l'extérieur de la chaîne :
- **Sur la chaîne :** seulement l'empreinte du dossier et son **CID**.
- **Hors chaîne :** le dossier **chiffré**, dans `OffChainStore`, qui simule un stockage hospitalier ou un IPFS privé.
- **CID** signifie identifiant de contenu. Ici, c'est le hash SHA-256 du dossier chiffré. À chaque lecture, `get()` recalcule ce hash. S'il ne correspond plus au CID, une `IntegrityError` est levée : la falsification est détectée.
- La fonction `tamper()` sert dans les tests à simuler une modification malveillante.
- `save_chain` et `load_chain` sauvegardent la chaîne en JSON.

**Pourquoi ne pas mettre les données sur la chaîne ?** On ne peut rien effacer d'une blockchain. Or le RGPD impose un droit à l'effacement, et les données médicales sont volumineuses. Si on supprime le fichier hors chaîne, il ne reste sur la chaîne qu'une empreinte, inutilisable seule.

### 1.5 Le réseau simulé : `network.py`
- Chaque message met **20 ms plus une variation aléatoire de 0 à 15 ms**. La graine aléatoire est fixe, donc les résultats sont reproductibles.
- **`broadcast(n)`** : un nœud envoie à n destinataires, ce qui coûte n messages.
- **`all_to_all(n)`** : chaque nœud envoie à tous les autres, ce qui coûte n × (n − 1) messages. C'est la phase coûteuse du BFT.
- Le simulateur compte les **messages** et les **octets** : c'est notre mesure du coût de chaque mode.
- L'interface est isolée du reste : on pourra la remplacer par de vrais sockets sans toucher au consensus.

### 1.6 La façade et l'ordonnanceur : `simulation.py`
`MedChain` assemble tous les éléments : les nœuds, la réputation, le réseau, la chaîne, l'état et le moteur de consensus. Toute transaction passe par cinq étapes :

1. `submit(tx)` détecte le contexte (code de Membre 2) et range la transaction dans **une des 3 files d'attente** : URGENCE, STRICT ou STANDARD.
2. `_plan()`, l'**ordonnanceur**, choisit le prochain bloc à produire.
3. `step()` lance **un tour de consensus**.
4. Si le bloc est **finalisé**, c'est-à-dire accepté définitivement par le réseau, on note l'heure de finalisation de chaque transaction. Sinon, les transactions retournent en tête de leur file.
5. `metrics()` calcule le TPS, la latence, le taux de finalité, l'équité, etc.

**Les règles de l'ordonnanceur (diapositive 7)**, avec une taille de bloc de 50 :
- Les urgences passent **toujours en tête** du bloc suivant.
- S'il n'y a **que** des urgences en attente, on fait un **bloc URGENCE dédié** : 4 validateurs et 1 phase, c'est le plus rapide.
- Les transactions STRICT sont **regroupées en lots**. Un bloc STRICT part dans trois cas :
  - au moins 25 transactions STRICT attendent ;
  - **ou** la plus ancienne attend depuis 150 ms (`STRICT_MAX_WAIT_MS`) ;
  - **ou** il n'y a rien d'autre en attente.

  Le bloc STRICT est complété avec des transactions STANDARD, qui obtiennent alors une garantie plus forte.
- Sinon, on produit un bloc STANDARD.

**Pourquoi regrouper ?** Un bloc STRICT coûte environ n² messages, qu'il contienne 1 ou 50 transactions. En le remplissant, on divise ce coût par le nombre de transactions. C'est d'où vient le **−51 % de messages** mesuré.

`add_validator` et `remove_validator` ajoutent ou retirent un établissement en cours de route ; c'est testé dans l'expérience E4. Un nouveau venu commence avec une confiance réduite.

### Ce que prouvent tes 7 tests (`test_core.py`)
| Test | Ce qu'il prouve |
|---|---|
| `test_signature_valide_et_falsification_detectee` | une transaction modifiée après signature est rejetée |
| `test_merkle_change_si_une_tx_change` | la racine de Merkle dépend de chaque transaction |
| `test_chainage_et_integrite` | une modification d'un ancien bloc est détectée |
| `test_bloc_mal_chaine_refuse` | un bloc avec un mauvais `prev_hash` est refusé |
| `test_rejeu_detecte` | la même paire (émetteur, nonce) est refusée la deuxième fois |
| `test_chiffrement_et_scellement` | chiffrer puis déchiffrer redonne la donnée, et un tiers ne peut pas ouvrir |
| `test_offchain_falsification_detectee` | un fichier modifié hors chaîne est détecté |

### À dire à l'oral (30 secondes)
> « J'ai construit le socle. Chaque transaction est signée en Ed25519 et protégée contre le rejeu par un nonce. Les blocs sont chaînés par hash et résument leurs transactions par un arbre de Merkle : modifier le passé est détecté. Les données restent chiffrées hors chaîne, identifiées par leur hash. Enfin, l'ordonnanceur fait passer les urgences en premier et regroupe les transactions sensibles pour amortir le coût du BFT. »

### Questions probables du jury
- **« Que se passe-t-il si on modifie un bloc ancien ? »**
  - La racine de Merkle de ce bloc, ou son hash, change.
  - Le bloc suivant pointe vers l'ancien hash, donc le lien casse.
  - `verify_integrity()` renvoie la hauteur du bloc corrompu.
- **« Pourquoi Ed25519 plutôt que ECDSA ? »** Ses signatures sont rapides, courtes (64 octets) et déterministes : pas de risque de mauvais nombre aléatoire. C'est important car chaque vote est signé.
- **« Votre réseau est simulé : vos latences sont-elles réalistes ? »**
  - Les délais (20 à 35 ms) correspondent à un réseau régional entre hôpitaux.
  - La cryptographie, en revanche, est réelle : on mesure son vrai temps de calcul.
  - Le transport réel est prévu, car l'interface est isolée.

### Phase finale (25 déc → 8 jan) : ce que tu as ajouté

**1.7 L'API REST : `node/api.py` (diapositive 12)**
- C'est la porte d'entrée d'un système hospitalier : il envoie du JSON en HTTP, MedChain répond en JSON. C'est la « simulation HL7/FHIR » demandée par l'énoncé.
- Construite avec `http.server` de la bibliothèque standard (aucune dépendance) ; `ThreadingHTTPServer` sert plusieurs requêtes à la fois, et un verrou (`RLock`) protège la chaîne.
- Une table de routes associe une expression régulière à une fonction :
  - lecture : `GET /api/metrics`, `/api/chain`, `/api/chain/{h}`, `/api/reputation`, `/api/records`, `/api/audit/{patient}`, `/api/actors`, `/api/integrity` ;
  - écriture : `POST /api/fhir`, `/api/consent`, `/api/revoke`, `/api/access`, `/api/records/{id}/read`, `/api/break-glass`, `/api/review`, `/api/simulate`.
- Les erreurs suivent les codes HTTP : 400 (requête mal formée), 403 (accès refusé), 404 (inconnu), 409 (conflit, par exemple un rejeu).
- Lancer : `cd node && python api.py`, puis ouvrir http://127.0.0.1:8000.

**1.8 Le tableau de bord : `node/dashboard/index.html`**
- Une seule page HTML + JavaScript, sans framework, qui interroge l'API toutes les 2 secondes.
- Elle affiche : tuiles (blocs, finalité, latences), répartition des modes URGENCE / STANDARD / STRICT, réputation de chaque établissement avec la ligne de quarantaine à 0,35, derniers blocs, journal du patient, et des boutons pour déclencher les scénarios.

**1.9 Le contrôle d'admission : `simulation.py`**
- Avant d'entrer dans le mempool (la file d'attente), chaque transaction est vérifiée : signature, autorisation, nonce déjà consommé, et doublon déjà en attente.
- Une transaction refusée lève `AdmissionError` et est comptée dans les métriques (`admission_rejects`).
- Intérêt : un rejeu est arrêté **avant** de coûter un tour de consensus. Les validateurs revérifient quand même tout dans le bloc (défense en profondeur).

**Tes 5 nouveaux tests (`test_api.py`)** : lecture du tableau de bord, flux FHIR → consentement → accès → lecture, break-glass en URGENCE et génétique en STRICT, codes d'erreur, simulation de charge. Le serveur est lancé sur un port libre dans un fil d'exécution.

**À dire à l'oral (30 s, diapositive 12)** : « MedChain s'utilise comme un vrai service : un hôpital envoie une ressource FHIR à notre API, elle est chiffrée côté client et le mode de consensus est choisi automatiquement. Le tableau de bord montre en direct les blocs, les modes et la réputation : ici, l'établissement malveillant est en quarantaine. »

**Questions probables du jury**
- **« Pourquoi pas FastAPI ? »** Pour n'avoir aucune dépendance de plus : `http.server` suffit pour une démonstration et se lance partout. Le découpage en routes permettrait de passer à FastAPI sans toucher au cœur.
- **« L'API est-elle authentifiée ? »** Dans la démo, l'API agit pour des identités déjà enregistrées et signe en leur nom. En production, chaque hôpital signerait lui-même ses transactions (la clé ne quitterait pas l'hôpital), et l'API serait derrière TLS mutuel.

---

## Membre 2 : Consensus Médical Contextuel et réputation

### En une phrase
Membre 2 a écrit **l'innovation du projet** : un consensus qui détecte le contexte clinique de chaque transaction et choisit la règle de validation adaptée. Membre 2 a aussi écrit une **réputation** qui écarte automatiquement les établissements tricheurs.

### 2.1 La détection de contexte : `context.py` (diapositive 5)
Pour chaque transaction, on mesure quatre signaux :

| Signal | Comment on le mesure |
|---|---|
| Urgence déclarée | transaction `BREAK_GLASS`, ou drapeau `emergency` |
| Type de donnée | sensibilité : administrative = 1, clinique ou imagerie = 2, génétique = 3 |
| Nombre d'acteurs | émetteur, patient, destinataire, nombre de dossiers concernés |
| Type d'opération | poids de 0,2 (inscription) à 1,0 (break-glass) |

On en tire un **score de risque** compris entre 0 et 1 :

```
ρ = 0,6 × sensibilité_normalisée + 0,2 × acteurs_normalisé + 0,2 × poids_opération
```

Puis trois règles, appliquées **dans cet ordre** :
- **R1 :** une urgence déclarée donne le mode **URGENCE**.
- **R2 :** une donnée génétique, **ou** ρ ≥ 0,70, donne le mode **STRICT**.
- **R3 :** sinon, mode **STANDARD**.

**Deux exemples de calcul :**
- **Ajout d'un dossier clinique.**
  - Sensibilité : (2 − 1) / 2 = 0,5.
  - Acteurs : 2 (le médecin et le patient), soit (2 − 1) / 4 = 0,25.
  - Opération : 0,5.
  - ρ = 0,6 × 0,5 + 0,2 × 0,25 + 0,2 × 0,5 = 0,45, donc mode **STANDARD**.
- **Ajout d'un dossier génétique.** La règle R2 s'applique directement, donc mode **STRICT**.

*Remarque honnête :* avec les poids actuels, c'est surtout le type génétique qui déclenche R2. Le seuil de 0,70 sert de filet de sécurité pour des opérations futures plus risquées. L'étude de sensibilité (E5, section 2.8) confirme que 0,70 est dans un plateau stable.

### 2.2 Les trois politiques : `consensus/policies.py` (diapositive 6)

| | **URGENCE** | **STANDARD** | **STRICT** |
|---|---|---|---|
| Comité | les **4** établissements les plus fiables (réputation ≥ 0,6) | tous ceux dont la réputation ≥ 0,3 | tous ceux dont la réputation ≥ 0,5 |
| Quorum | > 50 % du poids | > 50 % du poids | **≥ 2/3 du poids ET ≥ 2f+1 votes** |
| Phases | 1 | 1 | **2** (*prepare* puis *commit*, comme PBFT) |
| Attente maximale des absents | 100 ms | 200 ms | 400 ms |
| Usage | break-glass, urgence vitale | données courantes | génétique, risque élevé |

- **Le « poids »** d'un validateur est son score de réputation. Un établissement fiable pèse plus qu'un établissement suspect.
- **Le coût en messages par bloc**, pour n validateurs :
  - 1 phase : la proposition est envoyée à n − 1 nœuds, et les votes reviennent, soit environ **2(n − 1)** messages. Pour n = 10, cela fait 18 messages.
  - 2 phases : la proposition (n − 1), puis deux échanges de tous vers tous (2 × n(n − 1)), soit **189 messages** pour n = 10.
- **Repli :** si un comité a moins de 3 membres (4 pour STRICT), on prend tous les nœuds qui ne sont pas en quarantaine.

### 2.3 Le moteur, un tour de consensus : `consensus/engine.py`
`run_round(mode, txs)` se déroule en 7 étapes :

1. **Comité.** On écarte les nœuds en quarantaine et ceux dont la réputation est trop basse. On trie les autres par réputation, et on en garde au plus 4 en URGENCE.
2. **Proposeur.** Il est tiré au sort **proportionnellement à la réputation**.
   - La graine du tirage est `sha256(hash du dernier bloc | numéro du tour)`.
   - Tous les nœuds calculent donc le **même** proposeur, et personne ne peut le prévoir longtemps à l'avance.
3. Le proposeur **construit et signe** le bloc.
4. **Validation objective.** Chaque nœud vérifie le bloc avec `ValidatorNode.validate` : le lien avec la chaîne, la signature du proposeur, l'absence de doublon, et pour chaque transaction la signature, le rejeu et l'usurpation d'identité. Tous les nœuds honnêtes arrivent à la même conclusion.
5. **Votes signés.** On vérifie chaque signature de vote ; un vote non signé est ignoré.
6. **Décompte** avec `quorum_reached`.
   - En mode STRICT, il faut aussi au moins 2f+1 votes, avec f = ⌊(n − 1) / 3⌋.
   - Si le quorum n'est pas atteint et que des nœuds n'ont pas répondu, on attend jusqu'au délai maximal du mode.
7. **Finalisation.**
   - Si le quorum est atteint, le bloc est ajouté, ses transactions sont exécutées, et on met à jour les réputations.
   - Si un bloc invalide était finalisé, ce serait une **violation de sûreté**. Elle est comptée, et elle n'est jamais arrivée.

**L'équité** est mesurée par l'**indice de Jain**, appliqué au nombre de blocs proposés par chaque nœud honnête. L'indice vaut 1 si tous les nœuds proposent autant.

### 2.4 Les nœuds : `node.py`
Il y a trois comportements possibles :
- **HONNÊTE :** il construit des blocs corrects et vote selon la validité réelle du bloc.
- **CRASH :** il ne répond jamais.
- **BYZANTIN :**
  - quand il propose, il **modifie le contenu** d'une transaction sans pouvoir la re-signer, donc la signature devient fausse ;
  - quand il vote, il vote **à l'inverse** de la vérité.

### 2.5 La réputation : `reputation.py` (diapositive 8)

```
score = (0,50 × conformité + 0,25 × certification + 0,25 × participation) × (1 − min(1, incidents))
```

| Critère | Sens | Évolution |
|---|---|---|
| Conformité | votes et propositions corrects | +5 % vers 1 à chaque bon vote (lent), × 0,6 à chaque faute (rapide) |
| Certification | établissement certifié ? | 1 ou 0 |
| Participation | répond aux tours ? | −20 % à chaque absence |
| Incidents | pénalités cumulées | × 0,97 à chaque tour (on oublie lentement) |

**Les pénalités**, ajoutées aux incidents :
- vote contraire à la vérité : **+0,25** ;
- bloc falsifié proposé : **+1,0**, ce qui donne un score de 0 et une quarantaine immédiate ;
- accès refusé d'un praticien de l'établissement : +0,05 ;
- break-glass jugé abusif : +0,30.

**La quarantaine :** si le score passe **sous 0,35**, le nœud est exclu de tous les comités pendant **30 tours**. À son retour, sa conformité est plafonnée à 0,5 : c'est la **probation**. En pratique, il ne peut pas entrer dans un comité STRICT tout de suite.

**Exemple de calcul : un nœud byzantin qui vote faux.**
- **Au départ :** conformité 0,8, certification 1, participation 1, aucun incident. Score = 0,5 × 0,8 + 0,25 + 0,25 = **0,90**.
- **Après le 1er vote faux :**
  - conformité 0,8 × 0,6 = 0,48 ;
  - incidents 0,25 ;
  - score = (0,24 + 0,5) × 0,75 = **0,555**.
- **Au tour suivant, après le 2e vote faux :**
  - conformité 0,288 ;
  - incidents 0,25 × 0,97 + 0,25 ≈ 0,49 ;
  - score ≈ 0,644 × 0,51 = **0,33**. C'est sous 0,35, donc **quarantaine**.
- **Conclusion :**
  - un mauvais votant est isolé en **1 tour** après sa première faute ;
  - un proposeur tricheur est isolé en **0 tour** ;
  - d'où le « 0 à 1 tour » (environ 30 ms) de la diapositive 15.

**Pourquoi parle-t-on de « fautes prouvées » ?**
- Chaque vote est **signé**. Un vote « oui » sur un bloc objectivement invalide est donc une **preuve** contre son auteur.
- Personne ne peut faire baisser la réputation d'un autre simplement en l'accusant : seules les preuves comptent.

### Ce que prouvent tes 9 premiers tests (`test_consensus.py`)
| Test | Ce qu'il prouve |
|---|---|
| `test_detection_de_contexte` | break-glass → URGENCE, génétique → STRICT, clinique → STANDARD |
| `test_urgence_plus_rapide_et_moins_couteuse_que_strict` | l'urgence a bien une latence et un coût plus faibles |
| `test_reseau_sain_tout_finalise` | sans panne, 100 % des blocs sont finalisés |
| `test_nodes_crash_tolere` | des nœuds en panne n'empêchent pas la finalité |
| `test_byzantins_33_pourcent_aucune_violation_de_surete` | avec 33 % de tricheurs, aucun bloc invalide n'est accepté |
| `test_reputation_met_en_quarantaine_les_byzantins` | les tricheurs sont mis en quarantaine |
| `test_bloc_falsifie_rejete_et_proposeur_puni` | un bloc falsifié est rejeté et son proposeur sanctionné |
| `test_variation_dynamique_des_validateurs` | l'ajout ou le retrait de validateurs se fait sans perte |
| `test_mode_non_adaptatif_baseline` | les modes fixes (comparaison de E3) fonctionnent |

### À dire à l'oral (30 secondes)
> « Chaque transaction reçoit un score de risque calculé à partir de quatre signaux, et trois règles en déduisent le mode. Une urgence est validée par les 4 établissements les plus fiables en une phase. Une donnée génétique exige un BFT en deux phases, avec 2/3 du poids et 2f+1 votes. Les votes sont signés : un vote contraire à la vérité est une preuve, la réputation chute et le nœud est mis en quarantaine en un tour au plus. »

### Questions probables du jury
- **« Que se passe-t-il avec 33 % de byzantins ? »** (expérience E2, 10 validateurs dont 3 tricheurs)
  - **Sans réputation :** les tricheurs restent proposeurs environ 1 fois sur 3. Leurs blocs falsifiés sont rejetés et il faut recommencer. Seuls **63,5 %** des tours aboutissent.
  - **Avec réputation :** ils sont isolés tout de suite, et **100 %** des tours aboutissent.
  - **Dans les deux cas,** aucun bloc invalide n'est accepté, car les 7 honnêtes votent « non ».
- **« Pourquoi 2f+1 votes en plus des 2/3 du poids ? »** Le poids seul pourrait laisser quelques établissements très bien notés valider une donnée génétique à eux seuls. Le nombre de votes garantit qu'au moins f+1 honnêtes ont approuvé.
- **« Le tirage du proposeur favorise-t-il les gros établissements ? »** Il favorise les établissements **fiables**, pas les gros. L'équité entre honnêtes est mesurée par l'indice de Jain.
- **« Un nœud peut-il tricher rarement pour rester sous le seuil ? »** Oui, c'est l'attaque lente : voir la section 2.7 ci-dessous. Même dans ce cas, la sûreté est préservée, car chaque bloc invalide est rejeté par les honnêtes.

### Phase finale (25 déc → 8 jan) : ce que tu as ajouté

**2.6 Deux nouveaux comportements de nœud : `node.py`**
- `SLOW_BYZANTINE` : le nœud vote honnêtement, sauf une fois sur `cheat_every` (k) où il vote faux. Il essaie de rester sous le seuil de quarantaine.
- `FLAKY` : un nœud **honnête** mais instable, qui manque 30 % des tours (panne réseau). Il sert à vérifier qu'on ne punit pas un honnête par erreur (faux positif).

**2.7 L'attaque lente, expérience E6 (diapositive 19)**
- Idée : chaque faute coûte −0,25 en conformité, mais chaque bon vote rend +5 %. Si on triche assez rarement, la réputation « remonte » entre deux fautes.
- Calcul : les incidents décroissent de ×0,97 par tour, donc à l'équilibre l'indicateur d'incident vaut environ ι* ≈ 0,25 / (1 − 0,97ᵏ). Plus k est grand, plus ι* est petit.
- Résultats (5 graines, 300 tours) :

| Triche 1 fois sur k | 1 | 2 | 5 | 10 | 20 | 50 |
|---|---|---|---|---|---|---|
| 1re quarantaine au tour | 1 | 3 | 14 | 29 | 119 | jamais |
| Temps en quarantaine | 97 % | 94 % | 77 % | 58 % | 19 % | 0 % |

- À k = 50, l'attaquant n'est plus isolé, mais son poids tombe à 82 % de celui d'un honnête, et un vote faux isolé ne change rien face à une majorité honnête. **0 violation de sûreté** dans tous les cas.

**2.8 L'étude de sensibilité, expérience E5 (diapositive 18)**
- **Seuil de risque STRICT (0,70)** : à 0,40, 84 % du trafic part en BFT (trop cher) ; dès 0,60, seule la génétique y reste. 0,70 est au milieu d'un plateau stable.
- **Attente des lots `STRICT_MAX_WAIT_MS` (150 ms)** : 50 ms donne une génétique à 166 ms mais 14 messages par transaction ; 150 ms donne 220 ms et 9,4 messages ; 600 ms descend à 5,5 messages, mais la latence monte à 436 ms. 150 ms est le compromis.
- **Comité d'urgence (4)** : de 3 à 7 membres, la latence reste entre 105 et 109 ms, mais le coût en messages grandit. 4 tolère 1 byzantin.
- **Seuil de quarantaine (0,35)** : à 0,25, l'attaquant lent n'est pas isolé ; à 0,35, il l'est sans faux positif ; à 0,75, le nœud honnête instable est exclu à tort.

**Tes 3 nouveaux tests (`test_consensus.py`)** : attaquant à 1 sur 10 détecté, attaquant à 1 sur 50 non détecté mais poids réduit, nœud instable jamais mis en quarantaine.

**À dire à l'oral (30 s, diapositives 18–19)** : « Nos seuils ne sont pas arbitraires : l'étude de sensibilité montre qu'ils sont dans des zones stables. Et tricher rarement ne paie pas : à une fois sur 10, l'attaquant est isolé au tour 29 ; à une fois sur 50, il n'est plus isolé, mais il ne pèse presque plus rien et n'a jamais cassé la sûreté. »

**Question probable** : **« Comment contrer l'attaquant à 1 sur 50 ? »** En gardant un historique des fautes prouvées (par exemple, exclusion définitive après N fautes sur une fenêtre longue). C'est dans les perspectives du rapport.

---

## Membre 3 : smart contracts

### En une phrase
Membre 3 a traduit les règles de MedChain en **4 contrats Solidity** qui suivent les standards demandés par l'énoncé : les dossiers en ERC-721, les jetons d'accès en ERC-20, un gestionnaire de consentement et un journal d'audit. Ils sont testés avec Hardhat.

### Rappel : ERC-721 et ERC-20
- **ERC-721** est le standard des **NFT** : chaque jeton est **unique**. Ici, un jeton égale un dossier médical.
- **ERC-20** est le standard des jetons **interchangeables**, comme une monnaie. Ici, un jeton égale **un droit d'accès**.
- **OpenZeppelin 5** est une bibliothèque de contrats audités. Nous l'utilisons pour ne pas réécrire ces standards nous-mêmes, ce qui réduit le risque de faille.

### 3.1 `MedicalRecordNFT.sol` : le dossier (ERC-721)
- Seul un établissement (rôle `ESTABLISHMENT_ROLE`) peut créer un dossier avec `mintRecord(patient, empreinte, référence chiffrée, type)`. Le jeton appartient au **patient**.
- Le contrat stocke : l'empreinte du fichier, la référence du fichier chiffré hors chaîne, le type de donnée, la sensibilité (1, 2 ou 3), l'émetteur et la date.
- **Non transférable** (*soulbound*) : la fonction interne `_update` est réécrite. La création et la destruction restent possibles, mais tout transfert d'un compte à un autre échoue (`NonTransferable`). Un dossier ne se vend pas.
- `verifyIntegrity(id, hash)` vérifie qu'un fichier hors chaîne correspond bien à l'empreinte enregistrée.
- `eraseRecord(id)` met en œuvre le **droit à l'effacement** : seul le patient peut détruire son dossier.

### 3.2 `ConsentToken.sol` : le jeton d'accès (ERC-20)
- **0 décimale :** on ne peut pas avoir « un demi-accès ».
- **Création et destruction** de jetons réservées au rôle `MINTER_ROLE`, que seul le `ConsentManager` possède.
- **Non transférable :** même technique, avec `_update`. Un médecin ne peut pas céder son droit d'accès à un collègue.
- **Deux déploiements :**
  - **MAT** (*MedChain Access Token*) pour l'accès aux soins ;
  - **MRR** (*MedChain Research Right*) pour la recherche.

### 3.3 `ConsentManager.sol` : les règles
C'est le contrat central, qui a les droits sur les trois autres.

- **`grantConsent(dossier, destinataire, finalité, durée, nbAccès, génétiqueExplicite)`**
  - Seul le propriétaire du NFT, donc le patient, peut l'appeler.
  - **Limitation de finalité :**
    - la recherche est réservée aux chercheurs ;
    - les soins sont réservés aux praticiens ;
    - la recherche sur une donnée génétique exige le drapeau explicite.
  - Il crée **autant de jetons que d'accès accordés**, pour le destinataire.
  - Un nouveau consentement **remplace** l'ancien pour le même dossier, le même destinataire et la même finalité : les jetons ne se cumulent pas.
- **`requestAccess(dossier, finalité)`**
  - Si le consentement est valide (non révoqué, non expiré, accès restants), le contrat **brûle 1 jeton**, ouvre une fenêtre d'accès de 10 minutes, et journalise un accès **ACCORDÉ**.
  - Sinon, il journalise un accès **REFUSÉ**, avec le niveau WARNING.
  - ⚠️ **Il ne fait pas `revert` en cas de refus**, volontairement. Un `revert` annule toute la transaction, **y compris l'écriture dans le journal**. La tentative illégale disparaîtrait alors de l'historique.
- **`revokeConsent` et `expireConsent`** brûlent les jetons restants et coupent l'accès immédiatement.
- **`breakGlass(dossier, justification)`**
  - Il est réservé aux praticiens, et la justification est obligatoire.
  - Il donne un accès immédiat **pendant 1 h**, et journalise l'accès avec le niveau **CRITIQUE**.
  - Il émet un événement pour **notifier** le patient, les auditeurs et l'établissement.
- **`reviewBreakGlass(id, justifié)`**
  - Seul un auditeur peut l'appeler.
  - Si l'accès d'urgence est jugé **abusif**, l'accès est coupé et le compteur d'abus du praticien augmente.
  - **Après 2 abus**, le droit de break-glass du praticien est **suspendu**.

### 3.4 `AccessAuditLog.sol` : le journal
- **En ajout seul :** il n'existe aucune fonction pour modifier ou supprimer une entrée.
- **Écriture réservée** au rôle `WRITER_ROLE`, donné uniquement au `ConsentManager`. Personne ne peut inventer une fausse entrée.
- `entriesOfPatient(patient)` permet au patient de voir **tout l'historique des accès** à ses données.

### 3.5 Le déploiement : `scripts/deploy.js`
1. Le script déploie les 5 instances : le NFT, MAT, MRR, le journal et le `ConsentManager`.
2. Il donne au `ConsentManager` le rôle `MINTER_ROLE` sur MAT et MRR, et le rôle `WRITER_ROLE` sur le journal.
3. Il écrit les adresses obtenues dans `deployments.<réseau>.json`.

Les tests réutilisent la même fonction `deployAll`.

### Ce que prouvent tes 18 tests (`contracts/test/MedChain.test.js`)
- **NFT (4 tests) :**
  - la création par un établissement, avec ses métadonnées ;
  - le refus de la création par un acteur non habilité ;
  - le refus du transfert ;
  - l'effacement par le patient uniquement.
- **Jeton (1 test) :** 0 décimale, création réservée au `ConsentManager`, transfert refusé.
- **Consentement (9 tests) :**
  - seul le patient peut consentir ;
  - un accès accordé brûle 1 jeton ;
  - un accès refusé est journalisé ;
  - le nombre d'accès est limité ;
  - le refus après expiration ;
  - la révocation ;
  - la limitation de finalité ;
  - le consentement explicite pour la génétique ;
  - le remplacement sans cumul.
- **Break-glass (3 tests) :**
  - l'accès immédiat, avec notification et audit critique ;
  - la justification obligatoire ;
  - la suspension après 2 abus.
- **Journal (1 test) :** l'écriture est réservée au `ConsentManager`.

### À dire à l'oral (30 secondes)
> « Un dossier est un NFT ERC-721 qui appartient au patient et ne peut pas être transféré. Un consentement crée des jetons ERC-20 non transférables : un jeton égale un accès, et il est brûlé à chaque lecture. Le ConsentManager applique la finalité, la durée et le nombre d'accès, et gère le break-glass avec une revue a posteriori. Chaque tentative, même refusée, est écrite dans un journal en ajout seul que le patient consulte. »

### Questions probables du jury
- **« Pourquoi un ERC-20 pour le consentement ? »** Un consentement « 3 accès » se représente naturellement par 3 jetons. On les compte, on les brûle à chaque usage, et on brûle le reste en cas de révocation. C'est simple et vérifiable par tous.
- **« Le patient peut-il effacer le journal pour cacher quelque chose ? »** Non. Le journal n'a pas de fonction de suppression, et seul le `ConsentManager` y écrit.
- **« Combien coûte chaque opération ? »** Voir le rapport de gas ci-dessous : environ 333 000 gas pour un consentement et 160 000 pour un accès.

### Phase finale (25 déc → 8 jan) : ce que tu as ajouté

**3.6 Le rapport de gas : `contracts/gas-report.txt`**
- Le gas mesure le travail de calcul et de stockage d'une transaction Ethereum. Il est payé en ETH : c'est le coût réel d'utilisation.
- Généré avec le plugin `hardhat-gas-reporter` : `REPORT_GAS=1 npx hardhat test` (sous PowerShell : `$env:REPORT_GAS=1; npx hardhat test`).
- Moyennes principales :

| Fonction | Gas moyen |
|---|---|
| `grantConsent` | 333 406 |
| `breakGlass` | 305 907 |
| `requestAccess` | 161 559 |
| `reviewBreakGlass` | 161 432 |
| `revokeConsent` | 154 289 |
| `mintRecord` | 142 576 |
| `eraseRecord` | 43 187 |
| Déploiement des 4 contrats | ≈ 6,1 millions |

- Conclusion à retenir : un accès coûte environ 160 000 gas **même s'il est refusé**, parce qu'il est journalisé. Mettre tout le trafic hospitalier sur un réseau public serait trop cher : d'où l'architecture hybride, où MedChain porte le trafic et l'EVM sert d'ancrage vérifiable.

**3.7 Le pont MedChain → contrats : `node/medchain/bridge.py` (diapositive 13)**
- Il utilise **web3.py** pour parler à un nœud Hardhat local (`npx hardhat node`, adresse http://127.0.0.1:8545).
- Chaque acteur MedChain reçoit un compte Ethereum **déterministe** (clé dérivée de son identifiant), crédité de 1 ETH et doté du bon rôle (`AccessControl`). Les transactions sont signées localement.
- `sync()` relit les blocs finalisés de MedChain et rejoue chaque opération sur les contrats : dossier → `mintRecord`, consentement → `grantConsent`, accès → `requestAccess`, break-glass → `breakGlass`, revue → `reviewBreakGlass`, révocation → `revokeConsent`.
- Pour chaque opération, il compare la décision MedChain (accordé ou refusé) à celle du contrat : c'est la colonne « cohérent ».
- Démo : `cd node && python bridge_demo.py`. Résultat : **17/17 décisions identiques**, 2/2 empreintes de dossier égales, 16 entrées dans le journal on-chain. Le rapport est dans `node/experiments/results/bridge_report.md`.

**Ton nouveau test (`test_bridge.py`)** : il synchronise un scénario et vérifie la cohérence ; il est ignoré automatiquement si aucun nœud Hardhat ne tourne.

**À dire à l'oral (30 s, diapositive 13)** : « Les deux mondes sont reliés : le pont rejoue chaque opération de MedChain sur nos contrats, et les décisions sont identiques, 17 sur 17. Le rapport de gas justifie l'architecture : un accès coûte 160 000 gas, donc l'EVM sert d'ancrage, pas de support du trafic courant. »

**Questions probables du jury**
- **« Et si les deux côtés divergent ? »** Le pont le signale (opération « incohérente ») ; MedChain fait foi pour le trafic, le contrat sert de preuve publique. Dans notre scénario, il n'y a aucune divergence.
- **« Pourquoi des comptes déterministes ? »** Pour que la démo soit reproductible : le même acteur a toujours la même adresse. En production, chaque établissement gérerait sa propre clé.

Pendant la démo, Membre 3 lance `npx hardhat node` puis `python bridge_demo.py`.

---

## Membre 4 : données de santé, tests et expérimentation

### En une phrase
Membre 4 a écrit **toutes les règles médicales** : identités, consentement, break-glass, journal, chiffrement des dossiers FHIR. Membre 4 a aussi écrit la **démo** et la **campagne de mesures** (E1 à E8), la **preuve à divulgation nulle** et les **attaques du domaine santé**. La campagne prouve que le consensus fonctionne.

### 4.1 Les identités et pseudonymes : `identity.py`
- Il y a **5 rôles** : patient, praticien, établissement, chercheur et auditeur.
- **Inscriptions :**
  - un établissement inscrit **ses propres** praticiens et chercheurs ;
  - un patient s'inscrit lui-même ;
  - les établissements et l'auditeur sont créés à la genèse.
- **Pseudonymes :**
  - le patient possède **un secret maître** ;
  - pour chaque établissement, il en dérive des clés différentes, donc **un pseudonyme différent**, de la forme `pat-` suivi de 16 caractères ;
  - deux hôpitaux voient deux identités différentes et **ne peuvent pas relier** les dossiers.
- **Corrélation contrôlée :** si le patient le veut, `make_link_proof` signe un même message avec ses deux pseudonymes. C'est la **preuve** qu'ils lui appartiennent tous les deux, et `verify_link_proof` la vérifie.

### 4.2 Les règles métier : `execution.py`
`WorldState` est l'état de la chaîne : les identités, les dossiers, les consentements, les accès en cours, le journal et les notifications.

- **`precheck(tx)`** contient les contrôles faits par chaque validateur **avant de voter** :
  - la signature ;
  - le rejeu (nonce déjà utilisé) ;
  - l'usurpation d'identité (clé qui ne correspond pas à l'identité enregistrée).

  Ces contrôles servent à la validation objective utilisée par Membre 2.
- **`apply(tx)`** exécute la transaction après la finalisation du bloc. Chaque type a son *handler* (sa fonction de traitement). Une règle violée donne un reçu « refusé » avec la raison.

| Handler | Règles appliquées |
|---|---|
| `_add_record` | seul un praticien peut ajouter un dossier, à un patient existant, avec un type connu |
| `_grant_consent` | seul **le patient propriétaire** consent, pour des dossiers qui sont les siens ; finalité parmi soins, recherche et assurance ; échéance future ; recherche réservée aux chercheurs ; génétique et recherche exigent `explicit_genetic` |
| `_revoke_consent` | seul le patient révoque, et les accès en cours sont **retirés immédiatement** |
| `_access_request` | on cherche un consentement valide (bon destinataire, bon dossier, bonne finalité, non révoqué, non expiré, accès restants). **Accordé :** fenêtre de 10 min. **Refusé :** journalisé avec le niveau WARNING, la confiance du praticien baisse de 0,1, et l'établissement reçoit une pénalité de réputation |
| `_break_glass` | justification obligatoire ; refusé si la confiance du praticien est inférieure à 0,5 (abus antérieurs). Sinon : accès **1 h**, audit **CRITIQUE**, **notification** du patient, de l'établissement et des auditeurs, statut « en attente de revue » |
| `_review_break_glass` | seul l'auditeur juge. Si l'accès est **abusif** : confiance du praticien −0,4 (deux abus suffisent pour perdre le droit), accès coupé, pénalité de réputation pour l'établissement |

`audit_for_patient(patient)` renvoie le journal d'un patient : **tout** y est, accès accordés **et** refusés.

### 4.3 Le chiffrement et FHIR : `fhir.py` et `crypto.py`
**FHIR** (*Fast Healthcare Interoperability Resources*) est le standard international d'échange de données de santé. Il s'appuie sur des ressources JSON : `Observation`, `ImagingStudy`, `MolecularSequence`, etc. Notre passerelle simule une API FHIR et associe chaque ressource à un type de donnée. Par exemple, `MolecularSequence` correspond au type GÉNÉTIQUE.

**Le flux de chiffrement côté client et de déchiffrement conditionnel :**

1. **Chiffrement.** La passerelle génère une **clé aléatoire** et chiffre la ressource en **AES-256-GCM**.
   - GCM chiffre **et** détecte toute modification, grâce à un code d'authentification.
   - Le `record_id` est lié au chiffré comme « donnée associée » (*AAD*). On ne peut donc pas présenter le chiffré d'un dossier comme s'il était un autre.
2. **Stockage.** Le chiffré va dans le stockage hors chaîne, et on obtient son CID.
3. **Scellement de la clé.** La clé est **scellée pour le patient** (X25519 + HKDF + AES-GCM, qui forment un ECIES simplifié). Seul le patient peut l'ouvrir.
4. **Sur la chaîne.** La transaction `ADD_RECORD` contient seulement le CID et l'empreinte du chiffré, **jamais les données**.
5. **Garde de la clé.** Le **portefeuille du patient** (`PatientWallet`) garde la clé.
6. **Libération de la clé.** Quand un médecin veut lire le dossier, le portefeuille vérifie **sur la chaîne** qu'il a un accès valide (`has_access`, par consentement ou break-glass). Seulement alors, il **re-scelle** la clé pour ce médecin.
7. **Lecture.** Le médecin ouvre la clé, récupère le chiffré (le CID est revérifié) et déchiffre.

**Comment marche le scellement ?**
- On crée une paire de clés **éphémère**, utilisée une seule fois.
- On fait un échange Diffie-Hellman entre cette clé éphémère et la clé publique du destinataire. On obtient un secret partagé, que seul le destinataire peut recalculer avec sa clé privée.
- HKDF transforme ce secret en une clé AES.

**Conséquence :** sans consentement valide sur la chaîne, la clé n'est jamais libérée. **Révoquer coupe donc aussi le déchiffrement** (scénario 6 de la démo).

### 4.4 La démo : `node/demo.py` (diapositive 21)
Elle déroule **11 scénarios** sur 7 établissements, dont 1 malveillant :
1. Le réseau et les réputations de départ.
2. Les praticiens inscrits par leur établissement, et une patiente avec 2 pseudonymes non reliables, plus la preuve de lien.
3. Un dossier FHIR chiffré, dont seule l'empreinte va sur la chaîne.
4. Un consentement : soins, 24 h, 2 accès.
5. Un accès accordé et déchiffré, puis une demande de recherche refusée.
6. Une révocation : l'accès est refusé et la clé n'est plus libérée.
7. Un break-glass en mode URGENCE, avec ses notifications.
8. Une donnée génétique validée en mode STRICT.
9. L'établissement malveillant mis en quarantaine.
10. Une falsification détectée sur la chaîne et hors chaîne.
11. Le journal consulté par la patiente.

### 4.5 Les expériences : `node/experiments/run_experiments.py`
- **La charge de travail** est générée par `scenario.py`. Le mélange de transactions est le suivant : **80 % clinique, 15 % génétique, 5 % urgence**.
- **Les arrivées suivent une loi de Poisson.** Les transactions arrivent au hasard, à un rythme moyen fixé. C'est plus réaliste qu'un envoi régulier.
- **La latence** est mesurée entre **l'arrivée** de la transaction et la **finalisation** de son bloc.
- **Taille des mesures :** chaque mesure couvre au moins 3 secondes simulées et au moins 400 transactions.
- **Graine fixe,** donc les résultats sont reproductibles.

| Expérience | Ce qu'on fait varier | Résultat principal |
|---|---|---|
| **E1** charge (7 validateurs) | 25 à 800 tx/s | 379 TPS à 400 tx/s, puis saturation. L'urgence reste entre 101 et 141 ms, même à 800 tx/s, alors que le clinique monte à environ 1 s |
| **E2** pannes (10 validateurs) | 0, 10, 20, 33 % de byzantins ou de nœuds en panne, avec ou sans réputation | Sans réputation, la finalité passe de 89 % à 77 % puis 63,5 %. Avec réputation : 100 %. Aucune violation de sûreté, détection en environ 30 ms |
| **E3** adaptatif contre modes fixes (100 tx/s) | CMC, tout STRICT, tout STANDARD | Par rapport à tout STRICT : urgence −15 %, clinique −22 %, messages −51 %, génétique +34 % |
| **E4** transitions | rafales d'urgences ou de génétique, ajout de 2 validateurs puis retrait de 1 | 100 % de finalité dans toutes les phases |

**Comment lire E3 :**
- **Le gain :** le mode adaptatif ne paie le prix fort du BFT **que** pour ce qui le mérite.
- **Le compromis génétique (+34 %) :** la donnée génétique attend que son lot se remplisse, ou jusqu'à 150 ms. C'est le prix de la division du coût, et il est réglable.
- **Pourquoi pas tout STANDARD ?** Ce mode est plus rapide, mais il valide la génétique à la simple majorité : la garantie BFT exigée n'est pas respectée.

`rapport/figures/make_figures.py` relit les résultats et régénère les figures et les tableaux du rapport.

### Ce que prouvent tes 12 tests (`test_consent_and_access.py`)
- **Accès :**
  - un accès sans consentement est refusé **et** journalisé ;
  - avec consentement, l'accès et le déchiffrement fonctionnent ;
  - le nombre d'accès est limité ;
  - la finalité est limitée ;
  - un consentement expire ;
  - la révocation fonctionne ;
  - seul le patient peut consentir ;
  - la recherche génétique exige un consentement explicite.
- **Break-glass :**
  - il est accordé, notifié et audité ;
  - un abus est sanctionné ;
  - il est refusé sans justification.
- **Pseudonymes :** ils ne sont pas reliables, sauf avec la preuve du patient.

### À dire à l'oral (30 secondes)
> « Le patient garde le contrôle. Ses données FHIR sont chiffrées avant d'arriver sur le réseau, et seule leur empreinte est sur la chaîne. Il donne un consentement précis par finalité, durée et nombre d'accès, et son portefeuille ne libère la clé que si la chaîne atteste un accès valide. Tout est journalisé, même les refus. Côté mesures, quatre expériences reproductibles montrent que l'urgence reste rapide sous charge, et que la réputation neutralise un tiers de nœuds tricheurs. »

### Questions probables du jury
- **« Vos chiffres sont-ils fiables ? »**
  - La graine aléatoire est fixe, donc tout est reproductible en une commande.
  - D'une exécution à l'autre, les chiffres varient d'environ ±10 %.
  - La campagne finale utilisera 5 graines et donnera des écarts-types.
- **« Un médecin peut-il garder la clé après une révocation ? »**
  - S'il a déjà déchiffré le dossier, il a vu les données. Aucun système ne peut effacer la mémoire d'un médecin.
  - En revanche, il ne peut **plus obtenir de nouvelle clé**, et toute nouvelle tentative est refusée et journalisée.
- **« Le break-glass n'est-il pas une faille ? »**
  - C'est une exception contrôlée : justification obligatoire, audit critique, notification immédiate, revue a posteriori.
  - Deux abus font perdre le droit, et l'établissement est pénalisé.

### Phase finale (25 déc → 8 jan) : ce que tu as ajouté

**4.6 La preuve à divulgation nulle (ZKP) : `zkp.py` (diapositive 11)**
- Le besoin : un chercheur veut prouver à un portail de recherche qu'il détient un consentement valide, **sans révéler quel patient** ni quel dossier.
- Les briques :
  - **Preuve de Schnorr** : prouver qu'on connaît x tel que Y = gˣ, sans révéler x.
  - **Composition « OU » (Cramer-Damgård-Schoenmakers)** : prouver qu'on connaît le secret de **l'une** des clés Y₁…Yₙ, sans dire laquelle. C'est une preuve « en anneau ».
  - **Fiat-Shamir** : le défi est un hachage, donc la preuve n'a pas besoin d'aller-retour.
- Le déroulé :
  1. Le chercheur tire un secret x et donne Y = gˣ au patient, qui l'inscrit dans son consentement (`zk_pub`). `execution.py` vérifie que Y est bien dans le bon sous-groupe.
  2. L'**ensemble d'anonymat** = toutes les clés Y des consentements valides (non expirés, non révoqués, non épuisés) pour cette finalité, recalculé depuis la chaîne.
  3. Le portail (`AnonymousAccessVerifier`) envoie un **nonce à usage unique**.
  4. Le chercheur calcule la preuve en anneau liée au nonce ; le portail la vérifie, puis grille le nonce.
- Le portail apprend : « un consentement valide existe et le demandeur en est le destinataire ». Il n'apprend pas : le patient, le dossier, l'identifiant du consentement.
- Groupe : 2 048 bits, sous-groupe d'ordre 256 bits (type DSA). Coût (E8) : environ 11 ms par membre de l'anneau, soit 107 ms pour 10 consentements ; 64 octets par membre.

**4.7 Les attaques du domaine santé, expérience E7 (diapositive 20)**

| Attaque | Bloquées | Mécanisme |
|---|---|---|
| Rejeu d'une transaction finalisée | 20/20 | nonce déjà consommé (admission) |
| Double soumission | 20/20 | doublon déjà dans le mempool |
| Usurpation d'identité | 20/20 | clé publique ≠ celle de l'émetteur |
| Modification d'une transaction signée | 20/20 | signature Ed25519 invalide |
| Accès sans consentement répétés | 20/20 | refusés, journalisés, réputation de l'établissement en baisse (quarantaine) |
| Break-glass abusif répété | 2/4 | les 2 premiers passent (c'est voulu : urgence vitale), puis le droit est suspendu |
| ZKP rejouée / forgée / après révocation | 20/20 chacune | nonce unique, équation de vérification, anneau recalculé |
| Rejeu inséré dans un bloc par un proposeur | 3/3 | bloc rejeté par les honnêtes, proposeur mis en quarantaine |

Pendant toutes ces attaques : **0 violation de sûreté sur 52 blocs**.

**4.8 La campagne finale E1–E8 : `run_experiments.py`**
- Chaque configuration est répétée avec **5 graines** ; on publie moyenne ± écart-type. Commandes : `python experiments/run_experiments.py` (tout, environ 4 min), `--quick` (1 graine), `--only E6` (une seule expérience).
- Les figures et tableaux du rapport sont régénérés par `python rapport/figures/make_figures.py`.
- Chiffres clés : 370 TPS à 400 tx/s ; urgence à 139 ms même à 800 tx/s ; finalité 70,2 % → 99,6 % à 33 % de byzantins grâce à la réputation ; −52 % de messages face au tout-STRICT.

**Tes 11 nouveaux tests (`test_zkp_and_attacks.py`)** : paramètres du groupe (test de primalité), preuve anonyme, anneau de plusieurs consentements, preuve rejouée ou forgée, révocation, clé ZK invalide, rejeu à l'admission, doublon en attente, usurpation et falsification, rejeu injecté par un proposeur, abus de break-glass.

**À dire à l'oral (30 s, diapositives 11 et 20)** : « Un chercheur peut prouver qu'il a un consentement valide sans révéler quel patient : c'est une preuve de Schnorr en anneau, 107 millisecondes pour 10 consentements. Et toutes les attaques propres à la santé sont contenues : rejeu, usurpation, falsification, preuves frauduleuses ; après deux break-glass abusifs, le praticien perd son droit d'urgence. »

**Questions probables du jury**
- **« Pourquoi pas un zk-SNARK ? »** Un SNARK demande un circuit et souvent une cérémonie de mise en place. La preuve en anneau de Schnorr ne repose que sur le logarithme discret, se code en 200 lignes et suffit pour prouver une appartenance à un ensemble.
- **« Le coût grandit avec l'anneau : est-ce un problème ? »** Il est linéaire (11 ms par membre). Pour de très grands ensembles, on passerait à des accréditations anonymes ou à des preuves logarithmiques (perspective du rapport).
- **« Le portail peut-il relier deux preuves du même chercheur ? »** Non : chaque preuve est aléatoire et liée à un nonce différent.

---

## 5. Le parcours complet d'un dossier, de bout en bout

Ce parcours montre comment les parties des 4 membres s'enchaînent. Chaque membre doit pouvoir le raconter.

```
 Dr A (CHU-Rabat) envoie une analyse de glycémie (FHIR Observation)
   │
   ├─[M4] la passerelle FHIR chiffre la ressource (AES-GCM), dépose le chiffré hors chaîne → CID,
   │       scelle la clé pour le patient, prépare ADD_RECORD (CID + empreinte)
   ├─[M1] la transaction est signée (Ed25519) avec un nouveau nonce
   ├─[M2] détection : clinique, 2 acteurs → ρ = 0,45 → STANDARD
   ├─[M1] l'ordonnanceur la place dans le prochain bloc STANDARD
   ├─[M2] comité, puis proposeur tiré selon la réputation ; validation ; votes signés ; > 50 % du poids
   ├─[M1] bloc chaîné (prev_hash + Merkle) et ajouté à la chaîne
   ├─[M4] exécution : dossier enregistré, entrée RECORD_CREATED dans le journal
   └─[M2] réputations mises à jour (bons votes +, absences −)

 La patiente consent : Dr B, soins, 24 h, 2 accès     → [M4] règles  → STANDARD (ρ = 0,51)
 Dr B demande l'accès                                 → [M4] consentement valide → ACCORDÉ, fenêtre de 10 min
 Le portefeuille vérifie sur la chaîne puis re-scelle la clé pour Dr B → [M4] Dr B déchiffre
 Même logique côté contrats                           → [M3] grantConsent : +2 jetons MAT ; requestAccess : −1
```

---

## 6. Répartition de l'oral et du rapport

**À l'oral (environ 15 minutes) :**
Les diapositives sont présentées dans l'ordre. Chaque membre prend la parole pour sa partie :

| Diapositives | Membre | Contenu |
|---|---|---|
| 1 à 4 | Membre 1 | titre, problème, bilan des 5 semaines, architecture |
| 5 et 6 | Membre 2 | détection de contexte, trois politiques |
| 7 | Membre 1 | ordonnanceur |
| 8 | Membre 2 | réputation |
| 9 | Membre 4 | contrôle du patient, break-glass |
| 10 | Membre 3 | smart contracts |
| 11 | Membre 4 | preuve à divulgation nulle |
| 12 | Membre 1 | API REST et tableau de bord |
| 13 | Membre 3 | pont et coût en gas |
| 14 | Membre 4 | méthodologie |
| 15 | Membre 2 | résultat E2 (byzantins) |
| 16 et 17 | Membre 4 | résultats E3 et E1 |
| 18 et 19 | Membre 2 | sensibilité, attaque lente |
| 20 | Membre 4 | attaques santé |
| 21 | Membres 4, 1, 3 | démo (voir `docs/demo_finale.md`) |
| 22 | Membre 1 | équipe |
| 23 | Membre 3 | conclusion et questions |

Fichier : `presentation/MedChain_Soutenance.pptx` (23 diapositives, environ 20 minutes avec la démo). Les notes de l'orateur de chaque diapositive contiennent le texte à dire.

**Le rapport ([rapport/main.tex](rapport/main.tex)) :**

| Section | Membre |
|---|---|
| Introduction, État de l'art, Conclusion | tous (relecture croisée) |
| Modèle du système et de menace, Architecture, API REST et tableau de bord | Membre 1 |
| Consensus Médical Contextuel, Réputation, attaquant lent, sensibilité (E5, E6) | Membre 2 |
| Smart contracts, coût en gas, pont MedChain–EVM | Membre 3 |
| Données, vie privée et consentement ; preuve ZK ; Méthodologie ; Résultats ; Discussion | Membre 4 |

**Commandes à connaître (tout le monde) :**
```bash
cd node && python demo.py                          # démo des 11 scénarios
cd node && python -m pytest -q                     # 48 tests Python
cd node && python api.py                           # API + tableau de bord (port 8000)
cd contracts && npx hardhat test                   # 18 tests Solidity
cd contracts && npx hardhat node                   # nœud local pour le pont
cd node && python bridge_demo.py                   # pont MedChain → contrats
cd node && python experiments/run_experiments.py   # relance E1 à E8 (5 graines)
```

---

## 7. Glossaire

| Terme | Définition courte |
|---|---|
| **AES-256-GCM** | chiffrement symétrique qui détecte aussi toute modification |
| **BFT** | *Byzantine Fault Tolerance* : consensus qui résiste aux nœuds tricheurs |
| **Break-glass** | « briser la vitre » : accès d'urgence sans consentement préalable, mais audité |
| **CID** | identifiant de contenu = hash du fichier chiffré |
| **Comité** | validateurs qui votent sur un bloc donné |
| **ECIES / scellement** | chiffrer une clé pour un destinataire précis avec sa clé publique |
| **Ed25519** | algorithme de signature rapide sur courbe elliptique |
| **ERC-20 / ERC-721** | standards Ethereum : jetons interchangeables / jetons uniques (NFT) |
| **FHIR** | standard HL7 d'échange de données de santé (ressources JSON) |
| **Finalité (consensus)** | un bloc finalisé est définitivement accepté |
| **Finalité (RGPD)** | l'usage autorisé d'une donnée : soins, recherche… |
| **Indice de Jain** | mesure d'équité, de 1/n à 1 (1 = parfaitement équitable) |
| **Merkle (arbre de)** | résumé de toutes les transactions en un seul hash |
| **Nonce** | compteur à usage unique qui empêche le rejeu |
| **PBFT** | *Practical BFT* : consensus en phases *prepare* puis *commit* |
| **PoA** | *Proof of Authority* : seuls des acteurs connus (ici les établissements) valident |
| **Poisson (arrivées)** | arrivées aléatoires indépendantes, à un débit moyen fixé |
| **Quarantaine / probation** | exclusion temporaire d'un nœud / retour avec confiance limitée |
| **Quorum** | seuil de votes (ou de poids) nécessaire pour accepter un bloc |
| **Soulbound** | jeton lié à son propriétaire, non transférable |
| **Sûreté / vivacité** | « rien de mauvais n'arrive » (aucun bloc invalide) / « quelque chose de bon finit par arriver » (les blocs sont finalisés) |
| **TPS** | transactions finalisées par seconde |
| **ZKP** | preuve à divulgation nulle : prouver qu'on sait quelque chose sans le révéler |
