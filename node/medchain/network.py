"""Couche réseau (simulée).

Le prototype simule un réseau P2P en mémoire : chaque message a une latence
aléatoire reproductible (graine fixe). On compte les messages et les octets
pour estimer le coût de communication de chaque mode de consensus.
L'interface (broadcast / collect) est isolée pour pouvoir être remplacée
plus tard par un vrai transport (sockets / libp2p) sans toucher au consensus.
"""
from __future__ import annotations

import random


class SimNetwork:
    def __init__(self, seed: int = 42, base_ms: float = 20.0, jitter_ms: float = 15.0):
        self.rng = random.Random(seed)
        self.base_ms = base_ms
        self.jitter_ms = jitter_ms
        self.messages = 0
        self.bytes = 0

    def delay(self) -> float:
        return self.base_ms + self.rng.random() * self.jitter_ms

    def broadcast(self, n_receivers: int, size_bytes: int) -> float:
        """Un émetteur -> n destinataires. Retourne la latence (ms) du plus lent."""
        self.messages += n_receivers
        self.bytes += n_receivers * size_bytes
        return max((self.delay() for _ in range(n_receivers)), default=0.0)

    def all_to_all(self, n: int, size_bytes: int) -> float:
        """Phase de type PBFT : chaque nœud diffuse à tous les autres."""
        self.messages += n * (n - 1)
        self.bytes += n * (n - 1) * size_bytes
        return max((self.delay() for _ in range(n)), default=0.0)

    def reset_counters(self) -> None:
        self.messages = 0
        self.bytes = 0
