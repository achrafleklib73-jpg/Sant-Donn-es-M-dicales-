"""Politiques de validation différenciées du Consensus Médical Contextuel."""
from __future__ import annotations

from dataclasses import dataclass

from ..context import Mode


@dataclass(frozen=True)
class Policy:
    mode: Mode
    description: str
    committee_size: int | None   # None = tous les validateurs éligibles
    min_reputation: float        # réputation minimale pour faire partie du comité
    quorum_weight: float         # part du poids (réputation) du comité à atteindre
    strict_quorum: bool          # True : poids > quorum ; False : poids >= quorum
    bft_count: bool              # exige en plus 2f+1 votes (n = 3f+1)
    phases: int                  # 1 = proposition + votes ; 2 = prepare + commit (type PBFT)
    timeout_ms: float            # attente des retardataires si le quorum manque
    min_committee: int


POLICIES: dict[Mode, Policy] = {
    Mode.URGENCE: Policy(
        Mode.URGENCE,
        "Urgence vitale : comité restreint aux 4 établissements les plus fiables, 1 phase",
        committee_size=4, min_reputation=0.6, quorum_weight=0.5, strict_quorum=True,
        bft_count=False, phases=1, timeout_ms=100, min_committee=3,
    ),
    Mode.STANDARD: Policy(
        Mode.STANDARD,
        "Données courantes : PoA pondéré par la réputation, majorité du poids",
        committee_size=None, min_reputation=0.3, quorum_weight=0.5, strict_quorum=True,
        bft_count=False, phases=1, timeout_ms=200, min_committee=3,
    ),
    Mode.STRICT: Policy(
        Mode.STRICT,
        "Données génétiques / risque élevé : BFT léger multi-parties, 2/3 du poids ET 2f+1 votes",
        committee_size=None, min_reputation=0.5, quorum_weight=2 / 3, strict_quorum=False,
        bft_count=True, phases=2, timeout_ms=400, min_committee=4,
    ),
}
