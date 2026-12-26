# Déroulé de la démonstration — soutenance du 8 janvier 2027

Durée visée : **6 minutes**. Une personne pilote le clavier, une autre commente.

## Avant la soutenance (la veille)

```bash
pip install -r node/requirements.txt
cd contracts && npm install && npx hardhat compile && cd ..
cd node && python -m pytest -q          # 48 passed (ou 47 + 1 ignoré sans nœud Hardhat)
```

Ouvrir trois terminaux à l'avance, déjà placés dans `node/`, `node/` et `contracts/`.
Fermer les notifications et agrandir la police du terminal (≥ 16 pt).

## 1. Démo de bout en bout — 2 min (Membre 4)

```bash
cd node
python demo.py
```

Points à commenter au fil de l'affichage :
1. Le dossier FHIR est chiffré côté client : seule son empreinte est on-chain.
2. Accès accordé avec consentement ; refusé pour la recherche (mauvaise finalité).
3. Après révocation, la clé n'est plus libérée.
4. Break-glass → bloc **URGENCE**, notifications au patient et au DPO.
5. Donnée génétique → bloc **STRICT** (2 phases, 2/3 du poids).
6. L'établissement malveillant est mis en **quarantaine**.
7. Falsification détectée on-chain et off-chain ; journal du patient.

## 2. Tableau de bord en direct — 2 min (Membre 1)

```bash
python api.py                 # puis ouvrir http://127.0.0.1:8000
```

1. Montrer les tuiles (blocs, finalité, latences) et la répartition des modes.
2. Bouton **Ajouter une observation (FHIR)** → nouveau bloc STANDARD ; **Ajouter une séquence génétique** → bloc STRICT.
3. **Consentement dr.b (soins)** puis **Accès dr.b (recherche)** → refusé ; **Break-glass (urgence)** → bloc URGENCE, entrée CRITIQUE dans le journal du patient.
4. **Charge : 50 transactions** (deux ou trois fois) → la réputation de l'établissement malveillant passe sous la ligne de 0,35 et l'étiquette « quarantaine » apparaît.

## 3. Pont vers les smart contracts — 1 min 30 (Membre 3)

```bash
# terminal contracts/
npx hardhat node
# terminal node/
python bridge_demo.py
```

À montrer : la colonne « cohérent » (17/17 décisions identiques), les 2 empreintes ERC-721 égales, le gas par opération.

## 4. Si le temps le permet — 30 s (Membre 2)

```bash
python -m pytest -q tests/test_consensus.py      # dont l'attaquant lent
```

## Plan B (si une commande échoue)

- Plus de réseau ou de Node.js : sauter l'étape 3 et montrer `node/experiments/results/bridge_report.md`.
- Le navigateur ne s'ouvre pas : montrer la capture `docs/img/dashboard.png` (diapositive « API REST et tableau de bord »).
- Port 8000 occupé : `python api.py --port 8010`.
- Une commande plante : rester calme, dire ce qu'elle aurait montré, et renvoyer à la diapositive de résultats correspondante.

## Répétition

- [ ] Répétition 1 complète, chronométrée (objectif : ≤ 6 min)
- [ ] Répétition 2 sur la machine de soutenance, avec le vidéoprojecteur
- [ ] Chaque membre sait relancer sa partie seul
