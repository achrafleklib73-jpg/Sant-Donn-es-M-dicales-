"""Blocs et arbre de Merkle."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..crypto import canonical, sha256_hex
from .transaction import Transaction


def merkle_root(tx_ids: list[str]) -> str:
    if not tx_ids:
        return sha256_hex(b"")
    level = list(tx_ids)
    while len(level) > 1:
        if len(level) % 2:
            level.append(level[-1])
        level = [sha256_hex((level[i] + level[i + 1]).encode()) for i in range(0, len(level), 2)]
    return level[0]


@dataclass
class Block:
    height: int
    prev_hash: str
    timestamp: float
    mode: str                      # mode de consensus utilisé (URGENCE / STANDARD / STRICT)
    proposer: str
    transactions: list[Transaction]
    merkle: str = ""
    proposer_sig: str = ""
    votes: dict[str, str] = field(default_factory=dict)   # validateur -> signature du hash du bloc

    def __post_init__(self):
        if not self.merkle:
            self.merkle = self.compute_merkle()

    def compute_merkle(self) -> str:
        return merkle_root([tx.tx_id for tx in self.transactions])

    def header(self) -> dict:
        return {
            "height": self.height,
            "prev": self.prev_hash,
            "ts": self.timestamp,
            "mode": self.mode,
            "proposer": self.proposer,
            "merkle": self.merkle,
        }

    @property
    def hash(self) -> str:
        return sha256_hex(canonical(self.header()))

    def to_dict(self) -> dict:
        return {
            **self.header(),
            "hash": self.hash,
            "proposer_sig": self.proposer_sig,
            "votes": self.votes,
            "txs": [tx.to_dict() for tx in self.transactions],
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Block":
        return cls(
            height=d["height"], prev_hash=d["prev"], timestamp=d["ts"], mode=d["mode"],
            proposer=d["proposer"], transactions=[Transaction.from_dict(t) for t in d["txs"]],
            merkle=d["merkle"], proposer_sig=d["proposer_sig"], votes=d["votes"],
        )
