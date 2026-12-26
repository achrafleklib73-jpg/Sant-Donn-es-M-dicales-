"""ZKP simplifié : « je détiens un consentement valide » sans révéler lequel.

Principe (preuve de Schnorr en anneau, composition OU de Cramer-Damgård-Schoenmakers,
rendue non interactive par Fiat-Shamir) :

  1. Avant le consentement, le destinataire (chercheur, praticien) tire un secret x
     et donne au patient la clé publique Y = g^x. Le patient inscrit Y dans sa
     transaction GRANT_CONSENT (champ `zk_pub`) : Y est donc attesté on-chain.
  2. L'ensemble d'anonymat est la liste des Y de TOUS les consentements valides
     (non révoqués, non expirés) pour une finalité donnée. Chacun peut la
     recalculer depuis l'état de la chaîne.
  3. Un vérificateur (portail de données de recherche, assureur, etc.) envoie un
     défi frais. Le demandeur prouve qu'il connaît le x de L'UN des Y de l'anneau,
     sans dire lequel : le vérificateur apprend « il existe un consentement valide
     pour cette finalité et il en est le destinataire », mais pas le patient ni le dossier.

Propriétés :
  - complétude : un détenteur honnête est toujours accepté ;
  - robustesse : sans aucun x de l'anneau, il faudrait résoudre un logarithme discret ;
  - divulgation nulle : la preuve est simulable, elle ne révèle pas l'indice ;
  - anti-rejeu : la preuve est liée au défi (nonce à usage unique) ;
  - révocation immédiate : un consentement révoqué sort de l'anneau, et une
    preuve construite sur l'ancien anneau n'est plus vérifiable.

Groupe : sous-groupe d'ordre premier q (256 bits) d'un groupe multiplicatif modulo
un premier p de 2048 bits (paramètres de type DSA). Prototype pédagogique : pas de protection contre
les canaux auxiliaires, et le nombre d'accès n'est pas décrémenté par une preuve anonyme.
"""
from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass

# Groupe de Schnorr 2048/256 bits (type DSA, FIPS 186-4) : p premier de 2048 bits,
# q premier de 256 bits divisant p - 1, g d'ordre q. Paramètres générés une fois
# avec la bibliothèque `cryptography` ; les tests revérifient primalité et ordre.
P = int(
    "a2a35f47ad10a694245123d11acaf1566006051a0a1afbba7dcafa9c8053d0c7267886fdfedbfdbfcf7120d5e8620f41"
    "f9cb4a610f3153da19ff218bf4a637c87b9f7c3d607e1f5276d3869a38969efae33fbd4bd0dba5c58db20a72cbe8bf84"
    "e882ed50fecac8da62e8ef833c52f2dd74cc53095dfea39aa50b4bd5a125d6d102b14e173f191401bb792f9cd9744581"
    "37ffa6997fb25ba1edb65e16e6a05271dc909ef4905778ec2342955b32bcff68ee7046280fad27c345d1b8ce01086a80"
    "48c02ae1f7208121631873e30958109b7dbce105fcf80013d7e8689393b0de100e84ba70e2959c644f06cc8e25879761"
    "53ef781cf62d164d234e0dc9156d8d7d", 16)
Q = int("a3ab81d974cbd85b10ada16c9ac79b42ba2b758894af8f4e4c95b1964eb26bd5", 16)
G = int(
    "6c0f759c5ef07e3d0f9b389d0ba1a02fde3fed17ee010111f563cfc5430b6559fc3cddd4a6440203da8b505b9a9a3665"
    "0be0bce20faaa27c1f5f523d1a61493bfee0e622c14e1bba6982478762dae461404631b35c0116eaf945c816720427ee"
    "b6a6e051856a1da886305297e62bc609ca279e9dbad056fdb905397c58c59a4c0021bd31717a2da96f75bc7676648c0b"
    "1b64c233f6f73d36639621266aaf8cff1b923456319cc64fb1b172e18d4b110433439468eaba756503b1e7083e108ebd"
    "bc8ecdee1f38c69fc57810ee5f3ab33eac964f5cd9c55b0fd80680dd3b6e235d9102e2af5b63476df192aea085351a17"
    "29661c1c85805f94a41281c603632368", 16)


def _h(*parts) -> int:
    """Hachage Fiat-Shamir vers Z_q (séparation de domaine incluse)."""
    h = hashlib.sha256(b"medchain-zk-consent-v1")
    for part in parts:
        b = part if isinstance(part, bytes) else str(part).encode()
        h.update(len(b).to_bytes(4, "big") + b)
    return int.from_bytes(h.digest(), "big") % Q


def is_group_element(y: int) -> bool:
    """Y doit appartenir au sous-groupe d'ordre q (évite les clés piégées)."""
    return 1 < y < P - 1 and pow(y, Q, P) == 1


@dataclass
class ConsentCredential:
    """Secret du destinataire d'un consentement (reste chez lui, jamais on-chain)."""
    secret: int
    public: int

    @classmethod
    def generate(cls) -> "ConsentCredential":
        x = secrets.randbelow(Q - 1) + 1
        return cls(x, pow(G, x, P))

    @property
    def public_hex(self) -> str:
        return format(self.public, "x")


def prove_membership(cred: ConsentCredential, ring: list[int], context: bytes) -> dict:
    """Preuve « je connais le logarithme discret de l'un des éléments de l'anneau »."""
    if cred.public not in ring:
        raise ValueError("la clé du demandeur n'est pas dans l'ensemble d'anonymat")
    k = ring.index(cred.public)
    n = len(ring)
    c = [0] * n
    s = [0] * n
    t = [0] * n
    for i in range(n):
        if i == k:
            continue
        c[i] = secrets.randbelow(Q)
        s[i] = secrets.randbelow(Q)
        t[i] = (pow(G, s[i], P) * pow(ring[i], c[i], P)) % P   # branche simulée
    r = secrets.randbelow(Q - 1) + 1
    t[k] = pow(G, r, P)                                          # branche réelle
    challenge = _h(context, *ring, *t)
    c[k] = (challenge - sum(c[i] for i in range(n) if i != k)) % Q
    s[k] = (r - c[k] * cred.secret) % Q
    return {"c": [format(v, "x") for v in c], "s": [format(v, "x") for v in s]}


def verify_membership(proof: dict, ring: list[int], context: bytes) -> bool:
    try:
        c = [int(v, 16) for v in proof["c"]]
        s = [int(v, 16) for v in proof["s"]]
    except (KeyError, TypeError, ValueError):
        return False
    if not ring or len(c) != len(ring) or len(s) != len(ring):
        return False
    if any(not 0 <= v < Q for v in c + s):
        return False
    t = [(pow(G, si, P) * pow(yi, ci, P)) % P for yi, ci, si in zip(ring, c, s)]
    return sum(c) % Q == _h(context, *ring, *t)


# --- intégration MedChain ------------------------------------------------------

def anonymity_set(state, purpose: str, now: float) -> list[int]:
    """Clés publiques des consentements valides pour la finalité (ordre canonique)."""
    keys = []
    for cid in sorted(state.consents):
        c = state.consents[cid]
        if (c.get("zk_pub") and c["purpose"] == purpose and not c["revoked"] and now <= c["expires_at"]
                and c["used"] < c["max_accesses"]):
            keys.append(int(c["zk_pub"], 16))
    return keys


class AnonymousAccessVerifier:
    """Vérificateur côté portail : défis à usage unique (anti-rejeu)."""

    def __init__(self, name: str = "portail-recherche"):
        self.name = name
        self._open: set[str] = set()
        self.log: list[dict] = []

    def challenge(self) -> str:
        nonce = secrets.token_hex(16)
        self._open.add(nonce)
        return nonce

    @staticmethod
    def context(verifier: str, nonce: str, purpose: str) -> bytes:
        return f"{verifier}|{nonce}|{purpose}".encode()

    def verify(self, proof: dict, nonce: str, purpose: str, state, now: float) -> tuple[bool, str]:
        if nonce not in self._open:
            ok, reason = False, "défi inconnu ou déjà utilisé (rejeu)"
        else:
            self._open.discard(nonce)
            ring = anonymity_set(state, purpose, now)
            if not ring:
                ok, reason = False, "aucun consentement valide pour cette finalité"
            elif verify_membership(proof, ring, self.context(self.name, nonce, purpose)):
                ok, reason = True, f"preuve valide (anonymat parmi {len(ring)} consentement(s))"
            else:
                ok, reason = False, "preuve invalide"
        self.log.append({"ts": now, "purpose": purpose, "ok": ok, "reason": reason})
        return ok, reason


def prove_for(cred: ConsentCredential, verifier: AnonymousAccessVerifier, nonce: str, purpose: str,
              state, now: float) -> dict:
    """Côté demandeur : recalcule l'anneau depuis la chaîne puis prouve."""
    ring = anonymity_set(state, purpose, now)
    return prove_membership(cred, ring, verifier.context(verifier.name, nonce, purpose))


__all__ = [
    "ConsentCredential", "prove_membership", "verify_membership", "anonymity_set",
    "AnonymousAccessVerifier", "prove_for", "is_group_element", "P", "Q", "G",
]
