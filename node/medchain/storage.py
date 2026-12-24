"""Couche stockage.

- OffChainStore : stockage adressé par contenu (simulation d'un IPFS privé /
  stockage hospitalier). Seules les données CHIFFRÉES y sont déposées ; la
  chaîne ne conserve que l'identifiant de contenu (CID = SHA-256 du chiffré).
- save_chain / load_chain : persistance JSON du registre.
"""
from __future__ import annotations

import json
from pathlib import Path

from .core.block import Block
from .core.chain import Blockchain
from .crypto import canonical, sha256_hex


class IntegrityError(Exception):
    pass


class OffChainStore:
    def __init__(self, directory: str | Path | None = None):
        self._mem: dict[str, dict] = {}
        self.dir = Path(directory) if directory else None
        if self.dir:
            self.dir.mkdir(parents=True, exist_ok=True)

    def put(self, encrypted_blob: dict) -> str:
        cid = sha256_hex(canonical(encrypted_blob))
        self._mem[cid] = encrypted_blob
        if self.dir:
            (self.dir / f"{cid}.json").write_text(json.dumps(encrypted_blob))
        return cid

    def get(self, cid: str) -> dict:
        blob = self._mem.get(cid)
        if blob is None and self.dir and (self.dir / f"{cid}.json").exists():
            blob = json.loads((self.dir / f"{cid}.json").read_text())
        if blob is None:
            raise KeyError(cid)
        if sha256_hex(canonical(blob)) != cid:   # détection de falsification off-chain
            raise IntegrityError(f"contenu off-chain altéré pour {cid[:12]}")
        return blob

    def tamper(self, cid: str) -> None:
        """Utilitaire de test : simule une modification malveillante du stockage."""
        blob = dict(self._mem[cid])
        blob["ct"] = ("00" if blob["ct"][:2] != "00" else "11") + blob["ct"][2:]
        self._mem[cid] = blob


def save_chain(chain: Blockchain, path: str | Path) -> None:
    Path(path).write_text(json.dumps([b.to_dict() for b in chain.blocks], indent=1))


def load_chain(path: str | Path) -> Blockchain:
    data = json.loads(Path(path).read_text())
    chain = Blockchain()
    chain.blocks = [Block.from_dict(d) for d in data]
    return chain
