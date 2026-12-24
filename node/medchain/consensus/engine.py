"""Moteur du Consensus Médical Contextuel (CMC).

Un tour de consensus :
  1. sélection du comité selon la politique du mode (réputation, quarantaine) ;
  2. tirage du proposeur pondéré par la réputation (graine = hash de tête + tour) ;
  3. diffusion du bloc, validation objective, votes signés ;
  4. décompte pondéré -> finalisation ou rejet ;
  5. exécution des transactions + mise à jour des réputations
     (un vote signé contraire à la validité objective du bloc est une faute prouvée).
"""
from __future__ import annotations

import time
from dataclasses import dataclass

from ..context import Mode
from ..core.chain import Blockchain
from ..core.transaction import Transaction
from ..crypto import sha256_hex, verify
from ..execution import Receipt, WorldState
from ..network import SimNetwork
from ..node import ValidatorNode, vote_message
from ..reputation import ReputationEngine
from .policies import POLICIES, Policy

TX_SIZE, VOTE_SIZE, HEADER_SIZE = 450, 160, 300   # octets (estimation pour le coût réseau)


@dataclass
class RoundResult:
    mode: str
    height: int | None
    finalized: bool
    block_valid: bool
    safety_violation: bool       # bloc invalide finalisé (ne doit jamais arriver)
    proposer: str
    committee: list[str]
    n_txs: int
    latency_ms: float
    compute_ms: float
    messages: int
    votes_for: int
    votes_against: int
    missing: int
    reason: str
    receipts: list[Receipt]


class ContextualConsensus:
    def __init__(self, nodes: dict[str, ValidatorNode], reputation: ReputationEngine,
                 network: SimNetwork, chain: Blockchain, state: WorldState):
        self.nodes = nodes
        self.rep = reputation
        self.net = network
        self.chain = chain
        self.state = state
        self.proposals: dict[str, int] = {n: 0 for n in nodes}   # pour la mesure d'équité

    # --- comité et proposeur ---------------------------------------------------
    def committee(self, policy: Policy) -> list[ValidatorNode]:
        active = [n for n in self.nodes.values() if not self.rep.is_jailed(n.id)]
        eligible = [n for n in active if self.rep.score(n.id) >= policy.min_reputation]
        eligible.sort(key=lambda n: (-self.rep.score(n.id), n.id))
        if policy.committee_size:
            eligible = eligible[:policy.committee_size]
        if len(eligible) < policy.min_committee:     # repli : tous les nœuds non mis en quarantaine
            eligible = sorted(active, key=lambda n: (-self.rep.score(n.id), n.id))
        return eligible

    def pick_proposer(self, committee: list[ValidatorNode]) -> ValidatorNode:
        seed = int(sha256_hex(f"{self.chain.head.hash}|{self.rep.round}".encode()), 16)
        weights = [max(self.rep.weight(n.id), 1e-6) for n in committee]
        target = (seed / 2 ** 256) * sum(weights)
        acc = 0.0
        for node, w in zip(committee, weights):
            acc += w
            if target < acc:
                return node
        return committee[-1]

    def quorum_reached(self, policy: Policy, committee, approvals) -> bool:
        total = sum(self.rep.weight(n.id) for n in committee)
        w_for = sum(self.rep.weight(v) for v in approvals)
        ratio = w_for / total if total else 0.0
        ok = ratio > policy.quorum_weight if policy.strict_quorum else ratio >= policy.quorum_weight - 1e-9
        if policy.bft_count:
            f = (len(committee) - 1) // 3
            ok = ok and len(approvals) >= 2 * f + 1
        return ok

    # --- un tour ---------------------------------------------------------------
    def run_round(self, mode: Mode, txs: list[Transaction], now: float) -> RoundResult:
        policy = POLICIES[mode]
        msgs0 = self.net.messages
        committee = self.committee(policy)
        if not committee:
            self.rep.tick()
            return RoundResult(mode.value, None, False, False, False, "-", [], len(txs), policy.timeout_ms,
                               0.0, 0, 0, 0, 0, "aucun validateur disponible", [])
        proposer = self.pick_proposer(committee)
        self.proposals[proposer.id] = self.proposals.get(proposer.id, 0) + 1
        block = proposer.build_block(txs, self.chain, mode.value, now)
        n = len(committee)

        # phase 1 : diffusion de la proposition
        latency = self.net.broadcast(n - 1, HEADER_SIZE + TX_SIZE * len(txs))

        # validation objective (identique chez tous les nœuds honnêtes, exécutée en parallèle)
        t0 = time.perf_counter()
        valid, reason = ValidatorNode.validate(block, self.chain, self.state, proposer.keys.public_hex)
        compute_ms = (time.perf_counter() - t0) * 1000
        latency += compute_ms

        votes = {n_.id: n_.vote(block, valid) for n_ in committee}
        responders = {k: v for k, v in votes.items() if v is not None}
        # vérification des signatures de vote (un vote non signé est ignoré)
        responders = {k: v for k, v in responders.items()
                      if verify(self.nodes[k].keys.public_hex, v.signature, vote_message(block.hash, v.approve))}

        if policy.phases == 1:
            latency += self.net.broadcast(n - 1, VOTE_SIZE)          # votes -> proposeur
        else:
            latency += self.net.all_to_all(n, VOTE_SIZE)             # prepare
            latency += self.net.all_to_all(n, VOTE_SIZE)             # commit

        approvals = [k for k, v in responders.items() if v.approve]
        finalized = self.quorum_reached(policy, committee, approvals)
        missing = n - len(responders)
        if not finalized and missing:
            latency += policy.timeout_ms                              # attente des absents

        receipts: list[Receipt] = []
        height = None
        if finalized:
            block.votes = {k: responders[k].signature for k in approvals}
            self.chain.append(block)
            height = block.height
            receipts = [self.state.apply(tx, now, block.height) for tx in block.transactions]
            reason = "finalisé" if valid else "VIOLATION DE SÛRETÉ : bloc invalide finalisé"
        elif valid:
            reason = "quorum non atteint"

        # --- réputation : fautes prouvées par les votes signés -------------------
        for node in committee:
            v = responders.get(node.id)
            if v is None:
                self.rep.missed(node.id)
            elif v.approve == valid:
                self.rep.good(node.id)
            else:
                self.rep.penalize(node.id, "wrong_vote")
        if not valid:
            self.rep.penalize(proposer.id, "invalid_proposal")
        for est, event in self.state.reputation_events:
            if est in self.nodes:
                self.rep.penalize(est, event)
        self.state.reputation_events.clear()
        self.rep.tick()

        return RoundResult(
            mode=mode.value, height=height, finalized=finalized, block_valid=valid,
            safety_violation=finalized and not valid, proposer=proposer.id,
            committee=[c.id for c in committee], n_txs=len(txs), latency_ms=latency,
            compute_ms=compute_ms, messages=self.net.messages - msgs0,
            votes_for=len(approvals), votes_against=len(responders) - len(approvals),
            missing=missing, reason=reason, receipts=receipts,
        )


def jain_fairness(counts: list[int]) -> float:
    """Indice d'équité de Jain (1 = parfaitement équitable)."""
    if not counts or sum(counts) == 0:
        return 1.0
    return sum(counts) ** 2 / (len(counts) * sum(c * c for c in counts))


__all__ = ["ContextualConsensus", "RoundResult", "jain_fairness", "POLICIES", "Mode"]
