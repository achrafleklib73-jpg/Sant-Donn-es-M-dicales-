"""Scénarios métier santé : consentement, révocation, accès non autorisé, break-glass."""
import pytest

from medchain.core.transaction import TxType
from medchain.fhir import open_record
from medchain.identity import make_link_proof, patient_pseudonym, verify_link_proof


def consent(w, cid="c-1", grantee="dr.b", purpose="CARE", records=None, ttl=3600, n=2, **extra):
    return w.do(w.patient, TxType.GRANT_CONSENT, {
        "consent_id": cid, "grantee": grantee, "record_ids": records or [w.record], "purpose": purpose,
        "expires_at": w.mc.now + ttl, "max_accesses": n, **extra})


def access(w, actor, record=None, purpose="CARE"):
    return w.do(actor, TxType.ACCESS_REQUEST, {"record_id": record or w.record, "purpose": purpose})[1]


def test_acces_sans_consentement_refuse_et_journalise(world):
    assert access(world, world.other).detail == "DENIED"
    log = world.mc.state.audit_for_patient(world.patient.id)
    assert log[-1]["decision"] == "DENIED" and log[-1]["level"] == "WARNING"


def test_consentement_puis_acces_et_dechiffrement(world):
    assert consent(world)[1].ok
    assert access(world, world.other).detail == "GRANTED"
    sealed = world.wallet.release_key(world.record, world.other.identity, world.mc.state, world.mc.now)
    data = open_record(world.other, sealed, world.record, world.payload["cid"], world.mc.store)
    assert data["valueQuantity"]["value"] == 1.1


def test_nombre_acces_limite(world):
    consent(world, n=1)
    assert access(world, world.other).detail == "GRANTED"
    assert access(world, world.other).detail == "DENIED"


def test_finalite_limitee(world):
    consent(world, purpose="CARE")
    assert access(world, world.other, purpose="RESEARCH").detail == "DENIED"


def test_expiration(world):
    consent(world, ttl=10)
    world.mc.advance(11)
    assert access(world, world.other).detail == "DENIED"


def test_revocation(world):
    consent(world)
    assert access(world, world.other).detail == "GRANTED"
    assert world.do(world.patient, TxType.REVOKE_CONSENT, {"consent_id": "c-1"})[1].ok
    assert access(world, world.other).detail == "DENIED"
    with pytest.raises(PermissionError):
        world.wallet.release_key(world.record, world.other.identity, world.mc.state, world.mc.now)


def test_seul_le_patient_accorde_le_consentement(world):
    r = world.do(world.doc, TxType.GRANT_CONSENT, {
        "consent_id": "c-x", "grantee": "dr.b", "record_ids": [world.record], "purpose": "CARE",
        "expires_at": world.mc.now + 100})[1]
    assert not r.ok and "rôle" in r.detail


def test_recherche_genetique_exige_consentement_explicite(world):
    r = consent(world, grantee="chercheur", purpose="RESEARCH", records=[world.genetic])[1]
    assert not r.ok and "explicite" in r.detail
    r = consent(world, cid="c-2", grantee="chercheur", purpose="RESEARCH", records=[world.genetic],
                explicit_genetic=True)[1]
    assert r.ok
    r = consent(world, cid="c-3", grantee="dr.b", purpose="RESEARCH")[1]
    assert not r.ok and "chercheurs" in r.detail


def test_break_glass_accorde_notifie_et_audite(world):
    ctx, r = world.do(world.other, TxType.BREAK_GLASS, {
        "bg_id": "bg-1", "record_id": world.record, "justification": "arrêt cardiaque"})
    assert ctx.mode.value == "URGENCE" and r.ok
    targets = {n["to"] for n in world.mc.state.notifications}
    assert {world.patient.id, "CHU-Rabat", "Auditeur-DPO"} <= targets
    assert world.mc.state.has_access("dr.b", world.record, world.mc.now)
    assert world.mc.state.audit_log[-1]["level"] == "CRITICAL"


def test_break_glass_abusif_sanctionne(world):
    mc = world.mc
    for k in range(2):
        world.do(world.other, TxType.BREAK_GLASS, {"bg_id": f"bg-{k}", "record_id": world.record,
                                                   "justification": "curiosité"})
        before = mc.rep.nodes["CHU-Casablanca"].incidents
        r = world.do(mc.auditor, TxType.REVIEW_BREAK_GLASS, {"bg_id": f"bg-{k}", "verdict": "ABUSIVE"})[1]
        assert r.detail == "ABUSIVE"
        assert mc.rep.nodes["CHU-Casablanca"].incidents > before   # réputation de l'établissement
    r = world.do(world.other, TxType.BREAK_GLASS, {"bg_id": "bg-9", "record_id": world.record,
                                                   "justification": "urgence"})[1]
    assert not r.ok and "suspendu" in r.detail


def test_break_glass_sans_justification_refuse(world):
    r = world.do(world.other, TxType.BREAK_GLASS, {"bg_id": "bg-1", "record_id": world.record,
                                                   "justification": ""})[1]
    assert not r.ok


def test_pseudonymes_non_correlables_sauf_preuve_du_patient():
    a = patient_pseudonym("s", "CHU-Rabat")
    b = patient_pseudonym("s", "Labo-BioSante")
    assert a.id != b.id
    proof = make_link_proof(a, b)
    assert verify_link_proof(proof, a.identity.sign_pub, b.identity.sign_pub)
    intrus = patient_pseudonym("autre", "Labo-BioSante")
    assert not verify_link_proof(proof, a.identity.sign_pub, intrus.identity.sign_pub)
