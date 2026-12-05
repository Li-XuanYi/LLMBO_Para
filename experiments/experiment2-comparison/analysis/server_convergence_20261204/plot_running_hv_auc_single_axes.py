from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import FormatStrFormatter


HERE = Path(__file__).resolve().parent
SOURCE = HERE / "combined_12seed_convergence" / "raw_hv_trajectories_12seeds.csv"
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
N_BOOT = 20_000
RNG_SEED = 20261204


def running_hv_auc(group: pd.DataFrame) -> np.ndarray:
    """Normalized left-step area under cumulative HV up to each budget."""
    x = group["dfn_calls"].to_numpy(dtype=float)
    y = group["cumulative_hv"].to_numpy(dtype=float)
    if not np.array_equal(x, np.arange(0.0, 199.0, 3.0)):
        raise ValueError("Unexpected budget grid")
    area = np.concatenate([[0.0], np.cumsum(y[:-1] * np.diff(x))])
    out = np.zeros_like(area)
    out[1:] = area[1:] / x[1:]
    return out


def load_curves() -> dict[str, dict[str, np.ndarray]]:
    raw = pd.read_csv(SOURCE, dtype={"seed": str})
    curves: dict[str, dict[str, np.ndarray]] = {}
    for method in METHODS:
        values = []
        seeds = []
        for seed, group in raw[raw["method"] == method].groupby("seed", sort=True):
            group = group.sort_values("dfn_calls")
            if len(group) != 67:
                raise ValueError(f"{method}/{seed}: expected 67 points")
            values.append(running_hv_auc(group))
            seeds.append(seed)
        curves[method] = {
            "x": np.arange(0, 199, 3, dtype=float),
            "values": np.asarray(values, dtype=float),
            "seeds": np.asarray(seeds, dtype=str),
        }
    return curves


def bootstrap_band(values: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    mean = values.mean(axis=0)
    rng = np.random.default_rng(RNG_SEED)
    indices = rng.integers(0, values.shape[0], size=(N_BOOT, values.shape[0]))
    boot_means = values[indices].mean(axis=1)
    lower, upper = np.percentile(boot_means, [2.5, 97.5], axis=0)
    return mean, lower, upper


def main() -> None:
    curves = load_curves()
    stats = {method: bootstrap_band(curves[method]["values"]) for method in METHODS}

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
        mean, lower, upper = stats[method]
        proposed = method == "Full framework"
        ax.fill_between(
            curves[method]["x"], lower, upper, step="post",
            color=COLORS[i], alpha=0.075 if proposed else 0.035,
            linewidth=0, zorder=1,
        )
        ax.step(
            curves[method]["x"], mean, where="post", color=COLORS[i],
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
    ax.set_ylabel("Running HV-AUC")
    ax.set_title("Budget-normalized convergence across 12 paired seeds", loc="left", pad=7)
    ax.grid(axis="y", color="#D9DDE2", linewidth=0.55)
    ax.spines["left"].set_color("#8B929A")
    ax.spines["bottom"].set_color("#8B929A")
    ax.tick_params(length=3, color="#666666")
    ax.text(49, 0.035, "48-call breakpoint", fontsize=7, color="#555555", va="bottom")

    x = curves["Full framework"]["x"]
    mask = x >= 48
    y_low = min(float(stats[m][1][mask].min()) for m in METHODS)
    y_high = max(float(stats[m][2][mask].max()) for m in METHODS)
    padding = max(0.006, (y_high - y_low) * 0.06)
    inset_bottom = max(0.0, y_low - padding)
    inset_top = min(1.0, y_high + padding)
    inset = ax.inset_axes([0.41, 0.06, 0.56, 0.49])
    for i, method in enumerate(METHODS):
        mean, lower, upper = stats[method]
        proposed = method == "Full framework"
        inset.fill_between(
            x, lower, upper, step="post", color=COLORS[i],
            alpha=0.07 if proposed else 0.03, linewidth=0, zorder=1,
        )
        inset.step(
            x, mean, where="post", color=COLORS[i], linestyle=STYLES[i],
            linewidth=2.0 if proposed else (1.35 if method == "BO" else 1.05),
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
    fig.legend(handles, labels, loc="lower center", ncol=5, frameon=False,
               bbox_to_anchor=(0.5, 0.075), columnspacing=1.2, handlelength=2.0)
    fig.text(
        0.5, 0.025,
        "Lines: mean over 12 paired seeds; shaded bands: pointwise 95% percentile-bootstrap CI (20,000 resamples).",
        ha="center", fontsize=7,
    )
    fig.text(
        0.5, 0.010,
        "Running HV-AUC is the normalized area under the cumulative-HV trajectory up to the current budget; higher is better.",
        ha="center", fontsize=7,
    )
    fig.subplots_adjust(left=0.085, right=0.985, top=0.92, bottom=0.225)
    fig.savefig(OUT / "running_hv_auc_convergence_all_methods_12seeds_single_axes.png",
                dpi=600, bbox_inches="tight", facecolor="white")
    fig.savefig(OUT / "running_hv_auc_convergence_all_methods_12seeds_single_axes.pdf",
                bbox_inches="tight", facecolor="white")
    plt.close(fig)

    means = {m: float(stats[m][0][-1]) for m in METHODS}
    print(pd.Series(means).sort_values(ascending=False).to_string())
    print(f"Saved to {OUT}")


if __name__ == "__main__":
    main()
