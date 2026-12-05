from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import FormatStrFormatter


HERE = Path(__file__).resolve().parent
DATA = HERE / "combined_12seed_convergence" / "mean_hv_trajectories_12seeds.csv"
OUT = HERE / "combined_12seed_convergence"
METHODS = [
    "BO",
    "Full framework",
    "NSGA-II",
    "SMPSO",
    "GDE3",
    "MOEA-D",
    "qLogEHVI",
    "JES-LB",
    "STAGE-BO",
    "MOBO-OSD",
]
LABELS = {"Full framework": "LLMBO (full framework)"}
COLORS = [
    "#0072B2",
    "#D55E00",
    "#E69F00",
    "#009E73",
    "#56B4E9",
    "#CC79A7",
    "#000000",
    "#A67C00",
    "#332288",
    "#AA4499",
]
STYLES = ["-", "-", "--", "-.", ":", "-", "--", "-.", ":", "--"]


def main() -> None:
    rows_by_method: dict[str, list[dict[str, str]]] = defaultdict(list)
    with DATA.open(newline="", encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream):
            rows_by_method[row["method"]].append(row)

    curves = {}
    for method in METHODS:
        rows = sorted(rows_by_method[method], key=lambda row: int(row["dfn_calls"]))
        if len(rows) != 67:
            raise ValueError(f"{method}: expected 67 cached budget points, got {len(rows)}")
        xs = np.asarray([int(row["dfn_calls"]) for row in rows])
        if not np.array_equal(xs, np.arange(0, 199, 3)):
            raise ValueError(f"{method}: unexpected budget grid")
        curves[method] = {
            "x": xs,
            "mean": np.asarray([float(row["mean_hv"]) for row in rows]),
            "lower": np.asarray([float(row["ci95_pointwise_lower"]) for row in rows]),
            "upper": np.asarray([float(row["ci95_pointwise_upper"]) for row in rows]),
        }

    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Arial", "Liberation Sans", "DejaVu Sans"],
            "font.size": 8,
            "axes.labelsize": 9,
            "axes.titlesize": 9,
            "xtick.labelsize": 8,
            "ytick.labelsize": 8,
            "legend.fontsize": 7,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )
    fig, ax = plt.subplots(figsize=(10.2, 6.2))
    for i, method in enumerate(METHODS):
        c = curves[method]
        proposed = method == "Full framework"
        ax.fill_between(
            c["x"], c["lower"], c["upper"], step="post",
            color=COLORS[i], alpha=0.075 if proposed else 0.035,
            linewidth=0, zorder=1,
        )
        ax.step(
            c["x"], c["mean"], where="post", color=COLORS[i],
            linestyle=STYLES[i], linewidth=2.6 if proposed else (1.6 if method == "BO" else 1.2),
            label=LABELS.get(method, method),
            zorder=5 if proposed else (4 if method == "BO" else 2),
        )

    ax.axvline(48, color="#555555", linestyle=":", linewidth=0.9, zorder=1)
    ax.set_xlim(0, 198)
    ax.set_ylim(0, 1.0)
    ax.set_xticks([0, 48, 78, 108, 138, 168, 198])
    ax.set_yticks(np.arange(0, 1.01, 0.2))
    ax.set_xlabel("Cumulative DFN solver calls")
    ax.set_ylabel("Cumulative HV")
    ax.set_title("Convergence across 12 paired seeds", loc="left", pad=7)
    ax.grid(axis="y", color="#D9DDE2", linewidth=0.55)
    ax.spines["left"].set_color("#8B929A")
    ax.spines["bottom"].set_color("#8B929A")
    ax.tick_params(length=3, color="#666666")
    ax.text(49, 0.035, "48-call breakpoint", fontsize=7, color="#555555", va="bottom")

    x = curves["Full framework"]["x"]
    mask = x >= 48
    y_low = min(float(curves[m]["lower"][mask].min()) for m in METHODS)
    y_high = max(float(curves[m]["upper"][mask].max()) for m in METHODS)
    padding = max(0.006, (y_high - y_low) * 0.06)
    inset_bottom = max(0.0, y_low - padding)
    inset_top = min(1.0, y_high + padding)
    inset = ax.inset_axes([0.41, 0.06, 0.56, 0.49])
    for i, method in enumerate(METHODS):
        c = curves[method]
        proposed = method == "Full framework"
        inset.fill_between(
            c["x"], c["lower"], c["upper"], step="post",
            color=COLORS[i], alpha=0.07 if proposed else 0.03,
            linewidth=0, zorder=1,
        )
        inset.step(
            c["x"], c["mean"], where="post", color=COLORS[i],
            linestyle=STYLES[i], linewidth=2.0 if proposed else (1.35 if method == "BO" else 1.05),
            zorder=5 if proposed else (4 if method == "BO" else 2),
        )
    inset.set_xlim(48, 198)
    inset.set_ylim(inset_bottom, inset_top)
    inset.set_xticks([48, 78, 108, 138, 168, 198])
    inset.yaxis.set_major_formatter(FormatStrFormatter("%.3f"))
    inset.set_title("Expanded view after 48 calls", loc="left", fontsize=8, pad=3)
    inset.grid(axis="y", color="#D9DDE2", linewidth=0.45)
    inset.set_facecolor("white")
    inset.patch.set_alpha(0.97)
    for spine in inset.spines.values():
        spine.set_color("#777777")
        spine.set_linewidth(0.8)
    inset.tick_params(labelsize=6.5, length=2)

    handles, labels = ax.get_legend_handles_labels()
    fig.legend(
        handles, labels, loc="lower center", ncol=5, frameon=False,
        bbox_to_anchor=(0.5, 0.075), columnspacing=1.2, handlelength=2.0,
    )
    fig.text(
        0.5, 0.025,
        "Lines: mean over 12 paired seeds; shaded bands: pointwise 95% percentile-bootstrap CI (20,000 resamples).",
        ha="center", fontsize=7,
    )
    fig.subplots_adjust(left=0.085, right=0.985, top=0.92, bottom=0.20)
    fig.savefig(OUT / "hv_convergence_all_methods_12seeds_single_axes.png", dpi=600, bbox_inches="tight", facecolor="white")
    fig.savefig(OUT / "hv_convergence_all_methods_12seeds_single_axes.pdf", bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"Saved the single-axes comparison to {OUT}")


if __name__ == "__main__":
    main()
