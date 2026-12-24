"""Génère les figures du rapport à partir des CSV de node/experiments/results.

    python rapport/figures/make_figures.py
"""
from __future__ import annotations

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
RES = HERE.parents[1] / "node" / "experiments" / "results"

# Palette catégorielle validée (ordre fixe) + encres de texte
S1, S2, S3 = "#257de0", "#f47230", "#00b894"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK,
    "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
    "legend.frameon": False, "savefig.bbox": "tight",
})


def read(name):
    with open(RES / f"{name}.csv", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def num(x):
    return float(x) if x not in ("", None) else float("nan")


def fig_e1():
    rows = read("E1_charge_progressive")
    load = [num(r["charge_tx_s"]) for r in rows]
    # latence par classe
    fig, ax = plt.subplots(figsize=(5.2, 3.0))
    for key, label, color in [("lat_urgence_ms", "Urgence", S1), ("lat_clinique_ms", "Clinique", S2),
                              ("lat_genetique_ms", "Génétique", S3)]:
        ys = [num(r[key]) for r in rows]
        ax.plot(load, ys, color=color, lw=2, marker="o", ms=4, label=label)
    ax.set_xscale("log", base=2)
    ax.set_yscale("log")
    ax.set_yticks([100, 200, 400, 800], ["100", "200", "400", "800"])
    ax.set_xticks(load, [str(int(x)) for x in load])
    ax.minorticks_off()
    ax.set_xlabel("Charge soumise (tx/s, arrivées de Poisson)")
    ax.set_ylabel("Latence de finalité moyenne (ms)")
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper left")
    fig.savefig(HERE / "fig_e1_latence.pdf")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(5.2, 2.8))
    tps = [num(r["tps"]) for r in rows]
    ax.plot(load, load, color=INK2, lw=1, ls="--", label="Débit idéal (= charge)")
    ax.plot(load, tps, color=S1, lw=2, marker="o", ms=4, label="Débit mesuré")
    for x, y in zip(load, tps):
        ax.annotate(f"{y:.0f}", (x, y), textcoords="offset points", xytext=(7, -9), ha="left",
                    color=INK, fontsize=8)
    ax.set_xscale("log", base=2)
    ax.set_yscale("log", base=2)
    ax.set_xticks(load, [str(int(x)) for x in load])
    ax.set_yticks(load, [str(int(x)) for x in load])
    ax.minorticks_off()
    ax.set_xlabel("Charge soumise (tx/s)")
    ax.set_ylabel("Transactions finalisées / s")
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper left")
    fig.savefig(HERE / "fig_e1_debit.pdf")
    plt.close(fig)


def fig_e2():
    rows = [r for r in read("E2_byzantins") if r["faute"] == "byzantine"]
    cats = ["0 %", "10 %", "20 %", "33 %"]
    val = {(r["proportion"], r["reputation"]): 100 * num(r["taux_finalite_blocs"]) for r in rows}
    fig, ax = plt.subplots(figsize=(5.2, 2.9))
    w = 0.36
    xs = range(len(cats))
    for k, (rep, label, color) in enumerate([("oui", "Avec réputation (CMC)", S1),
                                             ("non", "Sans réputation", S2)]):
        ys = [val[(c, rep)] for c in cats]
        pos = [x + (k - 0.5) * (w + 0.02) for x in xs]
        bars = ax.bar(pos, ys, width=w, color=color, label=label)
        for b, y in zip(bars, ys):
            ax.text(b.get_x() + b.get_width() / 2, y + 1.2, f"{y:.0f}", ha="center", va="bottom",
                    fontsize=8, color=INK)
    ax.set_xticks(list(xs), cats)
    ax.set_xlabel("Proportion de validateurs byzantins (10 validateurs)")
    ax.set_ylabel("Blocs finalisés (%)")
    ax.set_ylim(0, 112)
    ax.grid(axis="x", visible=False)
    ax.legend(loc="lower left", ncol=2, bbox_to_anchor=(0, 1.0))
    fig.savefig(HERE / "fig_e2_finalite.pdf")
    plt.close(fig)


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
            pos = [x + (k - 1) * (w + 0.02) for x in range(len(classes))]
            ax.bar(pos, ys, width=w, color=color, label=label)
        ax.set_xticks(range(len(classes)), [n for _, n in classes])
        ax.set_title(f"{int(float(load))} tx/s", fontsize=9, color=INK)
        ax.grid(axis="x", visible=False)
    axes[0].set_ylabel("Latence moyenne (ms)")
    axes[0].legend(loc="lower left", ncol=3, bbox_to_anchor=(0, 1.08))
    fig.savefig(HERE / "fig_e3_latences.pdf")
    plt.close(fig)


def fr(x, d=1):
    """Nombre au format français (virgule décimale)."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return "--"
    return f"{v:.{d}f}".replace(".", "{,}")


def tables():
    out = HERE.parent / "tables"
    out.mkdir(exist_ok=True)
    # E2
    lines = []
    for r in read("E2_byzantins"):
        faute = "byzantin" if r["faute"] == "byzantine" else "crash"
        lines.append(f"{faute} & {r['proportion'].replace('%', '\\%')} & {r['reputation']} & "
                     f"{fr(100 * float(r['taux_finalite_blocs']))} & {r['blocs_rejetes']} & {r['violations_surete']} & "
                     f"{fr(r['lat_moy_ms'])} & {r['quarantaines']} & {fr(r['detection_ms_moy'])} \\\\")
    (out / "tab_e2.tex").write_text("\n".join(lines) + "\n\\bottomrule\n", encoding="utf-8")
    # E3
    lines = []
    for r in read("E3_adaptatif_vs_fixe"):
        lines.append(f"{int(float(r['charge_tx_s']))} & {r['configuration']} & {fr(r['tps'])} & "
                     f"{fr(r['lat_urgence_ms'])} & {fr(r['lat_clinique_ms'])} & {fr(r['lat_genetique_ms'])} & "
                     f"{fr(r['msgs_par_tx'])} \\\\")
    (out / "tab_e3.tex").write_text("\n".join(lines) + "\n\\bottomrule\n", encoding="utf-8")
    # E4
    lines = []
    for r in read("E4_transitions"):
        lines.append(f"{r['phase']} & {r['validateurs']} & {fr(100 * float(r['taux_finalite_blocs']))} & "
                     f"{r['violations_surete']} & {fr(r['lat_moy_ms'])} & {fr(r['lat_p95_ms'])} & "
                     f"{fr(r['msgs_par_tx'])} \\\\")
    (out / "tab_e4.tex").write_text("\n".join(lines) + "\n\\bottomrule\n", encoding="utf-8")


if __name__ == "__main__":
    fig_e1()
    fig_e2()
    fig_e3()
    tables()
    print("figures écrites dans", HERE)
