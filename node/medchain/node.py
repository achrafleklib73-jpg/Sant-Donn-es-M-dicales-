"""Nœuds validateurs (un par établissement de santé) et leurs comportements."""
from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum

from .core.block import Block
from .core.chain import Blockchain
from .core.transaction import Transaction
from .crypto import KeyPair, canonical, verify
from .execution import WorldState


class Behavior(str, Enum):
    HONEST = "HONEST"
    CRASH = "CRASH"            # crash-fault : ne répond plus
    BYZANTINE = "BYZANTINE"    # byzantine-fault : falsifie ses blocs et vote à l'inverse


@dataclass
class Vote:
    voter: str
    approve: bool
    signature: str


def vote_message(block_hash: str, approve: bool) -> bytes:
    return canonical({"block": block_hash, "approve": approve})


class ValidatorNode:
    def __init__(self, node_id: str, behavior: Behavior = Behavior.HONEST):
        self.id = node_id
        self.keys = KeyPair.from_seed(f"validator|{node_id}")
        self.behavior = behavior

    # --- proposition -----------------------------------------------------------
    def build_block(self, txs: list[Transaction], chain: Blockchain, mode: str, now: float) -> Block:
        if self.behavior == Behavior.BYZANTINE and txs:
            # falsification : modifie le contenu d'une transaction sans pouvoir la re-signer
            forged = replace(txs[0], payload={**txs[0].payload, "forged_by": self.id})
            txs = [forged, *txs[1:]]
        block = Block(chain.height + 1, chain.head.hash, now, mode, self.id, list(txs))
        block.proposer_sig = self.keys.sign(block.hash.encode())
        return block

    # --- validation objective -------------------------------------------------
    @staticmethod
    def validate(block: Block, chain: Blockchain, state: WorldState, proposer_pub: str) -> tuple[bool, str]:
        ok, reason = chain.check_link(block)
        if not ok:
            return False, reason
        if not verify(proposer_pub, block.proposer_sig, block.hash.encode()):
            return False, "signature du proposeur invalide"
        seen = set()
        for tx in block.transactions:
            key = (tx.sender, tx.nonce)
            if key in seen:
                return False, "transaction dupliquée dans le bloc"
            seen.add(key)
            ok, reason = state.precheck(tx)
            if not ok:
                return False, f"tx {tx.tx_id[:10]}: {reason}"
        return True, "ok"

    # --- vote ------------------------------------------------------------------------
    def vote(self, block: Block, objectively_valid: bool) -> Vote | None:
        if self.behavior == Behavior.CRASH:
            return None
        approve = objectively_valid if self.behavior == Behavior.HONEST else not objectively_valid
        return Vote(self.id, approve, self.keys.sign(vote_message(block.hash, approve)))
