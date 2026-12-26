"""Scénario de référence réutilisé par les tests et les expériences.

Réseau + 2 praticiens + 1 chercheur + 1 patient pseudonyme + 1 dossier
clinique + 1 dossier génétique, et un générateur de charge mixte.
"""
from __future__ import annotations

import itertools
import random

from .core.transaction import TxType
from .fhir import FhirGateway, PatientWallet, molecular_sequence, observation
from .identity import Role, make_actor, patient_pseudonym
from .simulation import MedChain


class World:
    def __init__(self, **kw):
        self.mc = MedChain(**kw)
        mc = self.mc
        est = mc.actors["CHU-Rabat"]
        self.doc = make_actor("dr.a", Role.PRACTITIONER, "CHU-Rabat")
        self.other = make_actor("dr.b", Role.PRACTITIONER, "CHU-Casablanca")
        self.researcher = make_actor("chercheur", Role.RESEARCHER, "CHU-Rabat")
        for e, a in [(est, self.doc), (mc.actors["CHU-Casablanca"], self.other), (est, self.researcher)]:
            i = a.identity
            mc.submit(mc.tx(e, TxType.REGISTER_IDENTITY, {
                "entity_id": i.entity_id, "role": i.role.value, "sign_pub": i.sign_pub,
                "enc_pub": i.enc_pub, "establishment": i.establishment}))
        self.patient = patient_pseudonym("secret", "CHU-Rabat")
        i = self.patient.identity
        mc.submit(mc.tx(self.patient, TxType.REGISTER_IDENTITY, {
            "entity_id": i.entity_id, "role": "PATIENT", "sign_pub": i.sign_pub, "enc_pub": i.enc_pub}))
        mc.run()
        self.gw = FhirGateway(mc.store)
        self.wallet = PatientWallet(self.patient)
        self.record, self.payload = self.add(observation(f"Patient/{self.patient.id}", "2339-0", "Glucose", 1.1, "g/L"))
        self.genetic, _ = self.add(molecular_sequence(f"Patient/{self.patient.id}", "BRCA2", "c.5946delT"))
        self._bg = itertools.count(1)
        self._consent = itertools.count(1)

    def add(self, resource):
        payload, sealed = self.gw.ingest(resource, self.patient.identity)
        self.wallet.receive_key(payload["record_id"], sealed)
        _, r = self.mc.submit_and_run(self.mc.tx(self.doc, TxType.ADD_RECORD, payload))
        if not r.ok:
            raise RuntimeError(r.detail)
        return payload["record_id"], payload

    def do(self, actor, tx_type, payload):
        return self.mc.submit_and_run(self.mc.tx(actor, tx_type, payload))

    # --- générateur de charge ---------------------------------------------------
    def make_tx(self, kind: str):
        mc, p = self.mc, self.patient.identity
        if kind == "clinical":
            pl, _ = self.gw.ingest(observation(f"Patient/{p.entity_id}", "8867-4", "FC", 72, "bpm"), p)
            return mc.tx(self.doc, TxType.ADD_RECORD, pl)
        if kind == "genetic":
            pl, _ = self.gw.ingest(molecular_sequence(f"Patient/{p.entity_id}", "TP53", "c.215C>G"), p)
            return mc.tx(self.doc, TxType.ADD_RECORD, pl)
        if kind == "administrative":
            # couverture sociale : donnée administrative (risque 0,15)
            res = {"resourceType": "Coverage", "status": "active",
                   "beneficiary": {"reference": f"Patient/{p.entity_id}"}, "payor": [{"display": "CNSS"}]}
            pl, _ = self.gw.ingest(res, p)
            return mc.tx(self.doc, TxType.ADD_RECORD, pl)
        if kind == "consent":
            # consentement de soins sur le dossier clinique (risque 0,51)
            return mc.tx(self.patient, TxType.GRANT_CONSENT, {
                "consent_id": f"wc-{next(self._consent)}", "grantee": self.other.id,
                "record_ids": [self.record], "purpose": "CARE", "expires_at": mc.now + 3600,
                "max_accesses": 1})
        if kind == "emergency":
            return mc.tx(self.other, TxType.BREAK_GLASS, {
                "bg_id": f"bg-{next(self._bg)}", "record_id": self.record, "justification": "urgence vitale"})
        raise ValueError(kind)

    def workload(self, n: int, mix=(("clinical", 0.80), ("genetic", 0.15), ("emergency", 0.05)), seed=0):
        rng = random.Random(seed)
        kinds, weights = zip(*mix)
        return [rng.choices(kinds, weights)[0] for _ in range(n)]
