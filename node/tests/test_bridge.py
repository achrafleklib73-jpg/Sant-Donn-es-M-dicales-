"""Pont MedChain -> EVM (web3.py). Ignoré si aucun nœud `npx hardhat node` ne tourne."""
import pytest

pytest.importorskip("web3")

from medchain.bridge import EthBridge  # noqa: E402
from medchain.core.transaction import TxType  # noqa: E402
from medchain.scenario import World  # noqa: E402


@pytest.fixture(scope="module")
def bridge():
    b = EthBridge()
    if not b.connected():
        pytest.skip("nœud EVM local absent (cd contracts && npx hardhat node)")
    try:
        b.deploy()
    except FileNotFoundError as e:
        pytest.skip(str(e))
    return b


def test_relais_coherent_et_empreintes(bridge):
    w = World(n_validators=7, seed=9)
    mc = w.mc
    for actor, t, p in [
        (w.patient, TxType.GRANT_CONSENT, {"consent_id": "c-1", "grantee": w.other.id, "record_ids": [w.record],
                                           "purpose": "CARE", "expires_at": mc.now + 3600, "max_accesses": 1}),
        (w.other, TxType.ACCESS_REQUEST, {"record_id": w.record, "purpose": "CARE"}),
        (w.other, TxType.ACCESS_REQUEST, {"record_id": w.record, "purpose": "CARE"}),
        (w.doc, TxType.BREAK_GLASS, {"bg_id": "bg-1", "record_id": w.record, "justification": "SAU"}),
        (mc.auditor, TxType.REVIEW_BREAK_GLASS, {"bg_id": "bg-1", "verdict": "ABUSIVE"}),
    ]:
        mc.submit_and_run(mc.tx(actor, t, p))
    ops = bridge.sync(mc)
    assert [o.function for o in ops].count("mintRecord") == 2
    assert all(o.consistent for o in ops)
    decisions = [o.evm_decision for o in ops if o.function == "requestAccess"]
    assert decisions == ["GRANTED", "DENIED"]
    assert all(bridge.verify_record(mc, rid) for rid in bridge.token_of)
    assert bridge.token_balance(w.other.id) == 0
    assert not bridge.has_access(w.record, w.doc.id)          # accès coupé après revue « abusif »
