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
    zkp.py                 preuve à divulgation nulle (Schnorr en anneau)  (application)
    bridge.py              pont web3.py vers les smart contracts
    simulation.py          assemblage, ordonnanceur, contrôle d'admission
    scenario.py            scénario de référence + générateur de charge
  demo.py                  démonstration de bout en bout (11 scénarios)
  api.py                   API REST (simulation HL7/FHIR) + tableau de bord
  dashboard/index.html     tableau de bord web
  bridge_demo.py           démonstration du pont MedChain → EVM
  tests/                   48 tests pytest
  experiments/             campagne E1–E8 (5 graines) → results/
contracts/                 Smart contracts (Solidity + Hardhat)
  contracts/               MedicalRecordNFT (ERC-721), ConsentToken (ERC-20),
                           ConsentManager, AccessAuditLog
  test/                    18 tests Hardhat
  scripts/deploy.js
  gas-report.txt           rapport de gas (REPORT_GAS=1)
docs/architecture.md       diagrammes de composants, séquences, déploiement
docs/demo_finale.md        déroulé de la démonstration de soutenance
rapport/main.tex, main.pdf rapport final (LaTeX)
presentation/              MedChain_Soutenance.pptx (soutenance finale),
                           MedChain_Avancement.pptx (point du 25/12)
PLANNING.md                répartition des tâches (4 personnes) et calendrier
AVANCEMENT.md              point d'avancement du 25/12 et bilan final
CONTRIBUTIONS.md           guide de l'équipe : travail de chaque membre expliqué (notions, code, tests, oral, questions)
CONTRIBUTIONS.pdf          même guide en PDF (régénérer : python docs/build_guide_pdf.py)
```

## Installation

```bash
# Python ≥ 3.11
pip install -r node/requirements.txt      # web3 n'est utile que pour le pont

# Node.js ≥ 18
cd contracts && npm install
```

## Commandes

```bash
cd node
python demo.py                          # démo des scénarios santé
python -m pytest -q                     # 48 tests de la blockchain
python api.py                           # API + tableau de bord : http://127.0.0.1:8000
python experiments/run_experiments.py   # E1–E8, 5 graines → experiments/results/RESULTS.md
python experiments/run_experiments.py --quick          # 1 graine, ~1 min
python ../rapport/figures/make_figures.py              # figures et tableaux du rapport

cd contracts
npx hardhat test                        # tests des smart contracts
REPORT_GAS=1 npx hardhat test           # avec coût en gas
npx hardhat run scripts/deploy.js       # déploiement local

# Pont MedChain → contrats (deux terminaux)
npx hardhat node                        # terminal 1, dans contracts/
python bridge_demo.py                   # terminal 2, dans node/

# Rapport (LaTeX)
cd rapport && tectonic main.tex         # ou pdflatex + bibtex
```
