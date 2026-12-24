"""Détection du contexte clinique d'une transaction -> mode de consensus.

Signaux utilisés (cf. énoncé) :
  * urgence déclarée (break-glass ou drapeau `emergency`) ;
  * type de donnée : administrative, clinique, imagerie, génétique, recherche ;
  * nombre d'acteurs impliqués ;
  * type d'opération.

Règles formalisées :
  R1  urgence déclarée                      -> URGENCE  (validation rapide)
  R2  donnée génétique OU risque >= 0.70    -> STRICT   (BFT multi-parties)
  R3  sinon                                 -> STANDARD (PoA pondéré par réputation)

  risque = 0.6 * sensibilité_normalisée + 0.2 * acteurs_normalisé + 0.2 * poids_opération
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .core.transaction import Transaction, TxType
from .execution import DATA_SENSITIVITY, WorldState


class Mode(str, Enum):
    URGENCE = "URGENCE"
    STANDARD = "STANDARD"
    STRICT = "STRICT"


# Ordre de traitement : l'urgence vitale passe toujours en premier.
MODE_PRIORITY = [Mode.URGENCE, Mode.STRICT, Mode.STANDARD]

OPERATION_WEIGHT = {
    TxType.REGISTER_IDENTITY: 0.2,
    TxType.ADD_RECORD: 0.5,
    TxType.GRANT_CONSENT: 0.8,
    TxType.REVOKE_CONSENT: 0.6,
    TxType.ACCESS_REQUEST: 0.6,
    TxType.BREAK_GLASS: 1.0,
    TxType.REVIEW_BREAK_GLASS: 0.7,
}
RISK_STRICT_THRESHOLD = 0.70


@dataclass
class Context:
    emergency: bool
    data_type: str
    n_actors: int
    risk: float
    mode: Mode
    rule: str


def _data_type(tx: Transaction, state: WorldState) -> str:
    p = tx.payload
    if "data_type" in p:
        return p["data_type"]
    rids = p.get("record_ids") or ([p["record_id"]] if "record_id" in p else [])
    if "consent_id" in p and p["consent_id"] in state.consents:
        rids = state.consents[p["consent_id"]]["record_ids"]
    if "bg_id" in p and p["bg_id"] in state.break_glass:
        rids = [state.break_glass[p["bg_id"]]["record_id"]]
    types = [state.records[r]["data_type"] for r in rids if r in state.records]
    return max(types, key=lambda t: DATA_SENSITIVITY[t]) if types else "ADMINISTRATIVE"


def _actors(tx: Transaction) -> int:
    p = tx.payload
    actors = {tx.sender}
    for k in ("patient", "grantee"):
        if k in p:
            actors.add(p[k])
    return len(actors) + max(0, len(p.get("record_ids", [])) - 1)


def detect(tx: Transaction, state: WorldState) -> Context:
    emergency = tx.tx_type == TxType.BREAK_GLASS or bool(tx.payload.get("emergency"))
    dtype = _data_type(tx, state)
    n = _actors(tx)
    sens = (DATA_SENSITIVITY[dtype] - 1) / 2                     # 0 .. 1
    risk = round(0.6 * sens + 0.2 * min(1.0, (n - 1) / 4) + 0.2 * OPERATION_WEIGHT[tx.tx_type], 3)
    if emergency:
        mode, rule = Mode.URGENCE, "R1"
    elif dtype == "GENETIC" or risk >= RISK_STRICT_THRESHOLD:
        mode, rule = Mode.STRICT, "R2"
    else:
        mode, rule = Mode.STANDARD, "R3"
    return Context(emergency, dtype, n, risk, mode, rule)
