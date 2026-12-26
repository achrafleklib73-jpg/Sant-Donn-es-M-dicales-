"""Démonstration du pont MedChain -> contrats Solidity (web3.py).

    # terminal 1
    cd contracts && npx hardhat compile && npx hardhat node
    # terminal 2
    cd node && python bridge_demo.py

Le scénario est exécuté sur MedChain (consensus contextuel), puis chaque
opération finalisée est rejouée sur l'EVM. Le script vérifie que les deux
couches prennent les mêmes décisions d'accès et mesure le gas consommé.
Résultats : experiments/results/bridge_report.md et bridge_ops.csv.
"""
from __future__ import annotations

import csv
import sys
from collections import defaultdict
from pathlib import Path

from medchain.bridge import EthBridge
from medchain.core.transaction import TxType
from medchain.scenario import World

sys.stdout.reconfigure(encoding="utf-8")
OUT = Path(__file__).resolve().parent / "experiments" / "results"


def run_scenario(w: World) -> None:
    mc, now = w.mc, w.mc.now
    steps = [
        (w.patient, TxType.GRANT_CONSENT, {"consent_id": "c-1", "grantee": w.other.id, "record_ids": [w.record],
                                           "purpose": "CARE", "expires_at": now + 3600, "max_accesses": 2}),
        (w.other, TxType.ACCESS_REQUEST, {"record_id": w.record, "purpose": "CARE"}),          # accordé
        (w.other, TxType.ACCESS_REQUEST, {"record_id": w.record, "purpose": "RESEARCH"}),      # refusé : finalité
        (w.patient, TxType.GRANT_CONSENT, {"consent_id": "r-1", "grantee": w.researcher.id,
                                           "record_ids": [w.genetic], "purpose": "RESEARCH",
                                           "expires_at": now + 3600, "max_accesses": 1,
                                           "explicit_genetic": True}),
        (w.researcher, TxType.ACCESS_REQUEST, {"record_id": w.genetic, "purpose": "RESEARCH"}),  # accordé
        (w.researcher, TxType.ACCESS_REQUEST, {"record_id": w.genetic, "purpose": "RESEARCH"}),  # refusé : épuisé
        (w.other, TxType.ACCESS_REQUEST, {"record_id": w.record, "purpose": "CARE"}),          # accordé (2/2)
        (w.other, TxType.ACCESS_REQUEST, {"record_id": w.record, "purpose": "CARE"}),          # refusé : épuisé
        (w.patient, TxType.GRANT_CONSENT, {"consent_id": "c-2", "grantee": w.other.id, "record_ids": [w.record],
                                           "purpose": "CARE", "expires_at": now + 3600, "max_accesses": 3}),
        (w.patient, TxType.REVOKE_CONSENT, {"consent_id": "c-2"}),
        (w.other, TxType.ACCESS_REQUEST, {"record_id": w.record, "purpose": "CARE"}),          # refusé : révoqué
        (w.doc, TxType.BREAK_GLASS, {"bg_id": "bg-1", "record_id": w.record, "justification": "arrêt cardiaque"}),
        (mc.auditor, TxType.REVIEW_BREAK_GLASS, {"bg_id": "bg-1", "verdict": "JUSTIFIED"}),
        (w.doc, TxType.BREAK_GLASS, {"bg_id": "bg-2", "record_id": w.record, "justification": "curiosité"}),
        (mc.auditor, TxType.REVIEW_BREAK_GLASS, {"bg_id": "bg-2", "verdict": "ABUSIVE"}),
    ]
    for actor, tx_type, payload in steps:
        mc.submit_and_run(mc.tx(actor, tx_type, payload))


def main():
    bridge = EthBridge()
    if not bridge.connected():
        print("Nœud EVM injoignable sur http://127.0.0.1:8545 : lancez `npx hardhat node` dans contracts/.")
        sys.exit(1)
    print("1. Déploiement des 4 contrats sur le nœud local")
    for k, v in bridge.deploy().items():
        print(f"   {k:<14} {v}")

    print("\n2. Scénario exécuté sur MedChain (consensus contextuel)")
    w = World(n_validators=7, seed=8)
    run_scenario(w)
    print(f"   {w.mc.chain.height} blocs, {len(w.mc.state.receipts)} transactions finalisées")

    print("\n3. Relais vers l'EVM")
    ops = bridge.sync(w.mc)
    for o in ops:
        flag = "ok " if o.consistent else "ÉCART"
        print(f"   {o.tx_type:<19} -> {o.function:<17} gas {o.gas_used:>7}   MedChain={o.medchain_decision:<9}"
              f" EVM={o.evm_decision:<9} {flag}")

    print("\n4. Vérifications croisées")
    integrity = {rid: bridge.verify_record(w.mc, rid) for rid in bridge.token_of}
    consistent = sum(o.consistent for o in ops)
    print(f"   empreintes ERC-721 identiques à MedChain : {sum(integrity.values())}/{len(integrity)}")
    print(f"   décisions identiques MedChain / EVM      : {consistent}/{len(ops)}")
    print(f"   accès de {w.other.id} encore ouvert on-chain : {bridge.has_access(w.record, w.other.id)}")
    print(f"   jetons MAT restants pour {w.other.id}     : {bridge.token_balance(w.other.id)}")
    print(f"   entrées du journal d'audit on-chain       : {bridge.audit_count()}")
    bg_audit = [e for e in w.mc.state.audit_log if e["event"] == "BREAK_GLASS_REVIEW"]
    print(f"   revues de break-glass (MedChain)          : {[e['decision'] for e in bg_audit]}")

    # --- rapport ---------------------------------------------------------------------
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "bridge_ops.csv", "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f)
        wr.writerow(["medchain_tx", "type", "fonction", "gas", "decision_medchain", "decision_evm", "coherent"])
        for o in ops:
            wr.writerow([o.medchain_tx[:16], o.tx_type, o.function, o.gas_used, o.medchain_decision,
                         o.evm_decision, o.consistent])
    by_fn = defaultdict(list)
    for o in ops:
        by_fn[o.function].append(o.gas_used)
    lines = ["# Pont MedChain -> EVM : cohérence et coût\n",
             f"Scénario : {len(ops)} opérations relayées depuis {w.mc.chain.height} blocs MedChain "
             "(nœud Hardhat local, Solidity 0.8.28, optimiseur 200 runs).\n",
             f"- Décisions identiques MedChain / EVM : **{consistent}/{len(ops)}**",
             f"- Empreintes ERC-721 identiques : **{sum(integrity.values())}/{len(integrity)}**",
             f"- Entrées du journal d'audit on-chain : {bridge.audit_count()}\n",
             "| Fonction | Appels | Gas moyen | Gas min | Gas max |", "|---|---|---|---|---|"]
    for fn, g in sorted(by_fn.items()):
        lines.append(f"| {fn} | {len(g)} | {round(sum(g) / len(g))} | {min(g)} | {max(g)} |")
    (OUT / "bridge_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nRapport écrit dans {OUT / 'bridge_report.md'}")


if __name__ == "__main__":
    main()
