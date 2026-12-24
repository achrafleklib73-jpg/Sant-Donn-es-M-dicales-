"""Primitives cryptographiques de MedChain.

- Signatures Ed25519 (transactions, votes, blocs)
- Chiffrement symétrique AES-256-GCM (données cliniques chiffrées côté client)
- Scellement asymétrique X25519 + HKDF + AES-GCM (envoi d'une clé de données
  à un destinataire autorisé : déchiffrement conditionnel sous consentement)
"""
from __future__ import annotations

import hashlib
import json
import os

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.asymmetric.x25519 import (
    X25519PrivateKey,
    X25519PublicKey,
)
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

_RAW = serialization.Encoding.Raw
_RAW_PUB = serialization.PublicFormat.Raw


def canonical(obj) -> bytes:
    """Sérialisation JSON déterministe (clé de voûte des hachages et signatures)."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class KeyPair:
    """Identité cryptographique : une clé de signature + une clé de chiffrement."""

    def __init__(self, sign_key: Ed25519PrivateKey, enc_key: X25519PrivateKey):
        self._sign = sign_key
        self._enc = enc_key
        self.public_hex = sign_key.public_key().public_bytes(_RAW, _RAW_PUB).hex()
        self.enc_public_hex = enc_key.public_key().public_bytes(_RAW, _RAW_PUB).hex()

    @classmethod
    def generate(cls) -> "KeyPair":
        return cls(Ed25519PrivateKey.generate(), X25519PrivateKey.generate())

    @classmethod
    def from_seed(cls, seed: bytes | str) -> "KeyPair":
        """Clés déterministes (expériences reproductibles, pseudonymes patients)."""
        if isinstance(seed, str):
            seed = seed.encode()
        s1 = hashlib.sha256(b"sign|" + seed).digest()
        s2 = hashlib.sha256(b"enc|" + seed).digest()
        return cls(Ed25519PrivateKey.from_private_bytes(s1), X25519PrivateKey.from_private_bytes(s2))

    def sign(self, data: bytes) -> str:
        return self._sign.sign(data).hex()

    def open_sealed(self, blob: dict) -> bytes:
        return open_sealed(self._enc, blob)


def verify(public_hex: str, signature_hex: str, data: bytes) -> bool:
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_hex)).verify(
            bytes.fromhex(signature_hex), data
        )
        return True
    except (InvalidSignature, ValueError):
        return False


# --- Chiffrement symétrique (données cliniques) -----------------------------

def new_data_key() -> bytes:
    return AESGCM.generate_key(bit_length=256)


def encrypt(key: bytes, plaintext: bytes, aad: bytes = b"") -> dict:
    nonce = os.urandom(12)
    ct = AESGCM(key).encrypt(nonce, plaintext, aad)
    return {"nonce": nonce.hex(), "ct": ct.hex()}


def decrypt(key: bytes, blob: dict, aad: bytes = b"") -> bytes:
    return AESGCM(key).decrypt(bytes.fromhex(blob["nonce"]), bytes.fromhex(blob["ct"]), aad)


# --- Scellement pour un destinataire (ECIES simplifié) ----------------------

def _derive(shared: bytes) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b"medchain-seal").derive(shared)


def seal_for(recipient_enc_pub_hex: str, data: bytes) -> dict:
    eph = X25519PrivateKey.generate()
    peer = X25519PublicKey.from_public_bytes(bytes.fromhex(recipient_enc_pub_hex))
    key = _derive(eph.exchange(peer))
    blob = encrypt(key, data)
    blob["eph"] = eph.public_key().public_bytes(_RAW, _RAW_PUB).hex()
    return blob


def open_sealed(enc_private: X25519PrivateKey, blob: dict) -> bytes:
    peer = X25519PublicKey.from_public_bytes(bytes.fromhex(blob["eph"]))
    key = _derive(enc_private.exchange(peer))
    return decrypt(key, blob)


__all__ = [
    "KeyPair", "canonical", "sha256_hex", "verify", "new_data_key", "encrypt",
    "decrypt", "seal_for", "open_sealed", "InvalidTag",
]
