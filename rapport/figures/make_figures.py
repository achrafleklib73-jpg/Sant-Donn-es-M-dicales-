"""Génère les figures et tableaux du rapport à partir des CSV de node/experiments/results.

    python rapport/figures/make_figures.py

Les valeurs sont des moyennes sur les graines ; les barres d'erreur valent ± 1 écart-type.
"""
from __future__ import annotations

import csv
import math
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RES = ROOT / "node" / "experiments" / "results"
TABLES = HERE.parent / "tables"

# Palette catégorielle validée (ordre fixe) + encres de texte
S1, S2, S3, S4 = "#257de0", "#f47230", "#00b894", "#f2a600"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK,
    "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
    "legend.frameon": False, "savefig.bbox": "tight", "errorbar.capsize": 2.5,
})
ERR = {"elinewidth": 0.9, "ecolor": INK2, "capsize": 2.5}


def read(name):
    with open(RES / f"{name}.csv", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return float("nan")


def sdv(r, key):
    v = num(r.get(key + "_sd"))
    return 0.0 if math.isnan(v) else v


def col(rows, key, scale=1.0):
    return [num(r.get(key)) * scale for r in rows], [sdv(r, key) * scale for r in rows]


def save(fig, name):
    fig.savefig(HERE / name)
    plt.close(fig)


def ticks_fr(values, d=2):
    return [f"{v:.{d}f}".replace(".", ",") for v in values]


# ---------------------------------------------------------------------- figures
def fig_e1():
    rows = read("E1_charge_progressive")
    load = [num(r["charge_tx_s"]) for r in rows]
    fig, ax = plt.subplots(figsize=(5.2, 3.0))
    for key, label, color, mk in [("lat_urgence_ms", "Urgence", S1, "o"), ("lat_clinique_ms", "Clinique", S2, "s"),
                                  ("lat_genetique_ms", "Génétique", S3, "^")]:
        ys, sd = col(rows, key)
        ax.errorbar(load, ys, yerr=sd, color=color, lw=2, marker=mk, ms=4, label=label, **ERR)
    ax.set_xscale("log", base=2)
    ax.set_yscale("log")
    ax.set_yticks([100, 200, 400, 800, 1600], ["100", "200", "400", "800", "1600"])
    ax.set_xticks(load, [str(int(x)) for x in load])
    ax.minorticks_off()
    ax.set_xlabel("Charge soumise (tx/s, arrivées de Poisson)")
    ax.set_ylabel("Latence de finalité moyenne (ms)")
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper left")
    save(fig, "fig_e1_latence.pdf")

    fig, ax = plt.subplots(figsize=(5.2, 2.8))
    tps, sd = col(rows, "tps")
    ax.plot(load, load, color=INK2, lw=1, ls="--", label="Débit idéal (= charge)")
    ax.errorbar(load, tps, yerr=sd, color=S1, lw=2, marker="o", ms=4, label="Débit mesuré", **ERR)
    for x, y in zip(load, tps):
        ax.annotate(f"{y:.0f}", (x, y), textcoords="offset points", xytext=(7, -9), ha="left", color=INK, fontsize=8)
    ax.set_xscale("log", base=2)
    ax.set_yscale("log", base=2)
    ax.set_xticks(load, [str(int(x)) for x in load])
    ax.set_yticks(load, [str(int(x)) for x in load])
    ax.minorticks_off()
    ax.set_xlabel("Charge soumise (tx/s)")
    ax.set_ylabel("Transactions finalisées / s")
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper left")
    save(fig, "fig_e1_debit.pdf")


def fig_e2():
    rows = [r for r in read("E2_byzantins") if r["faute"] == "byzantine"]
    cats = ["0 %", "10 %", "20 %", "33 %"]
    by = {(r["proportion"], r["reputation"]): r for r in rows}
    fig, ax = plt.subplots(figsize=(5.2, 2.9))
    w = 0.36
    xs = range(len(cats))
    for k, (rep, label, color) in enumerate([("oui", "Avec réputation (CMC)", S1), ("non", "Sans réputation", S2)]):
        sub = [by[(c, rep)] for c in cats]
        ys, sd = col(sub, "taux_finalite_blocs", 100)
        pos = [x + (k - 0.5) * (w + 0.02) for x in xs]
        bars = ax.bar(pos, ys, width=w, color=color, label=label, yerr=sd, error_kw=ERR)
        for b, y, e in zip(bars, ys, sd):
            ax.text(b.get_x() + b.get_width() / 2, y + e + 1.2, f"{y:.0f}", ha="center", va="bottom", fontsize=8,
                    color=INK)
    ax.set_xticks(list(xs), cats)
    ax.set_xlabel("Proportion de validateurs byzantins (10 validateurs)")
    ax.set_ylabel("Blocs finalisés (%)")
    ax.set_ylim(0, 115)
    ax.grid(axis="x", visible=False)
    ax.legend(loc="lower left", ncol=2, bbox_to_anchor=(0, 1.0))
    save(fig, "fig_e2_finalite.pdf")


def fig_e3():
    rows = read("E3_adaptatif_vs_fixe")
    classes = [("lat_urgence_ms", "Urgence"), ("lat_clinique_ms", "Clinique"), ("lat_genetique_ms", "Génétique")]
    configs = [("adaptatif (CMC)", "Adaptatif (CMC)", S1), ("tout STRICT", "Tout STRICT", S2),
               ("tout STANDARD", "Tout STANDARD", S3)]
    loads = sorted({r["charge_tx_s"] for r in rows}, key=float)
    fig, axes = plt.subplots(1, len(loads), figsize=(6.4, 2.9), sharey=True)
    w = 0.26
    for ax, load in zip(axes, loads):
        sub = {r["configuration"]: r for r in rows if r["charge_tx_s"] == load}
        for k, (cfg, label, color) in enumerate(configs):
            ys = [num(sub[cfg][c]) for c, _ in classes]
            sd = [sdv(sub[cfg], c) for c, _ in classes]
            pos = [x + (k - 1) * (w + 0.02) for x in range(len(classes))]
            ax.bar(pos, ys, width=w, color=color, label=label, yerr=sd, error_kw=ERR)
        ax.set_xticks(range(len(classes)), [n for _, n in classes])
        ax.set_title(f"{int(float(load))} tx/s", fontsize=9, color=INK)
        ax.grid(axis="x", visible=False)
    axes[0].set_ylabel("Latence moyenne (ms)")
    axes[0].legend(loc="lower left", ncol=3, bbox_to_anchor=(0, 1.08))
    save(fig, "fig_e3_latences.pdf")


def fig_e5():
    rows = read("E5a_seuil_risque")
    th = [num(r["seuil_risque"]) for r in rows]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(6.6, 3.2))
    ys, sd = col(rows, "part_strict", 100)
    bars = a1.bar(range(len(th)), ys, color=S1, width=0.6, yerr=sd, error_kw=ERR)
    for b, y in zip(bars, ys):
        a1.text(b.get_x() + b.get_width() / 2, y + 2, f"{y:.0f}", ha="center", fontsize=8, color=INK)
    a1.set_xticks(range(len(th)), ticks_fr(th))
    a1.set_xlabel("Seuil de risque STRICT")
    a1.set_ylabel("Transactions en STRICT (%)")
    a1.set_ylim(0, 100)
    a1.grid(axis="x", visible=False)
    for key, label, color, mk in [("lat_clinique_ms", "Clinique (ρ = 0,45)", S1, "o"),
                                  ("lat_consentement_ms", "Consentement (ρ = 0,51)", S2, "s"),
                                  ("lat_genetique_ms", "Génétique", S3, "^"), ("lat_urgence_ms", "Urgence", S4, "D")]:
        ys, sd = col(rows, key)
        a2.errorbar(range(len(th)), ys, yerr=sd, color=color, lw=2, marker=mk, ms=4, label=label, **ERR)
    a2.set_xticks(range(len(th)), ticks_fr(th))
    a2.set_xlabel("Seuil de risque STRICT")
    a2.set_ylabel("Latence moyenne (ms)")
    a2.grid(axis="x", visible=False)
    a2.legend(fontsize=7.5, loc="upper center", bbox_to_anchor=(0.45, -0.25), ncol=2)
    fig.tight_layout()
    save(fig, "fig_e5_seuil.pdf")

    rows = read("E5b_attente_strict")
    fig, ax = plt.subplots(figsize=(4.6, 2.8))
    x, xs = col(rows, "msgs_par_tx")
    y, ysd = col(rows, "lat_genetique_ms")
    ax.errorbar(x, y, xerr=xs, yerr=ysd, color=S1, lw=2, marker="o", ms=5, **ERR)
    for r, xi, yi in zip(rows, x, y):
        ax.annotate(f"{int(num(r['attente_max_ms']))} ms", (xi, yi), textcoords="offset points", xytext=(6, 4),
                    fontsize=8, color=INK)
    ax.set_xlabel("Messages réseau par transaction")
    ax.set_ylabel("Latence génétique moyenne (ms)")
    save(fig, "fig_e5_attente.pdf")


def fig_e6():
    rows = [r for r in read("E6_attaque_lente") if r["attaquants"] == "1"]
    k = [r["triche_1_sur"] for r in rows]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(6.6, 2.7))
    ys, sd = col(rows, "poids_relatif", 100)
    a1.bar(range(len(k)), ys, color=S1, width=0.6, yerr=sd, error_kw=ERR)
    a1.axhline(100, color=INK2, lw=1, ls="--")
    a1.text(-0.4, 102, "nœud honnête = 100", fontsize=7.5, color=INK2, ha="left", va="bottom")
    a1.set_xticks(range(len(k)), [f"1/{v}" for v in k])
    a1.set_xlabel("Fréquence de triche de l'attaquant")
    a1.set_ylabel("Poids relatif dans les quorums (%)")
    a1.set_ylim(0, 115)
    a1.grid(axis="x", visible=False)
    ys, sd = col(rows, "temps_en_quarantaine", 100)
    a2.bar(range(len(k)), ys, color=S2, width=0.6, yerr=sd, error_kw=ERR)
    for i, r in enumerate(rows):
        if num(r["detecte"]) == 0:
            a2.text(i, 3, "non\ndétecté", ha="center", fontsize=7, color=INK)
    a2.set_xticks(range(len(k)), [f"1/{v}" for v in k])
    a2.set_xlabel("Fréquence de triche de l'attaquant")
    a2.set_ylabel("Temps passé en quarantaine (%)")
    a2.set_ylim(0, 100)
    a2.grid(axis="x", visible=False)
    fig.tight_layout()
    save(fig, "fig_e6_lente.pdf")


def fig_e8():
    rows = read("E8_cout_zkp")
    n = [num(r["taille_anneau"]) for r in rows]
    fig, ax = plt.subplots(figsize=(4.6, 2.7))
    for key, label, color, mk in [("preuve_ms", "Génération de la preuve", S1, "o"),
                                  ("verification_ms", "Vérification", S2, "s")]:
        ys, sd = col(rows, key)
        ax.errorbar(n, ys, yerr=sd, color=color, lw=2, marker=mk, ms=4, label=label, **ERR)
    ax.set_xlabel("Taille de l'ensemble d'anonymat (consentements)")
    ax.set_ylabel("Temps (ms)")
    ax.legend(loc="upper left")
    save(fig, "fig_e8_zkp.pdf")


# ---------------------------------------------------------------------- tableaux
def fr(x, d=1):
    v = num(x)
    if math.isnan(v):
        return "--"
    return f"{v:.{d}f}".replace(".", "{,}")


def pm(r, key, d=1, scale=1.0):
    v, s = num(r.get(key)), sdv(r, key)
    if math.isnan(v):
        return "--"
    out = fr(v * scale, d)
    if s > 0 and round(s * scale, d) > 0:
        out += r" {\scriptsize$\pm$" + fr(s * scale, d) + "}"
    return out


def esc(s):
    s = str(s)
    for a, b in [("&", r"\&"), ("%", r"\%"), ("_", r"\_"), ("→", r"$\rightarrow$"), ("≠", r"$\neq$")]:
        s = s.replace(a, b)
    return s


def write_tab(name, lines):
    TABLES.mkdir(exist_ok=True)
    (TABLES / name).write_text("\n".join(lines) + "\n\\bottomrule\n", encoding="utf-8")


def tables():
    lines = []
    for r in read("E2_byzantins"):
        faute = "byzantin" if r["faute"] == "byzantine" else "crash"
        lines.append(f"{faute} & {esc(r['proportion'])} & {r['reputation']} & {pm(r, 'taux_finalite_blocs', 1, 100)} & "
                     f"{pm(r, 'blocs_rejetes')} & {fr(r['violations_surete'], 0)} & {pm(r, 'lat_moy_ms')} & "
                     f"{pm(r, 'quarantaines')} & {pm(r, 'detection_ms_moy')} \\\\")
    write_tab("tab_e2.tex", lines)

    write_tab("tab_e3.tex", [
        f"{int(num(r['charge_tx_s']))} & {r['configuration']} & {pm(r, 'tps')} & {pm(r, 'lat_urgence_ms')} & "
        f"{pm(r, 'lat_clinique_ms')} & {pm(r, 'lat_genetique_ms')} & {pm(r, 'msgs_par_tx')} \\\\"
        for r in read("E3_adaptatif_vs_fixe")])

    write_tab("tab_e4.tex", [
        f"{r['phase']} & {fr(r['validateurs'], 0)} & {pm(r, 'taux_finalite_blocs', 1, 100)} & "
        f"{fr(r['violations_surete'], 0)} & {pm(r, 'lat_moy_ms')} & {pm(r, 'lat_p95_ms')} & {pm(r, 'msgs_par_tx')} \\\\"
        for r in read("E4_transitions")])

    write_tab("tab_e5a.tex", [
        f"{fr(r['seuil_risque'], 2)} & {pm(r, 'part_strict', 0, 100)} & {pm(r, 'lat_clinique_ms')} & "
        f"{pm(r, 'lat_consentement_ms')} & {pm(r, 'lat_genetique_ms')} & {pm(r, 'msgs_par_tx')} \\\\"
        for r in read("E5a_seuil_risque")])

    write_tab("tab_e5b.tex", [
        f"{fr(r['attente_max_ms'], 0)} & {pm(r, 'lat_genetique_ms')} & {pm(r, 'lat_clinique_ms')} & "
        f"{pm(r, 'lat_urgence_ms')} & {pm(r, 'msgs_par_tx')} \\\\" for r in read("E5b_attente_strict")])

    write_tab("tab_e5c.tex", [
        f"{fr(r['comite_urgence'], 0)} & {pm(r, 'lat_urgence_ms')} & {pm(r, 'msgs_bloc_urgence')} & "
        f"{pm(r, 'taux_finalite_blocs', 1, 100)} & {fr(r['violations_surete'], 0)} \\\\"
        for r in read("E5c_comite_urgence")])

    write_tab("tab_e5d.tex", [
        f"{fr(r['seuil_quarantaine'], 2)} & {pm(r, 'byz_isoles', 1)} & {pm(r, 'lent_isole', 1)} & "
        f"{pm(r, 'faux_positifs', 1)} & {pm(r, 'detection_ms_moy')} & {pm(r, 'taux_finalite_blocs', 1, 100)} & "
        f"{fr(r['violations_surete'], 0)} \\\\" for r in read("E5d_seuil_quarantaine")])

    write_tab("tab_e6.tex", [
        f"{r['attaquants']} & 1/{r['triche_1_sur']} & {pm(r, 'votes_frauduleux')} & {pm(r, 'detecte', 0, 100)} & "
        f"{pm(r, 'tour_1re_quarantaine', 0)} & {pm(r, 'temps_en_quarantaine', 0, 100)} & "
        f"{pm(r, 'poids_relatif', 0, 100)} & {fr(r['violations_surete'], 0)} \\\\" for r in read("E6_attaque_lente")])

    write_tab("tab_e7.tex", [
        f"{esc(r['attaque'])} & {r['bloquees']}/{r['tentatives']} & {esc(r['mecanisme'])} \\\\"
        for r in read("E7_attaques_domaine")])

    write_tab("tab_e8.tex", [
        f"{r['taille_anneau']} & {pm(r, 'preuve_ms')} & {pm(r, 'verification_ms')} & {r['taille_preuve_octets']} \\\\"
        for r in read("E8_cout_zkp")])

    # gas : rapport hardhat-gas-reporter (exécution des 18 tests)
    gas = ROOT / "contracts" / "gas-report.txt"
    lines = []
    if gas.exists():
        pat = re.compile(r"\|\s+(\w+)\s+·\s+(\w+)\s+·\s+([\d-]+)\s+·\s+([\d-]+)\s+·\s+(\d+)\s+·\s+(\d+)")
        for line in gas.read_text(encoding="utf-8").splitlines():
            m = pat.search(line)
            if m and m.group(2) != "grantRole":
                c, f, mn, mx, avg, calls = m.groups()
                eur = int(avg) * 10e-9 * 3000          # hypothèse : 10 gwei, 1 ETH = 3 000 €
                lines.append(f"{c} & \\texttt{{{f}}} & {fr(avg, 0)} & {mn.replace('-', '--')} & "
                             f"{mx.replace('-', '--')} & {calls} & {fr(eur, 2)} \\\\")
    write_tab("tab_gas.tex", lines)


if __name__ == "__main__":
    fig_e1()
    fig_e2()
    fig_e3()
    fig_e5()
    fig_e6()
    fig_e8()
    tables()
    print("figures et tableaux écrits dans", HERE, "et", TABLES)
