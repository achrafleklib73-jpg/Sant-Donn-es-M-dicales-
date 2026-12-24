"""Système de réputation médicale des nœuds validateurs (établissements).

Score multi-critères :
    base  = 0.50 * conformité + 0.25 * certification + 0.25 * participation
    score = base * (1 - min(1, incidents))

- conformité   : moyenne mobile des votes / propositions corrects (monte lentement)
- certification: 1 si la certification de l'établissement est valide, 0 sinon
- participation: moyenne mobile des tours où le nœud a répondu
- incidents    : pénalités cumulées (fautes prouvées, accès non autorisés,
                 break-glass abusifs) qui s'atténuent lentement

Asymétrie volontaire : la confiance se gagne lentement et se perd vite.
Sous le seuil JAIL_THRESHOLD, le nœud est mis en quarantaine (jail)
pendant JAIL_ROUNDS tours, puis réintégré en période probatoire.
"""
from __future__ import annotations

from dataclasses import dataclass, field

W_COMPLIANCE, W_CERTIFICATION, W_PARTICIPATION = 0.50, 0.25, 0.25
GAIN = 0.05                 # vitesse de remontée de la conformité
LOSS_FACTOR = 0.6           # conformité multipliée par ce facteur à chaque faute
INCIDENT_DECAY = 0.97       # atténuation des incidents à chaque tour
JAIL_THRESHOLD = 0.35
JAIL_ROUNDS = 30

PENALTIES = {
    "wrong_vote": 0.25,            # vote signé contraire à la validité objective du bloc
    "invalid_proposal": 1.0,       # bloc falsifié : faute prouvée -> quarantaine immédiate
    "unauthorized_access": 0.05,   # praticien de l'établissement refusé par les consentements
    "abusive_break_glass": 0.30,   # break-glass jugé abusif lors de l'audit
    "incident": 0.5,               # incident déclaré (fuite, non-conformité)
}


@dataclass
class NodeReputation:
    compliance: float = 0.8
    certification: float = 1.0
    participation: float = 1.0
    incidents: float = 0.0
    jailed_until: int = -1
    jail_count: int = 0
    first_fault_round: int | None = None
    history: list = field(default_factory=list)

    @property
    def score(self) -> float:
        base = W_COMPLIANCE * self.compliance + W_CERTIFICATION * self.certification + W_PARTICIPATION * self.participation
        return round(base * (1 - min(1.0, self.incidents)), 4)


class ReputationEngine:
    def __init__(self, node_ids, enabled: bool = True):
        self.enabled = enabled
        self.nodes: dict[str, NodeReputation] = {n: NodeReputation() for n in node_ids}
        self.round = 0
        self.jail_log: list[dict] = []     # pour mesurer le temps de détection

    # --- lecture ---------------------------------------------------------------
    def score(self, node_id: str) -> float:
        return self.nodes[node_id].score if self.enabled else 1.0

    def is_jailed(self, node_id: str) -> bool:
        return self.enabled and self.nodes[node_id].jailed_until > self.round

    def weight(self, node_id: str) -> float:
        return self.score(node_id)

    # --- mise à jour -------------------------------------------------------------
    def tick(self) -> None:
        self.round += 1
        for r in self.nodes.values():
            r.incidents *= INCIDENT_DECAY

    def add_node(self, node_id: str) -> None:
        self.nodes.setdefault(node_id, NodeReputation(compliance=0.6))   # nouveau venu : confiance limitée

    def good(self, node_id: str) -> None:
        r = self.nodes[node_id]
        r.compliance = (1 - GAIN) * r.compliance + GAIN
        r.participation = (1 - GAIN) * r.participation + GAIN

    def missed(self, node_id: str) -> None:
        r = self.nodes[node_id]
        r.participation = (1 - 4 * GAIN) * r.participation   # absence : baisse plus rapide
        self._check_jail(node_id, "absence")

    def penalize(self, node_id: str, event: str) -> None:
        if node_id not in self.nodes:
            return
        r = self.nodes[node_id]
        if event in ("wrong_vote", "invalid_proposal"):
            r.compliance *= LOSS_FACTOR
            if r.first_fault_round is None:
                r.first_fault_round = self.round
        r.incidents += PENALTIES[event]
        r.history.append((self.round, event))
        self._check_jail(node_id, event)

    def set_certification(self, node_id: str, valid: bool) -> None:
        self.nodes[node_id].certification = 1.0 if valid else 0.0
        self._check_jail(node_id, "certification")

    def _check_jail(self, node_id: str, cause: str) -> None:
        if not self.enabled:
            return
        r = self.nodes[node_id]
        if r.jailed_until <= self.round and r.score < JAIL_THRESHOLD:
            r.jailed_until = self.round + JAIL_ROUNDS
            r.jail_count += 1
            self.jail_log.append({
                "node": node_id, "round": self.round, "cause": cause, "score": r.score,
                "detection_rounds": None if r.first_fault_round is None else self.round - r.first_fault_round,
            })
            r.first_fault_round = None          # une récidive sera mesurée à partir de sa propre 1re faute
            # à la sortie de quarantaine, la conformité reste plafonnée : période probatoire
            r.compliance = min(r.compliance, 0.5)

    def snapshot(self) -> dict[str, float]:
        return {n: self.score(n) for n in self.nodes}
