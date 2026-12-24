"""Campagne d'expérimentation MedChain (version préliminaire du 24/12).

    python experiments/run_experiments.py          # tout (≈ 1 min)
    python experiments/run_experiments.py --quick  # version courte

Produit experiments/results/*.csv et experiments/results/RESULTS.md.
Les temps sont en temps SIMULÉ (latences réseau modélisées + temps de calcul
réel de la validation), avec une graine fixe : résultats reproductibles.
"""
from __future__ import annotations

import argparse
import csv
import random
import statistics
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

from medchain.consensus import jain_fairness  # noqa: E402
from medchain.context import Mode  # noqa: E402
from medchain.node import Behavior  # noqa: E402
from medchain.scenario import World  # noqa: E402

OUT = Path(__file__).resolve().parent / "results"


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
    return {
        "tx": len(kinds),
        "finalized": finalized,
        "tps": round(finalized / elapsed, 1) if elapsed else 0,
        "lat_moy_ms": mean(all_lat),
        "lat_p95_ms": round(p95(all_lat), 1) if all_lat else None,
        "lat_urgence_ms": mean(lat["emergency"]),
        "lat_clinique_ms": mean(lat["clinical"]),
        "lat_genetique_ms": mean(lat["genetic"]),
        "taux_finalite_blocs": round(sum(r.finalized for r in rounds) / len(rounds), 3) if rounds else None,
        "blocs_rejetes": sum(not r.finalized for r in rounds),
        "violations_surete": sum(r.safety_violation for r in rounds),
        "msgs_par_tx": round((mc.net.messages - m0) / max(1, len(kinds)), 1),
        "equite_jain": round(jain_fairness([mc.engine.proposals.get(n, 0) for n in honest]), 3),
        "quarantaines": len(mc.rep.jail_log),
        "detection_ms_moy": mean(detect_ms),
    }


def write(name: str, rows: list[dict]) -> None:
    OUT.mkdir(exist_ok=True)
    with open(OUT / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        wr.writeheader()
        wr.writerows(rows)


def md_table(rows: list[dict], cols: list[str]) -> str:
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        out.append("| " + " | ".join("—" if r.get(c) is None else str(r.get(c)) for c in cols) + " |")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    args = ap.parse_args()
    N = 150 if args.quick else 400
    DURATION_S = 1 if args.quick else 3

    def size(rate):  # chaque mesure couvre au moins DURATION_S secondes simulées
        return max(N, int(rate * DURATION_S))
    LOAD = 100   # tx/s pour E2-E4
    md = ["# Résultats expérimentaux préliminaires — MedChain\n",
          f"Charge : au moins {N} transactions (et ≥ 3 s simulées) par configuration (80 % clinique, 15 % génétique, 5 % urgence), "
          "arrivées de Poisson, graine fixe, temps simulé. Charge E2–E4 : 100 tx/s.\n"]

    # E1 -------------------------------------------------------------------------
    print("E1 — réseau sain, charge progressive")
    rows = []
    for rate in [25, 50, 100, 200, 400, 800]:
        w = World(n_validators=7, seed=11)
        r = {"charge_tx_s": rate, **run_load(w, w.workload(size(rate), seed=1), rate)}
        rows.append(r)
        print(f"   charge {rate:>3} tx/s -> {r['tps']} TPS, latence moy {r['lat_moy_ms']} ms, p95 {r['lat_p95_ms']} ms")
    write("E1_charge_progressive", rows)
    md += ["## E1 — Réseau sain avec charge progressive (7 validateurs)\n",
           md_table(rows, ["charge_tx_s", "tps", "lat_moy_ms", "lat_p95_ms", "lat_urgence_ms",
                           "lat_clinique_ms", "lat_genetique_ms", "msgs_par_tx", "equite_jain"]), ""]

    # E2 -------------------------------------------------------------------------
    print("E2 — nœuds byzantins / crash, avec et sans réputation")
    rows = []
    for fault in ["byzantine", "crash"]:
        for k, pct in [(0, "0 %"), (1, "10 %"), (2, "20 %"), (3, "33 %")]:
            if fault == "crash" and k == 0:
                continue
            for rep in (True, False):
                w = World(n_validators=10, use_reputation=rep, seed=21, **{fault: k})
                r = {"faute": fault, "proportion": pct, "reputation": "oui" if rep else "non",
                     **run_load(w, w.workload(N, seed=2), LOAD)}
                rows.append(r)
                print(f"   {fault:<9} {pct:>4} réputation={'oui' if rep else 'non'} -> finalité "
                      f"{r['taux_finalite_blocs']}, latence {r['lat_moy_ms']} ms, violations {r['violations_surete']}")
    write("E2_byzantins", rows)
    md += ["## E2 — Nœuds byzantins et crash (10 validateurs), impact de la réputation\n",
           md_table(rows, ["faute", "proportion", "reputation", "taux_finalite_blocs", "blocs_rejetes",
                           "violations_surete", "tps", "lat_moy_ms", "lat_urgence_ms", "quarantaines",
                           "detection_ms_moy"]), ""]

    # E3 -------------------------------------------------------------------------
    print("E3 — consensus adaptatif vs modes fixes")
    rows = []
    for load in (LOAD, 4 * LOAD):
        for label, kw in [("adaptatif (CMC)", {}),
                          ("tout STRICT", {"adaptive": False, "fixed_mode": Mode.STRICT}),
                          ("tout STANDARD", {"adaptive": False, "fixed_mode": Mode.STANDARD})]:
            w = World(n_validators=10, seed=31, **kw)
            r = {"charge_tx_s": load, "configuration": label, **run_load(w, w.workload(size(load), seed=3), load)}
            rows.append(r)
            print(f"   {load:>3} tx/s {label:<16} urgence {r['lat_urgence_ms']} ms, "
                  f"génétique {r['lat_genetique_ms']} ms, {r['msgs_par_tx']} msg/tx")
    write("E3_adaptatif_vs_fixe", rows)
    md += ["## E3 — Consensus adaptatif vs modes fixes (10 validateurs)\n",
           "« tout STANDARD » valide les données génétiques avec une simple majorité en 1 phase "
           "(garantie insuffisante) ; « tout STRICT » est sûr mais coûteux et ne protège pas la latence "
           "des urgences quand la charge monte.\n",
           md_table(rows, ["charge_tx_s", "configuration", "tps", "lat_urgence_ms", "lat_clinique_ms",
                           "lat_genetique_ms", "msgs_par_tx", "lat_p95_ms"]), ""]

    # E4 -------------------------------------------------------------------------
    print("E4 — basculement entre modes + variation du nombre de nœuds")
    w = World(n_validators=7, seed=41)
    phases = [("routine", ["clinical"] * (N // 4)), ("rafale urgences", ["emergency"] * (N // 8)),
              ("rafale génétique", ["genetic"] * (N // 4)), ("retour routine", ["clinical"] * (N // 4))]
    hooks = {5: lambda mc: (mc.add_validator("Nouvelle-Clinique"), mc.add_validator("Nouveau-Labo")),
             12: lambda mc: mc.remove_validator("CHU-Fes")}
    rows = []
    for name, kinds in phases:
        r = {"phase": name, **run_load(w, kinds, LOAD, hooks if name == "routine" else None)}
        r["validateurs"] = len(w.mc.nodes)
        rows.append(r)
        print(f"   {name:<17} finalité {r['taux_finalite_blocs']}, latence {r['lat_moy_ms']} ms, "
              f"{r['validateurs']} validateurs")
    write("E4_transitions", rows)
    md += ["## E4 — Basculement de modes et variation du nombre de validateurs\n",
           "Pendant la phase « routine » : +2 validateurs au bloc 5, −1 validateur au bloc 12.\n",
           md_table(rows, ["phase", "validateurs", "taux_finalite_blocs", "violations_surete", "tps",
                           "lat_moy_ms", "lat_p95_ms", "msgs_par_tx"]), ""]

    (OUT / "RESULTS.md").write_text("\n".join(md), encoding="utf-8")
    print(f"\nRésultats écrits dans {OUT}")


if __name__ == "__main__":
    main()
