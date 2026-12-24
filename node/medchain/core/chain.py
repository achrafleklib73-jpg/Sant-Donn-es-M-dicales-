"""Registre chaîné (append-only) et vérification d'intégrité."""
from __future__ import annotations

from .block import Block

GENESIS_PREV = "0" * 64


class ChainError(Exception):
    pass


class Blockchain:
    def __init__(self, genesis_time: float = 0.0):
        self.blocks: list[Block] = [Block(0, GENESIS_PREV, genesis_time, "GENESIS", "genesis", [])]

    @property
    def head(self) -> Block:
        return self.blocks[-1]

    @property
    def height(self) -> int:
        return self.head.height

    def check_link(self, block: Block) -> tuple[bool, str]:
        """Contrôles structurels indépendants de l'état applicatif."""
        if block.height != self.head.height + 1:
            return False, f"hauteur invalide {block.height}"
        if block.prev_hash != self.head.hash:
            return False, "prev_hash ne correspond pas à la tête de chaîne"
        if block.timestamp < self.head.timestamp:
            return False, "horodatage antérieur au bloc précédent"
        if block.merkle != block.compute_merkle():
            return False, "racine de Merkle incohérente"
        return True, "ok"

    def append(self, block: Block) -> None:
        ok, reason = self.check_link(block)
        if not ok:
            raise ChainError(reason)
        self.blocks.append(block)

    def verify_integrity(self) -> tuple[bool, int | None]:
        """Rejoue toute la chaîne : retourne (ok, hauteur du premier bloc corrompu)."""
        for prev, blk in zip(self.blocks, self.blocks[1:]):
            if blk.prev_hash != prev.hash or blk.merkle != blk.compute_merkle():
                return False, blk.height
            if any(not tx.verify_signature() for tx in blk.transactions):
                return False, blk.height
        return True, None

    def find_tx(self, tx_id: str):
        for blk in self.blocks:
            for tx in blk.transactions:
                if tx.tx_id == tx_id:
                    return blk, tx
        return None, None

    def __len__(self) -> int:
        return len(self.blocks)
