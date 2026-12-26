"""ZKP de détention de consentement et scénarios d'attaque du domaine santé."""
import random

import pytest

from medchain.context import Mode
from medchain.core.transaction import Transaction, TxType
from medchain.identity import make_actor, Role
from medchain.simulation import AdmissionError
from medchain.zkp import (G, P, Q, AnonymousAccessVerifier, ConsentCredential, prove_for, prove_membership,
                          verify_membership)


def _is_probable_prime(n: int, rounds: int = 20) -> bool:
    if n < 2 or n % 2 == 0:
        return n == 2
    d, r = n - 1, 0
    while d % 2 == 0:
        d, r = d // 2, r + 1
    rng = random.Random(0)
    for _ in range(rounds):
        x = pow(rng.randrange(2, n - 1), d, n)
        if x in (1, n - 1):
            continue
        for _ in range(r - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False
    return True


# --------------------------------------------------------------------------- ZKP
def test_parametres_du_groupe():
    assert P.bit_length() == 2048 and Q.bit_length() == 256
    assert _is_probable_prime(P) and _is_probable_prime(Q)
    assert (P - 1) % Q == 0 and pow(G, Q, P) == 1 and G != 1


def research_consent(w, cred, cid="r-1"):
    return w.do(w.patient, TxType.GRANT_CONSENT, {
        "consent_id": cid, "grantee": w.researcher.id, "record_ids": [w.record], "purpose": "RESEARCH",
        "expires_at": w.mc.now + 3600, "max_accesses": 5, "zk_pub": cred.public_hex})[1]


def test_preuve_anonyme_de_consentement(world):
    cred = ConsentCredential.generate()
    assert research_consent(world, cred).ok
    portal = AnonymousAccessVerifier()
    nonce = portal.challenge()
    proof = prove_for(cred, portal, nonce, "RESEARCH", world.mc.state, world.mc.now)
    ok, reason = portal.verify(proof, nonce, "RESEARCH", world.mc.state, world.mc.now)
    assert ok, reason
    # la preuve ne contient ni patient, ni dossier, ni identifiant de consentement
    text = str(proof)
    assert world.patient.id not in text and world.record not in text and "r-1" not in text


def test_preuve_anonymat_parmi_plusieurs_consentements():
    creds = [ConsentCredential.generate() for _ in range(6)]
    ring = [c.public for c in creds]
    proofs = [prove_membership(c, ring, b"ctx") for c in creds]
    assert all(verify_membership(p, ring, b"ctx") for p in proofs)
    assert not verify_membership(proofs[0], ring, b"autre-contexte")
    assert not verify_membership(proofs[0], ring[:-1], b"ctx")


def test_preuve_rejouee_ou_forgee_refusee(world):
    cred = ConsentCredential.generate()
    research_consent(world, cred)
    portal = AnonymousAccessVerifier()
    n1 = portal.challenge()
    proof = prove_for(cred, portal, n1, "RESEARCH", world.mc.state, world.mc.now)
    assert portal.verify(proof, n1, "RESEARCH", world.mc.state, world.mc.now)[0]
    assert not portal.verify(proof, n1, "RESEARCH", world.mc.state, world.mc.now)[0]   # rejeu du défi
    n2 = portal.challenge()
    assert not portal.verify(proof, n2, "RESEARCH", world.mc.state, world.mc.now)[0]   # preuve liée à n1
    intrus = ConsentCredential.generate()
    with pytest.raises(ValueError):
        prove_for(intrus, portal, portal.challenge(), "RESEARCH", world.mc.state, world.mc.now)
    n3 = portal.challenge()
    fake = {"c": [format(random.randrange(Q), "x")], "s": [format(random.randrange(Q), "x")]}
    assert not portal.verify(fake, n3, "RESEARCH", world.mc.state, world.mc.now)[0]


def test_revocation_retire_le_consentement_de_l_anneau(world):
    cred = ConsentCredential.generate()
    research_consent(world, cred)
    world.do(world.patient, TxType.REVOKE_CONSENT, {"consent_id": "r-1"})
    portal = AnonymousAccessVerifier()
    with pytest.raises(ValueError):
        prove_for(cred, portal, portal.challenge(), "RESEARCH", world.mc.state, world.mc.now)


def test_cle_zk_invalide_refusee(world):
    bad = ConsentCredential(1, P - 1)          # élément d'ordre 2 : hors du sous-groupe
    assert not research_consent(world, bad).ok


# ------------------------------------------------------------------- attaques
def test_rejeu_d_une_transaction_finalisee_refuse_a_l_admission(world):
    mc = world.mc
    tx = mc.tx(world.doc, TxType.ACCESS_REQUEST, {"record_id": world.record, "purpose": "CARE"})
    mc.submit_and_run(tx)
    with pytest.raises(AdmissionError, match="rejeu"):
        mc.submit(tx)
    assert mc.admission_rejects[-1]["reason"].startswith("rejeu")


def test_doublon_en_attente_refuse(world):
    mc = world.mc
    tx = mc.tx(world.doc, TxType.ACCESS_REQUEST, {"record_id": world.record, "purpose": "CARE"})
    mc.submit(tx)
    with pytest.raises(AdmissionError, match="rejeu"):
        mc.submit(tx)
    mc.run()
    assert mc.state.receipts[tx.tx_id].ok


def test_usurpation_d_identite_et_falsification_refusees(world):
    mc = world.mc
    pirate = make_actor("pirate", Role.PRACTITIONER, "CHU-Rabat")
    usurp = Transaction.create(TxType.ACCESS_REQUEST, world.doc.id, {"record_id": world.record, "purpose": "CARE"},
                               pirate.keys, mc.now, 999)
    with pytest.raises(AdmissionError, match="usurpation"):
        mc.submit(usurp)
    tx = mc.tx(world.doc, TxType.ACCESS_REQUEST, {"record_id": world.record, "purpose": "CARE"})
    tx.payload["purpose"] = "INSURANCE"       # modification après signature
    with pytest.raises(AdmissionError, match="signature"):
        mc.submit(tx)


def test_rejeu_injecte_par_un_proposeur_rejete_et_sanctionne(world):
    mc = world.mc
    tx = mc.tx(world.doc, TxType.ACCESS_REQUEST, {"record_id": world.record, "purpose": "CARE"})
    mc.submit_and_run(tx)
    height = mc.chain.height
    res = mc.engine.run_round(Mode.STANDARD, [tx], mc.now)       # contourne le mempool
    assert not res.finalized and not res.block_valid and "rejeu" in res.reason
    assert mc.chain.height == height
    assert ("invalid_proposal" in [e for _, e in mc.rep.nodes[res.proposer].history])
    assert mc.rep.is_jailed(res.proposer)


def test_abus_de_break_glass_suspend_le_droit_et_penalise_l_etablissement(world):
    mc = world.mc
    before = mc.rep.nodes["CHU-Rabat"].incidents
    for k in (1, 2):
        _, r = world.do(world.doc, TxType.BREAK_GLASS, {"bg_id": f"abus-{k}", "record_id": world.record,
                                                         "justification": "curiosité"})
        assert r.ok
        _, r = world.do(mc.auditor, TxType.REVIEW_BREAK_GLASS, {"bg_id": f"abus-{k}", "verdict": "ABUSIVE"})
        assert r.detail == "ABUSIVE"
    _, r = world.do(world.doc, TxType.BREAK_GLASS, {"bg_id": "abus-3", "record_id": world.record,
                                                     "justification": "encore"})
    assert not r.ok and "suspendu" in r.detail
    assert mc.rep.nodes["CHU-Rabat"].incidents > before
    assert ("CHU-Rabat", "abusive_break_glass") not in mc.state.reputation_events   # déjà appliqué
    assert [e for _, e in mc.rep.nodes["CHU-Rabat"].history].count("abusive_break_glass") == 2
