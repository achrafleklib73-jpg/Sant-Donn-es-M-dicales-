"""Campagne d'expérimentation finale de MedChain.

    python experiments/run_experiments.py              # campagne complète, 5 graines (≈ 5 min)
    python experiments/run_experiments.py --quick      # 1 graine, charges réduites (≈ 30 s)
    python experiments/run_experiments.py --only E5 E6 # sous-ensemble

Produit experiments/results/*.csv et experiments/results/RESULTS.md.
Chaque configuration est répétée avec plusieurs graines (topologie, latences,
arrivées, choix des nœuds fautifs) : les tableaux donnent moyenne ± écart-type.
Les temps sont en temps SIMULÉ (latences réseau modélisées + temps de calcul
réel de la validation).

  E1  charge progressive (réseau sain)
  E2  nœuds byzantins / crash, avec et sans réputation
  E3  consensus adaptatif contre modes fixes
  E4  transitions de mode + variation du nombre de validateurs
  E5  sensibilité des paramètres (seuil de risque, attente STRICT, comité URGENCE, seuil de quarantaine)
  E6  attaque de réputation lente (triche une fois sur k)
  E7  attaques du domaine santé (rejeu, usurpation, break-glass abusif, ZKP)
  E8  coût de la preuve à divulgation nulle de connaissance (taille de l'anneau)
"""
from __future__ import annotations

import argparse
import csv
import random
import statistics
import sys
import time
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

import medchain.context as context_mod  # noqa: E402
import medchain.reputation as reputation_mod  # noqa: E402
from medchain.consensus import jain_fairness  # noqa: E402
from medchain.consensus.policies import POLICIES  # noqa: E402
from medchain.context import Mode  # noqa: E402
from medchain.core.transaction import Transaction, TxType  # noqa: E402
from medchain.identity import Role, make_actor  # noqa: E402
from medchain.node import Behavior  # noqa: E402
from medchain.scenario import World  # noqa: E402
from medchain.simulation import AdmissionError  # noqa: E402
from medchain.zkp import (AnonymousAccessVerifier, ConsentCredential, prove_for, prove_membership,  # noqa: E402
                          verify_membership)

OUT = Path(__file__).resolve().parent / "results"
KIND_LABEL = {"emergency": "urgence", "clinical": "clinique", "genetic": "genetique",
              "consent": "consentement", "administrative": "administratif"}
MIX_SENSIBILITE = (("clinical", 0.55), ("consent", 0.20), ("administrative", 0.10), ("genetic", 0.10),
                   ("emergency", 0.05))


# --------------------------------------------------------------------------- outils
def p95(xs):
    return sorted(xs)[int(0.95 * (len(xs) - 1))] if xs else None


def mean(xs):
    return round(statistics.mean(xs), 1) if xs else None


def run_load(w: World, kinds: list[str], rate: float, hooks: dict | None = None, seed: int = 0) -> dict:
    """Arrivées de Poisson à `rate` tx/s ; la latence est mesurée depuis l'arrivée."""
    mc = w.mc
    hooks = hooks or {}
    rng = random.Random(seed)
    t0, r0, m0 = mc.clock_ms, len(mc.results), mc.net.messages
    arrivals, t = [], t0
    for _ in kinds:
        t += rng.expovariate(rate) * 1000
        arrivals.append(t)
    cls = {}
    i = step = 0
    while (i < len(kinds) or mc.pending()) and step < 50_000:
        while i < len(kinds) and arrivals[i] <= mc.clock_ms:
            tx = w.make_tx(kinds[i])
            mc.submit(tx)
            mc.submitted_at[tx.tx_id] = arrivals[i]
            cls[tx.tx_id] = kinds[i]
            i += 1
        if mc.pending():
            if step in hooks:
                hooks[step](mc)
            mc.step()
            step += 1
        elif i < len(kinds):
            mc.clock_ms = arrivals[i]      # réseau inactif jusqu'à la prochaine arrivée
    rounds = mc.results[r0:]
    lat = defaultdict(list)
    for tid, k in cls.items():
        if tid in mc.finalized_at:
            lat[k].append(mc.finalized_at[tid] - mc.submitted_at[tid])
    all_lat = [x for v in lat.values() for x in v]
    finalized = len(all_lat)
    elapsed = (mc.clock_ms - t0) / 1000
    honest = [n for n, node in mc.nodes.items() if node.behavior == Behavior.HONEST]
    cum, acc = [], 0.0
    for r in mc.results:
        acc += r.latency_ms
        cum.append(acc)
    detect_ms = [round(cum[j["round"]] - cum[j["round"] - j["detection_rounds"]], 1)
                 for j in mc.rep.jail_log if j["detection_rounds"] is not None]
    urg_blocks = [r.messages for r in rounds if r.mode == "URGENCE"]
    out = {
        "tx": len(kinds),
        "finalized": finalized,
        "tps": round(finalized / elapsed, 1) if elapsed else 0,
        "lat_moy_ms": mean(all_lat),
        "lat_p95_ms": round(p95(all_lat), 1) if all_lat else None,
    }
    for kind in ("emergency", "clinical", "genetic", "consent", "administrative"):
        if kind in kinds:
            out[f"lat_{KIND_LABEL[kind]}_ms"] = mean(lat[kind])
    out.update({
        "part_strict": round(sum(mc.lane[t] == Mode.STRICT for t in cls) / max(1, len(cls)), 3),
        "taux_finalite_blocs": round(sum(r.finalized for r in rounds) / len(rounds), 3) if rounds else None,
        "blocs_rejetes": sum(not r.finalized for r in rounds),
        "violations_surete": sum(r.safety_violation for r in rounds),
        "msgs_par_tx": round((mc.net.messages - m0) / max(1, len(kinds)), 1),
        "msgs_bloc_urgence": mean(urg_blocks),
        "equite_jain": round(jain_fairness([mc.engine.proposals.get(n, 0) for n in honest]), 3),
        "quarantaines": len(mc.rep.jail_log),
        "detection_ms_moy": mean(detect_ms),
    })
    return out


def aggregate(runs: list[dict]) -> dict:
    """Moyenne et écart-type de chaque mesure numérique sur les graines."""
    out = {}
    for k in runs[0]:
        vals = [r[k] for r in runs if r.get(k) is not None]
        numeric = vals and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals)
        if not numeric:
            out[k] = runs[0][k] if vals else None
            continue
        m = statistics.mean(vals)
        sd = statistics.stdev(vals) if len(vals) > 1 else 0.0
        d = 3 if abs(m) < 10 else 1
        out[k] = round(m, d)
        out[k + "_sd"] = round(sd, d)
    out["graines"] = len(runs)
    return out


def write(name: str, rows: list[dict]) -> None:
    OUT.mkdir(exist_ok=True)
    keys = []
    for r in rows:
        keys += [k for k in r if k not in keys]
    with open(OUT / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=keys)
        wr.writeheader()
        wr.writerows(rows)


def cell(r: dict, c: str) -> str:
    v = r.get(c)
    if v is None:
        return "—"
    sd = r.get(c + "_sd")
    return f"{v} ± {sd}" if sd not in (None, 0, 0.0) else str(v)


def md_table(rows: list[dict], cols: list[str]) -> str:
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        out.append("| " + " | ".join(cell(r, c) for c in cols) + " |")
    return "\n".join(out)


@contextmanager
def patched(module, name, value):
    old = getattr(module, name)
    setattr(module, name, value)
    try:
        yield
    finally:
        setattr(module, name, old)


@contextmanager
def urgence_committee(k: int):
    old = POLICIES[Mode.URGENCE]
    POLICIES[Mode.URGENCE] = replace(old, committee_size=k, min_committee=min(3, k))
    try:
        yield
    finally:
        POLICIES[Mode.URGENCE] = old


# ----------------------------------------------------------------- expériences
def e1(cfg):
    print("E1 — réseau sain, charge progressive")
    rows = []
    for rate in [25, 50, 100, 200, 400, 800]:
        runs = []
        for s in cfg.seeds:
            w = World(n_validators=7, seed=11 + 100 * s)
            runs.append(run_load(w, w.workload(cfg.size(rate), seed=1 + s), rate, seed=s))
        r = {"charge_tx_s": rate, **aggregate(runs)}
        rows.append(r)
        print(f"   {rate:>3} tx/s -> {r['tps']} TPS, latence {cell(r, 'lat_moy_ms')} ms")
    write("E1_charge_progressive", rows)
    return ["## E1 — Réseau sain avec charge progressive (7 validateurs)\n",
            md_table(rows, ["charge_tx_s", "tps", "lat_moy_ms", "lat_p95_ms", "lat_urgence_ms",
                            "lat_clinique_ms", "lat_genetique_ms", "msgs_par_tx", "equite_jain"]), ""]


def e2(cfg):
    print("E2 — nœuds byzantins / crash, avec et sans réputation")
    rows = []
    for fault in ["byzantine", "crash"]:
        for k, pct in [(0, "0 %"), (1, "10 %"), (2, "20 %"), (3, "33 %")]:
            if fault == "crash" and k == 0:
                continue
            for rep in (True, False):
                runs = []
                for s in cfg.seeds:
                    w = World(n_validators=10, use_reputation=rep, seed=21 + 100 * s, **{fault: k})
                    runs.append(run_load(w, w.workload(cfg.n, seed=2 + s), cfg.load, seed=s))
                r = {"faute": fault, "proportion": pct, "reputation": "oui" if rep else "non", **aggregate(runs)}
                rows.append(r)
                print(f"   {fault:<9} {pct:>4} rép.={'oui' if rep else 'non'} -> finalité "
                      f"{cell(r, 'taux_finalite_blocs')}, violations {r['violations_surete']}")
    write("E2_byzantins", rows)
    return ["## E2 — Nœuds byzantins et crash (10 validateurs), impact de la réputation\n",
            md_table(rows, ["faute", "proportion", "reputation", "taux_finalite_blocs", "blocs_rejetes",
                            "violations_surete", "tps", "lat_moy_ms", "lat_urgence_ms", "quarantaines",
                            "detection_ms_moy"]), ""]


def e3(cfg):
    print("E3 — consensus adaptatif vs modes fixes")
    rows = []
    for load in (cfg.load, 4 * cfg.load):
        for label, kw in [("adaptatif (CMC)", {}),
                          ("tout STRICT", {"adaptive": False, "fixed_mode": Mode.STRICT}),
                          ("tout STANDARD", {"adaptive": False, "fixed_mode": Mode.STANDARD})]:
            runs = []
            for s in cfg.seeds:
                w = World(n_validators=10, seed=31 + 100 * s, **kw)
                runs.append(run_load(w, w.workload(cfg.size(load), seed=3 + s), load, seed=s))
            r = {"charge_tx_s": load, "configuration": label, **aggregate(runs)}
            rows.append(r)
            print(f"   {load:>3} tx/s {label:<16} urgence {cell(r, 'lat_urgence_ms')} ms, "
                  f"génétique {cell(r, 'lat_genetique_ms')} ms, {r['msgs_par_tx']} msg/tx")
    write("E3_adaptatif_vs_fixe", rows)
    return ["## E3 — Consensus adaptatif vs modes fixes (10 validateurs)\n",
            "« tout STANDARD » valide les données génétiques avec une simple majorité en 1 phase "
            "(garantie insuffisante) ; « tout STRICT » est sûr mais coûteux.\n",
            md_table(rows, ["charge_tx_s", "configuration", "tps", "lat_urgence_ms", "lat_clinique_ms",
                            "lat_genetique_ms", "msgs_par_tx", "lat_p95_ms"]), ""]


def e4(cfg):
    print("E4 — basculement entre modes + variation du nombre de nœuds")
    per_phase = defaultdict(list)
    n = cfg.n
    names = ["routine", "rafale urgences", "rafale génétique", "retour routine"]
    for s in cfg.seeds:
        w = World(n_validators=7, seed=41 + 100 * s)
        phases = [("routine", ["clinical"] * (n // 4)), ("rafale urgences", ["emergency"] * (n // 8)),
                  ("rafale génétique", ["genetic"] * (n // 4)), ("retour routine", ["clinical"] * (n // 4))]
        hooks = {5: lambda mc: (mc.add_validator("Nouvelle-Clinique"), mc.add_validator("Nouveau-Labo")),
                 12: lambda mc: mc.remove_validator("CHU-Fes")}
        for name, kinds in phases:
            r = run_load(w, kinds, cfg.load, hooks if name == "routine" else None, seed=s)
            r["validateurs"] = len(w.mc.nodes)
            per_phase[name].append(r)
    rows = [{"phase": name, **aggregate(per_phase[name])} for name in names]
    for r in rows:
        print(f"   {r['phase']:<17} finalité {r['taux_finalite_blocs']}, latence {cell(r, 'lat_moy_ms')} ms")
    write("E4_transitions", rows)
    return ["## E4 — Basculement de modes et variation du nombre de validateurs\n",
            "Pendant la phase « routine » : +2 validateurs au bloc 5, −1 validateur au bloc 12.\n",
            md_table(rows, ["phase", "validateurs", "taux_finalite_blocs", "violations_surete", "tps",
                            "lat_moy_ms", "lat_p95_ms", "msgs_par_tx"]), ""]


def e5(cfg):
    print("E5 — sensibilité des paramètres du CMC")
    md = ["## E5 — Sensibilité des paramètres (10 validateurs, 100 tx/s)\n"]

    # E5a seuil de risque STRICT --------------------------------------------------
    rows = []
    for th in [0.40, 0.50, 0.60, 0.70, 0.80]:
        runs = []
        with patched(context_mod, "RISK_STRICT_THRESHOLD", th):
            for s in cfg.seeds:
                w = World(n_validators=10, seed=51 + 100 * s)
                runs.append(run_load(w, w.workload(cfg.n, mix=MIX_SENSIBILITE, seed=5 + s), cfg.load, seed=s))
        r = {"seuil_risque": th, **aggregate(runs)}
        rows.append(r)
        print(f"   seuil {th:.2f} -> {100 * r['part_strict']:.0f} % STRICT, clinique {cell(r, 'lat_clinique_ms')} ms")
    write("E5a_seuil_risque", rows)
    md += ["### E5a — Seuil de risque déclenchant STRICT (mélange : 55 % clinique ρ=0,45, 20 % consentement "
           "ρ=0,51, 10 % administratif ρ=0,15, 10 % génétique, 5 % urgence)\n",
           md_table(rows, ["seuil_risque", "part_strict", "lat_clinique_ms", "lat_consentement_ms",
                           "lat_genetique_ms", "lat_urgence_ms", "msgs_par_tx"]), ""]

    # E5b attente maximale d'un lot STRICT ---------------------------------------
    rows = []
    for wait in [50, 100, 150, 300, 600]:
        runs = []
        for s in cfg.seeds:
            w = World(n_validators=10, seed=52 + 100 * s)
            w.mc.STRICT_MAX_WAIT_MS = wait
            runs.append(run_load(w, w.workload(cfg.n, seed=6 + s), cfg.load, seed=s))
        r = {"attente_max_ms": wait, **aggregate(runs)}
        rows.append(r)
        print(f"   attente {wait:>3} ms -> génétique {cell(r, 'lat_genetique_ms')} ms, {r['msgs_par_tx']} msg/tx")
    write("E5b_attente_strict", rows)
    md += ["### E5b — Attente maximale d'un lot STRICT (`STRICT_MAX_WAIT_MS`)\n",
           md_table(rows, ["attente_max_ms", "lat_genetique_ms", "lat_clinique_ms", "lat_urgence_ms",
                           "msgs_par_tx", "tps"]), ""]

    # E5c taille du comité URGENCE (réseau calme : blocs URGENCE dédiés) --------------
    rows = []
    for k in [3, 4, 5, 7]:
        runs = []
        with urgence_committee(k):
            for s in cfg.seeds:
                w = World(n_validators=10, byzantine=1, seed=53 + 100 * s)
                runs.append(run_load(w, w.workload(cfg.n, seed=7 + s), 25, seed=s))
        r = {"comite_urgence": k, **aggregate(runs)}
        rows.append(r)
        print(f"   comité {k} -> urgence {cell(r, 'lat_urgence_ms')} ms, {r['msgs_bloc_urgence']} msg/bloc")
    write("E5c_comite_urgence", rows)
    md += ["### E5c — Taille du comité URGENCE (25 tx/s, 1 byzantin sur 10)\n",
           md_table(rows, ["comite_urgence", "lat_urgence_ms", "msgs_bloc_urgence", "taux_finalite_blocs",
                           "violations_surete"]), ""]

    # E5d seuil de quarantaine ---------------------------------------------------------
    rows = []
    for th in [0.25, 0.35, 0.45, 0.55, 0.75]:
        runs = []
        with patched(reputation_mod, "JAIL_THRESHOLD", th):
            for s in cfg.seeds:
                w = World(n_validators=10, byzantine=2, slow_byzantine=1, cheat_every=10, flaky=1,
                          flaky_drop=0.3, seed=54 + 100 * s)
                r = run_load(w, w.workload(cfg.n, seed=8 + s), cfg.load, seed=s)
                jailed = {j["node"] for j in w.mc.rep.jail_log}
                kind = {n: x.behavior for n, x in w.mc.nodes.items()}
                r["byz_isoles"] = sum(kind[n] == Behavior.BYZANTINE for n in jailed)
                r["lent_isole"] = int(any(kind[n] == Behavior.SLOW_BYZANTINE for n in jailed))
                r["faux_positifs"] = sum(kind[n] in (Behavior.HONEST, Behavior.FLAKY) for n in jailed)
                runs.append(r)
        r = {"seuil_quarantaine": th, **aggregate(runs)}
        rows.append(r)
        print(f"   seuil {th:.2f} -> lent isolé {r['lent_isole']}, faux positifs {r['faux_positifs']}, "
              f"finalité {r['taux_finalite_blocs']}")
    write("E5d_seuil_quarantaine", rows)
    md += ["### E5d — Seuil de quarantaine (10 validateurs : 2 byzantins, 1 attaquant lent k=10, "
           "1 nœud honnête instable qui perd 30 % des tours)\n",
           md_table(rows, ["seuil_quarantaine", "byz_isoles", "lent_isole", "faux_positifs", "detection_ms_moy",
                           "taux_finalite_blocs", "violations_surete", "lat_moy_ms"]), ""]
    return md


def e6(cfg):
    print("E6 — attaque de réputation lente")
    rows = []
    configs = [(1, k) for k in (1, 2, 5, 10, 20, 50)] + [(3, 10)]
    for n_atk, k in configs:
        runs = []
        for s in cfg.seeds:
            w = World(n_validators=10, slow_byzantine=n_atk, cheat_every=k, seed=61 + 100 * s)
            mc = w.mc
            atk = [n for n, x in mc.nodes.items() if x.behavior == Behavior.SLOW_BYZANTINE]
            honest = [n for n, x in mc.nodes.items() if x.behavior == Behavior.HONEST]
            r0 = len(mc.results)
            ratio, jailed_rounds = [], 0
            for _ in range(cfg.rounds):
                mc.submit(w.make_tx("clinical"))
                mc.step()
                h = statistics.mean(mc.rep.score(n) for n in honest)
                ratio.append(statistics.mean(mc.rep.score(n) for n in atk) / h)
                jailed_rounds += sum(mc.rep.is_jailed(n) for n in atk)
            logs = [j for j in mc.rep.jail_log if j["node"] in atk]
            first = min((j["round"] for j in logs), default=None)      # tour depuis la genèse
            rounds = mc.results[r0:]
            runs.append({
                "votes_frauduleux": sum(mc.nodes[n].lies for n in atk) / n_atk,
                "quarantaines": len(logs) / n_atk,
                "tour_1re_quarantaine": first,
                "detecte": int(first is not None),
                "poids_relatif": round(statistics.mean(ratio), 3),
                "temps_en_quarantaine": round(jailed_rounds / (cfg.rounds * n_atk), 3),
                "taux_finalite_blocs": round(sum(r.finalized for r in rounds) / len(rounds), 3),
                "violations_surete": sum(r.safety_violation for r in rounds),
            })
        r = {"attaquants": n_atk, "triche_1_sur": k, **aggregate(runs)}
        rows.append(r)
        print(f"   {n_atk} attaquant(s), 1/{k:<2} -> détecté {r['detecte']}, 1re quarantaine tour "
              f"{cell(r, 'tour_1re_quarantaine')}, poids relatif {r['poids_relatif']}")
    write("E6_attaque_lente", rows)
    return [f"## E6 — Attaque de réputation lente ({cfg.rounds} tours, 10 validateurs)\n",
            "Un attaquant vote à l'inverse de la validité objective une fois sur k et se comporte "
            "honnêtement le reste du temps. `poids_relatif` = réputation moyenne de l'attaquant / réputation "
            "moyenne des honnêtes (son influence dans les quorums).\n",
            md_table(rows, ["attaquants", "triche_1_sur", "votes_frauduleux", "detecte", "tour_1re_quarantaine",
                            "quarantaines", "temps_en_quarantaine", "poids_relatif", "taux_finalite_blocs",
                            "violations_surete"]), ""]


def e7(cfg):
    print("E7 — attaques du domaine santé")
    w = World(n_validators=7, seed=71)
    mc = w.mc
    rows = []
    N = 20

    def attempt(fn):
        try:
            fn()
            return False
        except AdmissionError:
            return True

    # transactions légitimes du patient (consentements) servant de base aux rejeux
    counter = iter(range(10_000))

    def consent_tx():
        return mc.tx(w.patient, TxType.GRANT_CONSENT, {
            "consent_id": f"e7-c{next(counter)}", "grantee": w.other.id, "record_ids": [w.record],
            "purpose": "CARE", "expires_at": mc.now + 3600, "max_accesses": 1})

    # 1. rejeu d'une transaction finalisée
    txs = []
    for _ in range(N):
        tx = consent_tx()
        mc.submit_and_run(tx)
        txs.append(tx)
    blocked = sum(attempt(lambda t=t: mc.submit(t)) for t in txs)
    rows.append({"attaque": "Rejeu d'une transaction déjà finalisée", "tentatives": N, "bloquees": blocked,
                 "mecanisme": "nonce déjà consommé (contrôle d'admission)"})

    # 2. doublon en attente
    pend = [consent_tx() for _ in range(N)]
    for t in pend:
        mc.submit(t)
    blocked = sum(attempt(lambda t=t: mc.submit(t)) for t in pend)
    mc.run()
    rows.append({"attaque": "Double soumission (transaction en attente)", "tentatives": N, "bloquees": blocked,
                 "mecanisme": "(émetteur, nonce) déjà dans le mempool"})

    # 3. usurpation d'identité
    pirate = make_actor("pirate", Role.PRACTITIONER, "CHU-Rabat")
    blocked = sum(attempt(lambda i=i: mc.submit(Transaction.create(
        TxType.REVOKE_CONSENT, w.patient.id, {"consent_id": "e7-c0"}, pirate.keys, mc.now, 10_000 + i)))
        for i in range(N))
    rows.append({"attaque": "Usurpation d'identité (révoquer au nom du patient)", "tentatives": N, "bloquees": blocked,
                 "mecanisme": "clé publique ≠ clé enregistrée de l'émetteur"})

    # 4. falsification après signature
    def forged():
        t = consent_tx()
        t.payload["grantee"] = "pirate"          # détournement du consentement après signature
        mc.submit(t)
    blocked = sum(attempt(forged) for _ in range(N))
    rows.append({"attaque": "Modification d'une transaction signée", "tentatives": N, "bloquees": blocked,
                 "mecanisme": "signature Ed25519 invalide"})

    # 6. accès non autorisés répétés
    est = "CHU-Casablanca"
    s0 = mc.rep.score(est)
    denied = 0
    for _ in range(N):
        _, r = w.do(w.other, TxType.ACCESS_REQUEST, {"record_id": w.genetic, "purpose": "CARE"})
        denied += r.detail == "DENIED"
    logged = sum(1 for e in mc.state.audit_for_patient(w.patient.id) if e["decision"] == "DENIED")
    rows.append({"attaque": "Accès sans consentement répétés", "tentatives": N, "bloquees": denied,
                 "mecanisme": f"refusés et journalisés ({logged} entrées WARNING) ; réputation {est} "
                              f"{s0:.2f} → {mc.rep.score(est):.2f}".replace(".", ",")
                              + (" (quarantaine)" if mc.rep.is_jailed(est) else "")})

    # 7. break-glass abusif
    s0 = mc.rep.score("CHU-Rabat")
    results = []
    for k in range(4):
        _, r = w.do(w.doc, TxType.BREAK_GLASS, {"bg_id": f"e7-{k}", "record_id": w.record,
                                                 "justification": "consultation non justifiée"})
        results.append(r.ok)
        if r.ok:
            w.do(mc.auditor, TxType.REVIEW_BREAK_GLASS, {"bg_id": f"e7-{k}", "verdict": "ABUSIVE"})
    rows.append({"attaque": "Break-glass abusif répété", "tentatives": 4, "bloquees": results.count(False),
                 "mecanisme": "2 revues « abusif » → droit suspendu ; réputation CHU-Rabat "
                              + f"{s0:.2f} → {mc.rep.score('CHU-Rabat'):.2f}".replace(".", ",")})

    # 8-10. ZKP
    cred = ConsentCredential.generate()
    w.do(w.patient, TxType.GRANT_CONSENT, {"consent_id": "e7-zk", "grantee": w.researcher.id,
                                           "record_ids": [w.record], "purpose": "RESEARCH",
                                           "expires_at": mc.now + 3600, "max_accesses": 5, "zk_pub": cred.public_hex})
    portal = AnonymousAccessVerifier()
    ok_count = replay_blocked = 0
    for _ in range(N):
        nonce = portal.challenge()
        proof = prove_for(cred, portal, nonce, "RESEARCH", mc.state, mc.now)
        ok_count += portal.verify(proof, nonce, "RESEARCH", mc.state, mc.now)[0]
        replay_blocked += not portal.verify(proof, nonce, "RESEARCH", mc.state, mc.now)[0]
    rng = random.Random(0)
    from medchain.zkp import Q
    forged_blocked = sum(not portal.verify({"c": [format(rng.randrange(Q), "x")], "s": [format(rng.randrange(Q), "x")]},
                                           portal.challenge(), "RESEARCH", mc.state, mc.now)[0] for _ in range(N))
    w.do(w.patient, TxType.REVOKE_CONSENT, {"consent_id": "e7-zk"})
    revoked_blocked = 0
    for _ in range(N):
        try:
            prove_for(cred, portal, portal.challenge(), "RESEARCH", mc.state, mc.now)
        except ValueError:
            revoked_blocked += 1
    rows.append({"attaque": "ZKP : preuve rejouée (même défi)", "tentatives": N, "bloquees": replay_blocked,
                 "mecanisme": f"défi à usage unique ({ok_count}/{N} preuves honnêtes acceptées)"})
    rows.append({"attaque": "ZKP : preuve forgée sans secret", "tentatives": N, "bloquees": forged_blocked,
                 "mecanisme": "équation de vérification Fiat-Shamir"})
    rows.append({"attaque": "ZKP : preuve après révocation", "tentatives": N, "bloquees": revoked_blocked,
                 "mecanisme": "consentement retiré de l'ensemble d'anonymat"})
    # 5. rejeu injecté directement par un proposeur (contourne le mempool), réseau séparé de 10 nœuds
    w2 = World(n_validators=10, seed=72)
    old = []
    for _ in range(3):
        t = w2.mc.tx(w2.doc, TxType.ACCESS_REQUEST, {"record_id": w2.record, "purpose": "CARE"})
        w2.mc.submit_and_run(t)
        old.append(t)
    rejected, jailed = 0, set()
    for t in old:
        res = w2.mc.engine.run_round(Mode.STANDARD, [t], w2.mc.now)
        rejected += not res.finalized
        if w2.mc.rep.is_jailed(res.proposer):
            jailed.add(res.proposer)
    rows.append({"attaque": "Rejeu inséré dans un bloc par un proposeur", "tentatives": len(old),
                 "bloquees": rejected,
                 "mecanisme": f"bloc rejeté par les validateurs honnêtes, {len(jailed)} proposeur(s) en quarantaine"})

    rows.append({"attaque": "Sûreté globale pendant les attaques", "tentatives": len(mc.results),
                 "bloquees": len(mc.results) - sum(r.safety_violation for r in mc.results),
                 "mecanisme": "blocs sans violation de sûreté"})
    for r in rows:
        print(f"   {r['attaque']:<45} {r['bloquees']}/{r['tentatives']}")
    write("E7_attaques_domaine", rows)
    return ["## E7 — Attaques du domaine santé\n",
            md_table(rows, ["attaque", "tentatives", "bloquees", "mecanisme"]), ""]


def e8(cfg):
    print("E8 — coût de la preuve ZK en fonction de la taille de l'anneau")
    rows = []
    reps = 3 if cfg.quick else 5
    for n in [1, 5, 10, 25, 50]:
        creds = [ConsentCredential.generate() for _ in range(n)]
        ring = [c.public for c in creds]
        tp, tv = [], []
        size = 0
        for i in range(reps):
            t0 = time.perf_counter()
            proof = prove_membership(creds[i % n], ring, b"bench")
            t1 = time.perf_counter()
            assert verify_membership(proof, ring, b"bench")
            t2 = time.perf_counter()
            tp.append((t1 - t0) * 1000)
            tv.append((t2 - t1) * 1000)
            size = sum(len(x) for x in proof["c"] + proof["s"]) // 2
        rows.append({"taille_anneau": n, "preuve_ms": round(statistics.mean(tp), 1),
                     "preuve_ms_sd": round(statistics.stdev(tp), 1), "verification_ms": round(statistics.mean(tv), 1),
                     "verification_ms_sd": round(statistics.stdev(tv), 1), "taille_preuve_octets": size})
        print(f"   anneau {n:>2} -> preuve {rows[-1]['preuve_ms']} ms, vérification {rows[-1]['verification_ms']} ms")
    write("E8_cout_zkp", rows)
    return ["## E8 — Coût de la preuve de détention de consentement (temps réel, groupe 2048/256 bits)\n",
            md_table(rows, ["taille_anneau", "preuve_ms", "verification_ms", "taille_preuve_octets"]), ""]


EXPERIMENTS = {"E1": e1, "E2": e2, "E3": e3, "E4": e4, "E5": e5, "E6": e6, "E7": e7, "E8": e8}


class Config:
    def __init__(self, quick: bool, seeds: int):
        self.quick = quick
        self.seeds = list(range(1 if quick else seeds))
        self.n = 150 if quick else 400
        self.duration = 1 if quick else 3
        self.load = 100
        self.rounds = 120 if quick else 300

    def size(self, rate):   # chaque mesure couvre au moins `duration` secondes simulées
        return max(self.n, int(rate * self.duration))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--only", nargs="*", choices=list(EXPERIMENTS))
    args = ap.parse_args()
    cfg = Config(args.quick, args.seeds)
    selected = args.only or list(EXPERIMENTS)
    t0 = time.time()
    sections = {}
    for name in selected:
        sections[name] = EXPERIMENTS[name](cfg)
    # RESULTS.md : on garde les sections non relancées
    previous = {}
    md_path = OUT / "RESULTS.md"
    if args.only and md_path.exists():
        current = None
        for line in md_path.read_text(encoding="utf-8").splitlines():
            if line.startswith("## E"):
                current = line[3:5]
                previous[current] = []
            if current:
                previous[current].append(line)
    md = ["# Résultats expérimentaux — MedChain (campagne finale)\n",
          f"{len(cfg.seeds)} graine(s) par configuration ; valeurs « moyenne ± écart-type ». Charge de base : "
          f"au moins {cfg.n} transactions (≥ {cfg.duration} s simulées) par configuration, 80 % clinique, "
          "15 % génétique, 5 % urgence, arrivées de Poisson, temps simulé. Charge E2–E6 : 100 tx/s.\n"]
    for name in EXPERIMENTS:
        if name in sections:
            md += sections[name]
        elif name in previous:
            md += previous[name] + [""]
    OUT.mkdir(exist_ok=True)
    md_path.write_text("\n".join(md), encoding="utf-8")
    print(f"\nRésultats écrits dans {OUT} ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
