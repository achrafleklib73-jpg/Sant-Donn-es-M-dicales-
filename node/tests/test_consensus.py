"""Consensus Médical Contextuel : modes, quorum, nœuds byzantins, réputation."""
from medchain.context import Mode, detect
from medchain.core.transaction import TxType
from medchain.fhir import observation
from medchain.node import Behavior
from medchain.scenario import World
from medchain.simulation import MedChain


def load(w, n):
    for k in range(n):
        pl, sk = w.gw.ingest(observation(f"Patient/{w.patient.id}", "8867-4", "FC", 60 + k, "bpm"),
                             w.patient.identity)
        w.mc.submit(w.mc.tx(w.doc, TxType.ADD_RECORD, pl))
    w.mc.run()


def test_detection_de_contexte(world):
    mc = world.mc
    t = mc.tx(world.other, TxType.BREAK_GLASS, {"bg_id": "x", "record_id": world.record, "justification": "j"})
    assert detect(t, mc.state).mode == Mode.URGENCE
    t = mc.tx(world.doc, TxType.ACCESS_REQUEST, {"record_id": world.genetic, "purpose": "CARE"})
    assert detect(t, mc.state).mode == Mode.STRICT
    t = mc.tx(world.doc, TxType.ACCESS_REQUEST, {"record_id": world.record, "purpose": "CARE"})
    assert detect(t, mc.state).mode == Mode.STANDARD


def test_urgence_plus_rapide_et_moins_couteuse_que_strict(world):
    mc = world.mc
    world.do(world.other, TxType.BREAK_GLASS, {"bg_id": "x", "record_id": world.record, "justification": "j"})
    urg = mc.results[-1]
    world.do(world.doc, TxType.ACCESS_REQUEST, {"record_id": world.genetic, "purpose": "CARE"})
    strict = mc.results[-1]
    assert urg.mode == "URGENCE" and strict.mode == "STRICT"
    assert len(urg.committee) == 4 and len(strict.committee) == 7
    assert urg.messages < strict.messages
    assert urg.latency_ms < strict.latency_ms


def test_reseau_sain_tout_finalise():
    w = World(n_validators=7, seed=3)
    load(w, 40)
    m = w.mc.metrics()
    assert m["finality_rate"] == 1.0 and m["safety_violations"] == 0 and m["tx_pending"] == 0


def test_nodes_crash_tolere():
    w = World(n_validators=10, crash=3, seed=4)
    load(w, 30)
    m = w.mc.metrics()
    assert m["tx_pending"] == 0 and m["safety_violations"] == 0


def test_byzantins_33_pourcent_aucune_violation_de_surete():
    for rep in (True, False):
        w = World(n_validators=10, byzantine=3, use_reputation=rep, seed=5)
        load(w, 60)
        m = w.mc.metrics()
        assert m["safety_violations"] == 0
        assert m["tx_pending"] == 0


def test_reputation_met_en_quarantaine_les_byzantins():
    w = World(n_validators=10, byzantine=2, seed=6)
    load(w, 40)
    byz = {n for n, node in w.mc.nodes.items() if node.behavior == Behavior.BYZANTINE}
    jailed = {j["node"] for j in w.mc.rep.jail_log}
    assert byz <= jailed                         # tous détectés
    assert not (jailed - byz)                    # aucun honnête puni
    assert all(j["detection_rounds"] <= 2 for j in w.mc.rep.jail_log)


def test_bloc_falsifie_rejete_et_proposeur_puni():
    mc = MedChain(n_validators=4, byzantine=1, seed=0)
    byz = next(n for n, node in mc.nodes.items() if node.behavior == Behavior.BYZANTINE)
    # forcer le nœud byzantin comme proposeur
    mc.engine.pick_proposer = lambda committee: mc.nodes[byz]
    w_tx = mc.tx(mc.actors["CHU-Rabat"], TxType.REGISTER_IDENTITY, {"entity_id": "x"})
    mc.submit(w_tx)
    res = mc.step()[0]
    assert not res.block_valid and not res.finalized
    assert ("invalid_proposal" in [e for _, e in mc.rep.nodes[byz].history])
    assert mc.rep.is_jailed(byz)


def test_variation_dynamique_des_validateurs():
    w = World(n_validators=5, seed=8)
    w.mc.add_validator("Nouvelle-Clinique")
    w.mc.add_validator("Nouveau-Labo")
    load(w, 10)
    w.mc.remove_validator("CHU-Rabat")
    load(w, 10)
    m = w.mc.metrics()
    assert m["tx_pending"] == 0 and m["safety_violations"] == 0
    assert w.mc.rep.score("Nouvelle-Clinique") < 0.95   # nouveau venu : confiance limitée au départ


def test_mode_non_adaptatif_baseline():
    w = World(n_validators=7, adaptive=False, seed=9)
    assert {r.mode for r in w.mc.results} == {"STRICT"}
