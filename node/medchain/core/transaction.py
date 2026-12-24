"""Transactions signées de MedChain."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from ..crypto import KeyPair, canonical, sha256_hex, verify


class TxType(str, Enum):
    REGISTER_IDENTITY = "REGISTER_IDENTITY"    # inscription patient / praticien
    ADD_RECORD = "ADD_RECORD"                  # ajout d'un dossier (hash + réf. off-chain)
    GRANT_CONSENT = "GRANT_CONSENT"            # consentement (finalité, durée, destinataire)
    REVOKE_CONSENT = "REVOKE_CONSENT"          # révocation par le patient
    ACCESS_REQUEST = "ACCESS_REQUEST"          # demande d'accès (journalisée, accordée ou refusée)
    BREAK_GLASS = "BREAK_GLASS"                # accès d'urgence vitale
    REVIEW_BREAK_GLASS = "REVIEW_BREAK_GLASS"  # audit a posteriori d'un break-glass


@dataclass
class Transaction:
    tx_type: TxType
    sender: str
    payload: dict
    timestamp: float
    nonce: int
    sender_pub: str = ""
    signature: str = ""

    def body(self) -> dict:
        return {
            "type": self.tx_type.value,
            "sender": self.sender,
            "pub": self.sender_pub,
            "payload": self.payload,
            "ts": self.timestamp,
            "nonce": self.nonce,
        }

    @property
    def tx_id(self) -> str:
        # Recalculé à chaque appel : toute modification du contenu change l'identifiant.
        return sha256_hex(canonical(self.body()))

    def sign(self, kp: KeyPair) -> "Transaction":
        self.sender_pub = kp.public_hex
        self.signature = kp.sign(canonical(self.body()))
        return self

    def verify_signature(self) -> bool:
        return bool(self.signature) and verify(self.sender_pub, self.signature, canonical(self.body()))

    @classmethod
    def create(cls, tx_type: TxType, sender: str, payload: dict, kp: KeyPair,
               timestamp: float, nonce: int) -> "Transaction":
        return cls(tx_type, sender, payload, timestamp, nonce).sign(kp)

    def to_dict(self) -> dict:
        d = self.body()
        d["sig"] = self.signature
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Transaction":
        return cls(TxType(d["type"]), d["sender"], d["payload"], d["ts"], d["nonce"], d["pub"], d["sig"])
