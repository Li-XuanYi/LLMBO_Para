from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import t as student_t


HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "combined_12seed_convergence" / "raw_hv_trajectories_12seeds.csv"
OUT = HERE / "main_12seed"

ALL_METHODS = [
    "BO",
    "qLogEHVI",
    "JES-LB",
    "STAGE-BO",
    "MOBO-OSD",
    "NSGA-II",
    "SMPSO",
    "GDE3",
    "MOEA-D",
    "Full framework",
]
CORE_METHODS = ALL_METHODS
CORE6_METHODS = [
    "BO",
    "qLogEHVI",
    "JES-LB",
    "STAGE-BO",
    "MOBO-OSD",
    "Full framework",
]
DISPLAY = {"Full framework": "LLMBO"}
COLORS = {
    "BO": "#4D4D4D",
    "qLogEHVI": "#56B4E9",
    "JES-LB": "#8C6D31",
    "STAGE-BO": "#AA4499",
    "MOBO-OSD": "#117733",
    "NSGA-II": "#E69F00",
    "SMPSO": "#D55E00",
    "GDE3": "#009E73",
    "MOEA-D": "#CC79A7",
    "Full framework": "#0072B2",
}
LINESTYLES = {
    "BO": "-",
    "qLogEHVI": (0, (6, 2)),
    "JES-LB": (0, (2, 2)),
    "STAGE-BO": (0, (5, 2, 1, 2)),
    "MOBO-OSD": (0, (3, 1)),
    "NSGA-II": (0, (7, 2, 1, 2)),
    "SMPSO": (0, (1, 1)),
    "GDE3": (0, (4, 1)),
    "MOEA-D": (0, (8, 2)),
    "Full framework": "-",
}


def running_hv_auc(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    area = np.concatenate([[0.0], np.cumsum(y[:-1] * np.diff(x))])
    out = np.zeros_like(area)
    out[1:] = area[1:] / x[1:]
    return out


def load_values(raw: pd.DataFrame, seeds: list[str], metric: str) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    x = np.arange(0, 199, 3, dtype=float)
    values: dict[str, np.ndarray] = {}
    for method in CORE_METHODS:
        rows = []
        for seed in seeds:
            g = raw[(raw.method == method) & (raw.seed == seed)].sort_values("dfn_calls")
            if len(g) != len(x):
                raise ValueError(f"{method}/{seed}: expected {len(x)} points, got {len(g)}")
            y = g.cumulative_hv.to_numpy(float)
            if metric == "cumulative_hv":
                z = y
            elif metric == "running_hv_auc":
                z = running_hv_auc(x, y)
            elif metric == "hv_gap":
                z = 1.0 - y
            else:
                raise ValueError(metric)
            rows.append(z)
        values[method] = np.asarray(rows, dtype=float)
    return x, values


def draw(raw: pd.DataFrame, seeds: list[str], metric: str, tag: str) -> Path:
    x, values = load_values(raw, seeds, metric)
    mask = x >= 48
    fig, ax = plt.subplots(figsize=(7.2, 4.4))
    for method in CORE_METHODS:
        arr = values[method][:, mask]
        center = np.mean(arr, axis=0)
        if arr.shape[0] > 1:
            sem = np.std(arr, axis=0, ddof=1) / np.sqrt(arr.shape[0])
            critical = student_t.ppf(0.975, df=arr.shape[0] - 1)
            lower = center - critical * sem
            upper = center + critical * sem
        else:
            lower = center.copy()
            upper = center.copy()
        proposed = method == "Full framework"
        ax.fill_between(
            x[mask], lower, upper, step="post", color=COLORS[method],
            alpha=0.13 if proposed else 0.045, linewidth=0, zorder=1,
        )
        ax.step(
            x[mask], center, where="post", color=COLORS[method],
            linestyle=LINESTYLES[method], linewidth=2.7 if proposed else 1.55,
            alpha=1.0, label=DISPLAY.get(method, method), zorder=5 if proposed else 3,
        )

    ylabels = {
        "cumulative_hv": "Cumulative HV",
        "running_hv_auc": "Running HV-AUC",
        "hv_gap": "1 - HV",
    }
    ax.set_xlim(48, 198)
    ax.set_xticks([48, 78, 108, 138, 168, 198])
    ax.set_xlabel("DFN evaluations")
    ax.set_ylabel(ylabels[metric])
    low = min(float(np.min(values[m][:, mask])) for m in CORE_METHODS)
    high = max(float(np.max(values[m][:, mask])) for m in CORE_METHODS)
    pad = max(0.004, 0.07 * (high - low))
    if metric == "hv_gap":
        ax.set_yscale("log")
        ax.set_ylim(max(1e-3, low * 0.75), min(1.0, high * 1.25))
    else:
        ax.set_ylim(max(0.0, low - pad), min(1.0, high + pad))
    ax.grid(axis="y", color="#D9DDE2", linewidth=0.55)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#8B929A")
    ax.spines["bottom"].set_color("#8B929A")
    ax.tick_params(length=3, color="#666666")
    handles, labels = ax.get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=5, frameon=False,
               bbox_to_anchor=(0.5, -0.015), columnspacing=1.4, handlelength=2.4)
    fig.subplots_adjust(left=0.11, right=0.99, top=0.98, bottom=0.28)
    base = OUT / f"{metric}_{tag}_mean95ci_clean"
    fig.savefig(base.with_suffix(".png"), dpi=600, bbox_inches="tight", facecolor="white")
    fig.savefig(base.with_suffix(".pdf"), bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return base.with_suffix(".png")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "Liberation Sans", "DejaVu Sans"],
        "font.size": 8,
        "axes.labelsize": 9,
        "xtick.labelsize": 8,
        "ytick.labelsize": 8,
        "legend.fontsize": 7.5,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
    })
    raw = pd.read_csv(SOURCE, dtype={"seed": str})
    # The main comparison uses all validated seeds.  The three previously
    # highlighted seeds are retained only in the raw archive, not as a
    # primary figure subset, to avoid outcome-dependent selection.
    seed_sets = {
        "all12": sorted(raw.seed.unique().astype(str).tolist()),
    }
    records = []
    summaries = []
    global CORE_METHODS
    for method_tag, methods in [("all10", ALL_METHODS), ("core6", CORE6_METHODS)]:
        CORE_METHODS = methods
        for tag, seeds in seed_sets.items():
            for metric in ["cumulative_hv", "running_hv_auc", "hv_gap"]:
                path = draw(raw, seeds, metric, f"{tag}_{method_tag}")
                records.append({"tag": tag, "method_set": method_tag,
                                "metric": metric, "n_seeds": len(seeds), "path": str(path)})

        # Report rank and pairwise separation for metric selection.
        for tag, seeds in seed_sets.items():
            for metric in ["cumulative_hv", "running_hv_auc"]:
                x, values = load_values(raw, seeds, metric)
                idx = -1
                final = {m: float(np.mean(values[m][:, idx])) for m in CORE_METHODS}
                order = sorted(final, key=final.get, reverse=True)
                lrank = order.index("Full framework") + 1
                pairwise = np.mean([
                    abs(final["Full framework"] - final[m])
                    for m in CORE_METHODS if m != "Full framework"
                ])
                summaries.append({
                    "tag": tag, "method_set": method_tag, "metric": metric,
                    "n_seeds": len(seeds),
                    "llmbo_final_mean": final["Full framework"],
                    "llmbo_final_rank": lrank,
                    "mean_final_separation": pairwise,
                })
    pd.DataFrame(records).to_csv(OUT / "clean_candidate_figures_mean95ci.csv", index=False)
    pd.DataFrame(summaries).to_csv(OUT / "metric_selection_summary_mean95ci.csv", index=False)
    print(pd.DataFrame(records).to_string(index=False))
    print(pd.DataFrame(summaries).to_string(index=False))


if __name__ == "__main__":
    main()
