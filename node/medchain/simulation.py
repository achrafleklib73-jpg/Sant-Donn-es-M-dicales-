"""Façade MedChain : assemble réseau, consensus, exécution, stockage.

Utilisée par la démo, les tests et les scripts d'expérimentation.
"""
from __future__ import annotations

import random
from collections import deque

from .consensus import ContextualConsensus, RoundResult, jain_fairness
from .context import MODE_PRIORITY, Context, Mode, detect
from .core.chain import Blockchain
from .core.transaction import Transaction, TxType
from .identity import Actor, Identity, Role, make_actor
from .execution import WorldState
from .network import SimNetwork
from .node import Behavior, ValidatorNode
from .reputation import ReputationEngine
from .storage import OffChainStore


class AdmissionError(Exception):
    """Transaction refusée à l'entrée du mempool (signature, rejeu, usurpation, doublon)."""

ESTABLISHMENTS = [
    "CHU-Rabat", "CHU-Casablanca", "Labo-BioSante", "CHU-Fes", "CHU-Marrakech", "Clinique-Atlas",
    "Labo-GenoMed", "CHU-Oujda", "Clinique-Agdal", "CHR-Tanger", "CHR-Agadir", "Hopital-Cheikh-Zaid",
]


def establishment_names(n: int) -> list[str]:
    return [ESTABLISHMENTS[i] if i < len(ESTABLISHMENTS) else f"Etablissement-{i + 1}" for i in range(n)]


class MedChain:
    def __init__(self, n_validators: int = 7, byzantine: int = 0, crash: int = 0,
                 use_reputation: bool = True, adaptive: bool = True, fixed_mode: Mode | None = None,
                 block_size: int = 50, seed: int = 42, slow_byzantine: int = 0, cheat_every: int = 10,
                 flaky: int = 0, flaky_drop: float = 0.3):
        self.adaptive = adaptive
        self.fixed_mode = fixed_mode
        self.block_size = block_size
        self.rng = random.Random(seed)
        names = establishment_names(n_validators)
        shuffled = self.rng.sample(names, len(names))
        groups = [(Behavior.BYZANTINE, byzantine), (Behavior.CRASH, crash),
                  (Behavior.SLOW_BYZANTINE, slow_byzantine), (Behavior.FLAKY, flaky)]
        assigned: dict[str, Behavior] = {}
        start = 0
        for behavior, count in groups:
            for name in shuffled[start:start + count]:
                assigned[name] = behavior
            start += count

        self.nodes: dict[str, ValidatorNode] = {}
        for name in names:
            self.nodes[name] = ValidatorNode(name, assigned.get(name, Behavior.HONEST), cheat_every=cheat_every,
                                             drop_rate=flaky_drop, seed=seed)

        self.state = WorldState()
        self.chain = Blockchain()
        self.store = OffChainStore()
        self.net = SimNetwork(seed)
        self.rep = ReputationEngine(names, enabled=use_reputation)
        self.engine = ContextualConsensus(self.nodes, self.rep, self.net, self.chain, self.state)

        # identités de genèse : établissements (clés = clés du nœud) + autorité d'audit
        self.actors: dict[str, Actor] = {}
        for name, node in self.nodes.items():
            ident = Identity(name, Role.ESTABLISHMENT, node.keys.public_hex, node.keys.enc_public_hex, name)
            self.actors[name] = Actor(ident, node.keys)
            self.state.register_genesis(ident)
        self.auditor = make_actor("Auditeur-DPO", Role.AUDITOR)
        self.actors[self.auditor.id] = self.auditor
        self.state.register_genesis(self.auditor.identity)

        self.mempool: dict[Mode, deque] = {m: deque() for m in Mode}
        self.clock_ms = 0.0
        self.results: list[RoundResult] = []
        self.submitted_at: dict[str, float] = {}
        self.lane: dict[str, Mode] = {}
        self.finalized_at: dict[str, float] = {}
        self.pending_keys: set[tuple[str, int]] = set()      # (émetteur, nonce) déjà dans le mempool
        self.admission_rejects: list[dict] = []

    # ------------------------------------------------------------------ outils
    @property
    def now(self) -> float:
        """Horloge simulée en secondes."""
        return self.clock_ms / 1000

    def advance(self, seconds: float) -> None:
        self.clock_ms += seconds * 1000

    def tx(self, actor: Actor, tx_type: TxType, payload: dict) -> Transaction:
        return Transaction.create(tx_type, actor.id, payload, actor.keys, self.now, actor.next_nonce())

    def admit(self, tx: Transaction) -> tuple[bool, str]:
        """Contrôle d'admission au mempool : mêmes contrôles objectifs que les validateurs.

        Une transaction rejouée, mal signée ou usurpée n'entre jamais dans le
        mempool : un proposeur honnête ne peut donc pas l'inclure par erreur
        (il serait sinon sanctionné pour bloc invalide).
        """
        ok, reason = self.state.precheck(tx)
        if ok and (tx.sender, tx.nonce) in self.pending_keys:
            ok, reason = False, "rejeu (transaction déjà en attente)"
        return ok, reason

    def submit(self, tx: Transaction) -> Context:
        ok, reason = self.admit(tx)
        if not ok:
            self.admission_rejects.append({"tx": tx.tx_id, "sender": tx.sender, "reason": reason,
                                           "ts": self.now})
            raise AdmissionError(reason)
        self.pending_keys.add((tx.sender, tx.nonce))
        ctx = detect(tx, self.state)
        mode = ctx.mode if self.adaptive else (self.fixed_mode or Mode.STRICT)
        self.mempool[mode].append(tx)
        self.lane[tx.tx_id] = mode
        self.submitted_at[tx.tx_id] = self.clock_ms
        return ctx

    def pending(self) -> int:
        return sum(len(q) for q in self.mempool.values())

    # ------------------------------------------------------------- exécution
    def _plan(self) -> tuple[Mode, list[Transaction]] | None:
        """Ordonnanceur contextuel : choisit le prochain bloc à produire.

        Les urgences ne font jamais la queue : elles passent dans le bloc suivant.
          - réseau calme : bloc URGENCE dédié (comité restreint des plus
            fiables, 1 phase) -> latence minimale ;
          - sous charge : placées EN TÊTE du prochain bloc (STANDARD ou STRICT,
            garanties au moins équivalentes) pour ne pas multiplier les tours.
        Les données sensibles (STRICT) sont regroupées en lots : un bloc STRICT
        part dès que le lot est suffisant ou que la plus ancienne a attendu
        STRICT_MAX_WAIT_MS (amortit le coût O(n²) du BFT) ; il est complété par
        des transactions STANDARD (qui obtiennent alors une garantie supérieure).
        """
        urg, strict, std = (self.mempool[m] for m in MODE_PRIORITY)
        bs = self.block_size

        def take(q, k):
            return [q.popleft() for _ in range(min(k, len(q)))]

        strict_due = False
        if strict:
            waited = self.clock_ms - self.submitted_at.get(strict[0].tx_id, self.clock_ms)
            strict_due = not std or len(strict) >= bs // 2 or waited >= self.STRICT_MAX_WAIT_MS
        head = take(urg, bs)                      # urgences toujours en tête
        if head and not strict and not std:
            return Mode.URGENCE, head
        if strict_due:
            txs = head + take(strict, bs - len(head))
            return Mode.STRICT, txs + take(std, bs - len(txs))
        if head or std:
            return Mode.STANDARD, head + take(std, bs - len(head))
        return None

    STRICT_MAX_WAIT_MS = 150

    def step(self) -> list[RoundResult]:
        """Produit un bloc (un tour de consensus) choisi par l'ordonnanceur contextuel."""
        plan = self._plan()
        if plan is None:
            return []
        mode, txs = plan
        res = self.engine.run_round(mode, txs, self.now)
        self.clock_ms += res.latency_ms
        if res.finalized:
            for tx in txs:
                self.finalized_at[tx.tx_id] = self.clock_ms
                self.pending_keys.discard((tx.sender, tx.nonce))
        else:
            for tx in reversed(txs):   # les transactions originales retournent en tête de leur file
                self.mempool[self.lane[tx.tx_id]].appendleft(tx)
        self.results.append(res)
        return [res]

    def run(self, max_rounds: int = 10_000) -> list[RoundResult]:
        out = []
        rounds = 0
        while self.pending() and rounds < max_rounds:
            out.extend(self.step())
            rounds += 1
        return out

    def submit_and_run(self, tx: Transaction):
        ctx = self.submit(tx)
        self.run()
        return ctx, self.state.receipts.get(tx.tx_id)

    # --------------------------------------------- dynamique des validateurs
    def add_validator(self, name: str, behavior: Behavior = Behavior.HONEST) -> None:
        node = ValidatorNode(name, behavior)
        self.nodes[name] = node
        self.rep.add_node(name)
        ident = Identity(name, Role.ESTABLISHMENT, node.keys.public_hex, node.keys.enc_public_hex, name)
        self.actors[name] = Actor(ident, node.keys)
        self.state.register_genesis(ident)   # admission par gouvernance (simplifiée)

    def remove_validator(self, name: str) -> None:
        self.nodes.pop(name, None)

    # ---------------------------------------------------------------- métriques
    def metrics(self) -> dict:
        fin = [r for r in self.results if r.finalized]
        n_tx = sum(r.n_txs for r in fin)
        lat = [self.finalized_at[t] - self.submitted_at[t] for t in self.finalized_at]
        honest = [n for n, node in self.nodes.items() if node.behavior == Behavior.HONEST]
        modes = {m.value: sum(1 for r in fin if r.mode == m.value) for m in Mode}
        return {
            "rounds": len(self.results),
            "blocks": len(fin),
            "tx_finalized": n_tx,
            "tx_pending": self.pending(),
            "sim_time_s": round(self.clock_ms / 1000, 3),
            "tps": round(n_tx / (self.clock_ms / 1000), 1) if self.clock_ms else 0.0,
            "avg_latency_ms": round(sum(lat) / len(lat), 1) if lat else None,
            "finality_rate": round(len(fin) / len(self.results), 3) if self.results else None,
            "safety_violations": sum(r.safety_violation for r in self.results),
            "messages": self.net.messages,
            "fairness_jain": round(jain_fairness([self.engine.proposals.get(n, 0) for n in honest]), 3),
            "jailed": [j["node"] for j in self.rep.jail_log],
            "blocks_by_mode": modes,
            "admission_rejects": len(self.admission_rejects),
        }
