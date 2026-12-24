"""Couche identité : patients (pseudonymes), praticiens, établissements, auditeurs.

Pseudonymat : un patient possède un secret maître. Pour chaque établissement
il dérive une identité différente (clés + pseudonyme), donc deux hôpitaux ne
peuvent pas corréler ses dossiers. La corrélation n'est possible que si le
patient la prouve lui-même (preuve de lien signée par les deux pseudonymes).
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .crypto import KeyPair, canonical, verify


class Role(str, Enum):
    PATIENT = "PATIENT"
    PRACTITIONER = "PRACTITIONER"
    ESTABLISHMENT = "ESTABLISHMENT"
    RESEARCHER = "RESEARCHER"
    AUDITOR = "AUDITOR"


@dataclass
class Identity:
    entity_id: str
    role: Role
    sign_pub: str
    enc_pub: str
    establishment: str | None = None   # rattachement (praticien -> établissement)
    active: bool = True


@dataclass
class Actor:
    """Acteur côté client : identité publique + clés privées."""
    identity: Identity
    keys: KeyPair
    nonce: int = 0

    @property
    def id(self) -> str:
        return self.identity.entity_id

    def next_nonce(self) -> int:
        self.nonce += 1
        return self.nonce


def make_actor(entity_id: str, role: Role, establishment: str | None = None,
               seed: str | None = None) -> Actor:
    kp = KeyPair.from_seed(seed or entity_id)
    return Actor(Identity(entity_id, role, kp.public_hex, kp.enc_public_hex, establishment), kp)


def patient_pseudonym(master_secret: str, domain: str) -> Actor:
    """Identité pseudonyme d'un patient pour un domaine (établissement) donné."""
    kp = KeyPair.from_seed(f"patient|{master_secret}|{domain}")
    pid = "pat-" + kp.public_hex[:16]
    return Actor(Identity(pid, Role.PATIENT, kp.public_hex, kp.enc_public_hex, domain), kp)


def make_link_proof(a: Actor, b: Actor) -> dict:
    """Corrélation contrôlée : le patient prouve que deux pseudonymes sont à lui."""
    msg = canonical({"link": sorted([a.id, b.id])})
    return {"a": a.id, "b": b.id, "sig_a": a.keys.sign(msg), "sig_b": b.keys.sign(msg)}


def verify_link_proof(proof: dict, pub_a: str, pub_b: str) -> bool:
    msg = canonical({"link": sorted([proof["a"], proof["b"]])})
    return verify(pub_a, proof["sig_a"], msg) and verify(pub_b, proof["sig_b"], msg)
