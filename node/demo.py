"""Démonstration de bout en bout de MedChain (point d'avancement).

    python demo.py

Scénarios : inscription, dossier chiffré, consentement, accès accordé,
révocation, accès refusé, urgence vitale (break-glass), données génétiques
(mode STRICT), établissement malveillant (quarantaine), falsification détectée.
"""
from __future__ import annotations

import sys

from medchain.context import Mode
from medchain.core.transaction import TxType
from medchain.fhir import FhirGateway, PatientWallet, molecular_sequence, observation, open_record
from medchain.identity import make_actor, make_link_proof, patient_pseudonym, verify_link_proof, Role
from medchain.node import Behavior
from medchain.simulation import MedChain

sys.stdout.reconfigure(encoding="utf-8")


def title(t):
    print(f"\n{'=' * 78}\n  {t}\n{'=' * 78}")


def show(ctx, receipt):
    mode = ctx.mode.value if hasattr(ctx, "mode") else ctx
    print(f"   -> mode={mode:<8} risque={ctx.risk:.2f} règle={ctx.rule}  |  "
          f"reçu: {'OK' if receipt.ok else 'ÉCHEC'} - {receipt.detail} (bloc #{receipt.height})")


def main():
    title("1. Réseau : 7 établissements validateurs (dont 1 malveillant)")
    mc = MedChain(n_validators=7, byzantine=1, seed=7)
    for n, node in mc.nodes.items():
        print(f"   {n:<16} {node.behavior.value:<10} réputation={mc.rep.score(n):.2f}")
    rabat = mc.actors["CHU-Rabat"]
    labo = mc.actors["Labo-BioSante"]

    title("2. Identités : praticiens inscrits par leur établissement, patient pseudonyme")
    dr_amine = make_actor("dr.amine", Role.PRACTITIONER, "CHU-Rabat")
    dr_sara = make_actor("dr.sara", Role.PRACTITIONER, "Labo-BioSante")
    urgentiste = make_actor("dr.urgence", Role.PRACTITIONER, "CHU-Rabat")
    for est, pr in [(rabat, dr_amine), (labo, dr_sara), (rabat, urgentiste)]:
        i = pr.identity
        ctx, r = mc.submit_and_run(mc.tx(est, TxType.REGISTER_IDENTITY, {
            "entity_id": i.entity_id, "role": i.role.value, "sign_pub": i.sign_pub,
            "enc_pub": i.enc_pub, "establishment": i.establishment}))
        print(f"   {i.entity_id:<11}", end="")
        show(ctx, r)

    patient = patient_pseudonym("secret-maitre-de-fatima", "CHU-Rabat")
    patient_labo = patient_pseudonym("secret-maitre-de-fatima", "Labo-BioSante")
    i = patient.identity
    ctx, r = mc.submit_and_run(mc.tx(patient, TxType.REGISTER_IDENTITY, {
        "entity_id": i.entity_id, "role": "PATIENT", "sign_pub": i.sign_pub, "enc_pub": i.enc_pub}))
    print(f"   patient pseudonyme {patient.id} (≠ {patient_labo.id} au labo : non corrélables)")
    proof = make_link_proof(patient, patient_labo)
    print(f"   corrélation contrôlée par le patient : preuve valide = "
          f"{verify_link_proof(proof, patient.identity.sign_pub, patient_labo.identity.sign_pub)}")

    title("3. Dossier clinique FHIR chiffré côté client, seul le hash va on-chain")
    gw = FhirGateway(mc.store)
    wallet = PatientWallet(patient)
    obs = observation(f"Patient/{patient.id}", "2339-0", "Glucose", 1.32, "g/L")
    payload, sealed = gw.ingest(obs, patient.identity)
    wallet.receive_key(payload["record_id"], sealed)
    ctx, r = mc.submit_and_run(mc.tx(dr_amine, TxType.ADD_RECORD, payload))
    rec_id = payload["record_id"]
    print(f"   {rec_id}  cid={payload['cid'][:16]}…", end="")
    show(ctx, r)

    title("4. Consentement granulaire : dr.sara, finalité SOINS, 24 h, 2 accès")
    consent = {"consent_id": "c-1", "grantee": "dr.sara", "record_ids": [rec_id], "purpose": "CARE",
               "expires_at": mc.now + 86400, "max_accesses": 2}
    show(*mc.submit_and_run(mc.tx(patient, TxType.GRANT_CONSENT, consent)))

    title("5. Accès accordé -> déchiffrement conditionnel")
    show(*mc.submit_and_run(mc.tx(dr_sara, TxType.ACCESS_REQUEST, {"record_id": rec_id, "purpose": "CARE"})))
    key_for_sara = wallet.release_key(rec_id, dr_sara.identity, mc.state, mc.now)
    data = open_record(dr_sara, key_for_sara, rec_id, payload["cid"], mc.store)
    print(f"   dr.sara lit : {data['code']['coding'][0]['display']} = {data['valueQuantity']['value']} "
          f"{data['valueQuantity']['unit']}")
    print("   accès pour RECHERCHE (finalité non consentie) :", end="")
    show(*mc.submit_and_run(mc.tx(dr_sara, TxType.ACCESS_REQUEST, {"record_id": rec_id, "purpose": "RESEARCH"})))

    title("6. Révocation du consentement -> accès refusé + clé non libérée")
    show(*mc.submit_and_run(mc.tx(patient, TxType.REVOKE_CONSENT, {"consent_id": "c-1"})))
    show(*mc.submit_and_run(mc.tx(dr_sara, TxType.ACCESS_REQUEST, {"record_id": rec_id, "purpose": "CARE"})))
    try:
        wallet.release_key(rec_id, dr_sara.identity, mc.state, mc.now)
    except PermissionError as e:
        print(f"   portefeuille patient : {e}")

    title("7. Urgence vitale : break-glass (mode URGENCE) + audit a posteriori")
    ctx, r = mc.submit_and_run(mc.tx(urgentiste, TxType.BREAK_GLASS, {
        "bg_id": "bg-1", "record_id": rec_id, "justification": "patiente inconsciente, admission SAU"}))
    show(ctx, r)
    last = mc.results[-1]
    print(f"   comité URGENCE = {last.committee} | latence {last.latency_ms:.0f} ms")
    print(f"   notifications envoyées à : {[n['to'] for n in mc.state.notifications if n['bg_id'] == 'bg-1']}")
    show(*mc.submit_and_run(mc.tx(mc.auditor, TxType.REVIEW_BREAK_GLASS, {"bg_id": "bg-1", "verdict": "JUSTIFIED"})))

    title("8. Données génétiques -> mode STRICT (BFT 2 phases, 2/3 + 2f+1)")
    seq = molecular_sequence(f"Patient/{patient.id}", "BRCA1", "c.68_69delAG")
    payload_g, sealed_g = gw.ingest(seq, patient.identity)
    wallet.receive_key(payload_g["record_id"], sealed_g)
    show(*mc.submit_and_run(mc.tx(dr_amine, TxType.ADD_RECORD, payload_g)))
    last = mc.results[-1]
    print(f"   comité STRICT = {len(last.committee)} nœuds, {last.messages} messages, latence {last.latency_ms:.0f} ms")

    title("9. Établissement malveillant : falsifie les blocs -> détecté et mis en quarantaine")
    byz = [n for n, node in mc.nodes.items() if node.behavior == Behavior.BYZANTINE][0]
    for k in range(25):   # trafic ordinaire
        o = observation(f"Patient/{patient.id}", "8867-4", "Fréquence cardiaque", 70 + k, "bpm")
        pl, sk = gw.ingest(o, patient.identity)
        wallet.receive_key(pl["record_id"], sk)
        mc.submit(mc.tx(dr_amine, TxType.ADD_RECORD, pl))
        mc.step()
    mc.run()
    faults = [e for _, e in mc.rep.nodes[byz].history]
    print(f"   {byz} : votes frauduleux signés = {faults.count('wrong_vote')}, "
          f"blocs falsifiés proposés = {faults.count('invalid_proposal')}, "
          f"blocs invalides finalisés = {sum(r.safety_violation for r in mc.results)}")
    for j in mc.rep.jail_log:
        print(f"   QUARANTAINE {j['node']} au tour {j['round']} (cause={j['cause']}, score={j['score']:.2f}, "
              f"détecté {j['detection_rounds']} tour(s) après sa 1re faute)")
    print(f"   blocs finalisés malgré le nœud malveillant : {sum(r.finalized for r in mc.results)}"
          f"/{len(mc.results)}")
    print("   réputations :", {n: round(s, 2) for n, s in mc.rep.snapshot().items()})

    title("10. Intégrité : falsification d'une transaction déjà inscrite")
    print("   vérification avant :", mc.chain.verify_integrity())
    blk = mc.chain.blocks[5]
    blk.transactions[0].payload["purpose"] = "INSURANCE"   # attaque sur le registre stocké
    print("   vérification après :", mc.chain.verify_integrity(), "-> bloc corrompu détecté")
    blk.transactions[0].payload["purpose"] = "CARE"
    mc.store.tamper(payload["cid"])
    try:
        mc.store.get(payload["cid"])
    except Exception as e:
        print(f"   stockage off-chain : {e}")

    title("11. Journal d'accès consultable par le patient")
    for e in mc.state.audit_for_patient(patient.id)[:12]:
        print(f"   bloc {e['height']:>3} {e['event']:<18} {e['actor']:<11} {e['decision'] or '':<10} "
              f"{e['purpose'] or '':<9} {e['level']}")

    title("Métriques de la session")
    for k, v in mc.metrics().items():
        print(f"   {k:<18} {v}")


if __name__ == "__main__":
    main()
