"""Couche données : passerelle FHIR simulée + portefeuille patient.

Flux (chiffrement côté client, déchiffrement conditionnel) :
  1. un praticien envoie une ressource FHIR à la passerelle ;
  2. la passerelle la chiffre (AES-256-GCM) avec une clé fraîche, dépose le
     chiffré off-chain, scelle la clé pour le PATIENT uniquement, puis
     prépare la transaction ADD_RECORD (CID + hash, jamais les données) ;
  3. le portefeuille patient garde la clé ; il ne la re-scelle pour un
     demandeur que si la chaîne atteste un accès valide (consentement ou
     break-glass) -> déchiffrement conditionnel.
"""
from __future__ import annotations

import itertools
import json

from .crypto import canonical, decrypt, encrypt, new_data_key, seal_for, sha256_hex
from .identity import Actor, Identity
from .execution import WorldState
from .storage import OffChainStore

RESOURCE_TO_DATA_TYPE = {
    "Patient": "ADMINISTRATIVE",
    "Coverage": "ADMINISTRATIVE",
    "Observation": "CLINICAL",
    "Condition": "CLINICAL",
    "DiagnosticReport": "CLINICAL",
    "ImagingStudy": "IMAGING",
    "MolecularSequence": "GENETIC",
    "ResearchSubject": "RESEARCH_ANON",
}

_counter = itertools.count(1)


def observation(patient_ref: str, code: str, display: str, value: float, unit: str) -> dict:
    return {
        "resourceType": "Observation", "status": "final", "subject": {"reference": patient_ref},
        "code": {"coding": [{"system": "http://loinc.org", "code": code, "display": display}]},
        "valueQuantity": {"value": value, "unit": unit},
    }


def molecular_sequence(patient_ref: str, gene: str, variant: str) -> dict:
    return {"resourceType": "MolecularSequence", "patient": {"reference": patient_ref},
            "type": "dna", "variant": [{"gene": gene, "observedAllele": variant}]}


def imaging_study(patient_ref: str, modality: str, description: str) -> dict:
    return {"resourceType": "ImagingStudy", "subject": {"reference": patient_ref},
            "modality": [{"code": modality}], "description": description}


class FhirGateway:
    def __init__(self, store: OffChainStore):
        self.store = store

    def ingest(self, resource: dict, patient: Identity) -> tuple[dict, dict]:
        """Retourne (payload ADD_RECORD, clé scellée pour le patient)."""
        rtype = resource["resourceType"]
        if rtype not in RESOURCE_TO_DATA_TYPE:
            raise ValueError(f"ressource FHIR non supportée : {rtype}")
        record_id = f"rec-{next(_counter):05d}-{rtype.lower()}"
        key = new_data_key()
        blob = encrypt(key, canonical(resource), aad=record_id.encode())
        cid = self.store.put(blob)
        payload = {
            "record_id": record_id, "patient": patient.entity_id,
            "data_type": RESOURCE_TO_DATA_TYPE[rtype], "cid": cid,
            "data_hash": sha256_hex(canonical(blob)),
        }
        return payload, seal_for(patient.enc_pub, key)


class PatientWallet:
    """Portefeuille côté patient : seul détenteur des clés de ses dossiers."""

    def __init__(self, actor: Actor):
        self.actor = actor
        self.keys: dict[str, bytes] = {}

    def receive_key(self, record_id: str, sealed: dict) -> None:
        self.keys[record_id] = self.actor.keys.open_sealed(sealed)

    def release_key(self, record_id: str, requester: Identity, state: WorldState, now: float) -> dict:
        if not state.has_access(requester.entity_id, record_id, now):
            raise PermissionError(f"aucun accès valide on-chain pour {requester.entity_id} sur {record_id}")
        return seal_for(requester.enc_pub, self.keys[record_id])


def open_record(requester: Actor, sealed_key: dict, record_id: str, cid: str, store: OffChainStore) -> dict:
    key = requester.keys.open_sealed(sealed_key)
    return json.loads(decrypt(key, store.get(cid), aad=record_id.encode()))
