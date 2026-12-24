# MedChain : blockchain médicale à Consensus Médical Contextuel

Projet de fin de module, **Projet 2 : Santé et données médicales**.

## Structure

```
node/                      Blockchain légère (Python)
  medchain/
    core/                  transactions, blocs, Merkle, chaîne          (stockage)
    storage.py             stockage off-chain chiffré + persistance      (stockage)
    network.py             réseau P2P simulé                             (réseau)
    node.py                nœuds validateurs (honnête / crash / byzantin)
    context.py             détection du contexte clinique                (consensus)
    consensus/             politiques + moteur du CMC                    (consensus)
    reputation.py          réputation multi-critères, quarantaine        (consensus)
    execution.py           consentement, break-glass, journal d'audit   (exécution)
    identity.py            rôles, pseudonymes patients                   (application)
    fhir.py                passerelle FHIR, portefeuille patient         (application)
    simulation.py          assemblage + ordonnanceur contextuel
    scenario.py            scénario de référence + générateur de charge
  demo.py                  démonstration de bout en bout
  tests/                   28 tests pytest
  experiments/             campagne d'expérimentation → results/
contracts/                 Smart contracts (Solidity + Hardhat)
  contracts/               MedicalRecordNFT (ERC-721), ConsentToken (ERC-20),
                           ConsentManager, AccessAuditLog
  test/                    18 tests Hardhat
  scripts/deploy.js
docs/architecture.md       diagrammes de composants, séquences, déploiement
PLANNING.md                répartition des tâches (4 personnes) et calendrier
AVANCEMENT.md              point d'avancement du 25/12
CONTRIBUTIONS.md           guide de l'équipe : travail de chaque membre expliqué (notions, code, tests, oral, questions)
CONTRIBUTIONS.pdf          même guide en PDF (régénérer : python docs/build_guide_pdf.py)
```

## Installation

```bash
# Python ≥ 3.11
pip install -r node/requirements.txt

# Node.js ≥ 18
cd contracts && npm install
```

## Commandes

```bash
cd node
python demo.py                          # démo des scénarios santé
python -m pytest -q                     # tests de la blockchain
python experiments/run_experiments.py   # E1–E4 → experiments/results/RESULTS.md

cd contracts
npx hardhat test                        # tests des smart contracts
REPORT_GAS=1 npx hardhat test           # avec coût en gas
npx hardhat run scripts/deploy.js       # déploiement local
```
