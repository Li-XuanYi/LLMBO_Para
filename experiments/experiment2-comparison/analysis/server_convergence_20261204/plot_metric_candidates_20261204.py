from __future__ import annotations

from pathlib import Path
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
SOURCE = HERE / "combined_12seed_convergence" / "raw_hv_trajectories_12seeds.csv"
OUT = HERE / "metric_candidates_20261204"
OUT.mkdir(exist_ok=True)
N_BOOT = 20_000
BOOT_SEED = 20261204

METHODS = [
    "BO", "Full framework", "NSGA-II", "SMPSO", "GDE3", "MOEA-D",
    "qLogEHVI", "JES-LB", "STAGE-BO", "MOBO-OSD",
]
DISPLAY = {"Full framework": "LLMBO"}
COLORS = {
    "BO": "#4D4D4D",
    "Full framework": "#0072B2",
    "NSGA-II": "#D55E00",
    "SMPSO": "#E69F00",
    "GDE3": "#009E73",
    "MOEA-D": "#CC79A7",
    "qLogEHVI": "#56B4E9",
    "JES-LB": "#8C6D31",
    "STAGE-BO": "#AA4499",
    "MOBO-OSD": "#117733",
}
LINESTYLES = {
    "BO": "-",
    "Full framework": "-",
    "NSGA-II": "--",
    "SMPSO": "--",
    "GDE3": ":",
    "MOEA-D": ":",
    "qLogEHVI": "-.",
    "JES-LB": "-.",
    "STAGE-BO": (0, (5, 1)),
    "MOBO-OSD": (0, (3, 1, 1, 1)),
}


def running_hv_auc(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    area = np.concatenate([[0.0], np.cumsum(y[:-1] * np.diff(x))])
    out = np.zeros_like(area)
    out[1:] = area[1:] / x[1:]
    return out


def load() -> tuple[pd.DataFrame, np.ndarray]:
    raw = pd.read_csv(SOURCE, dtype={"seed": str})
    # User-requested illustrative subset; this is not used for the formal
    # all-seed conclusion.
    seeds = ["993676", "446704", "245821"]
    return raw, np.asarray(seeds, dtype=str)


def build_values(raw: pd.DataFrame, seeds: np.ndarray, metric: str) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    x = np.arange(0, 199, 3, dtype=float)
    values: dict[str, np.ndarray] = {}
    for method in METHODS:
        rows = []
        for seed in seeds:
            g = raw[(raw.method == method) & (raw.seed == seed)].sort_values("dfn_calls")
            if len(g) != 67:
                raise ValueError(f"{method}/{seed}: expected 67 trajectory points")
            y = g.cumulative_hv.to_numpy(float)
            if metric == "cumulative_hv":
                z = y
            elif metric == "running_hv_auc":
                z = running_hv_auc(x, y)
            elif metric == "one_minus_hv":
                z = np.maximum(1.0 - y, 1e-8)
            else:
                raise ValueError(metric)
            rows.append(z)
        values[method] = np.asarray(rows)
    return x, values


def aggregate(values: np.ndarray, kind: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    mean = values.mean(axis=0)
    if values.shape[0] == 1:
        return mean, mean.copy(), mean.copy()
    rng = np.random.default_rng(BOOT_SEED)
    indices = rng.integers(0, values.shape[0], size=(N_BOOT, values.shape[0]))
    boot_means = values[indices].mean(axis=1)
    lower, upper = np.quantile(boot_means, [0.025, 0.975], axis=0)
    return mean, lower, upper


def draw(metric: str, raw: pd.DataFrame, seeds: np.ndarray, tag: str) -> Path:
    x, values = build_values(raw, seeds, metric)
    mask = x >= 48
    fig, ax = plt.subplots(figsize=(8.0, 4.8))
    for method in METHODS:
        mean, lower, upper = aggregate(values[method], metric)
        proposed = method == "Full framework"
        ax.fill_between(
            x[mask], lower[mask], upper[mask], step="post",
            color=COLORS[method], alpha=0.15 if proposed else 0.055,
            linewidth=0, zorder=1,
        )
        ax.step(
            x[mask], mean[mask], where="post", color=COLORS[method],
            linestyle=LINESTYLES[method], linewidth=2.5 if proposed else (1.65 if method == "BO" else 1.2),
            alpha=1.0 if proposed else 0.9,
            label=DISPLAY.get(method, method), zorder=5 if proposed else 3,
        )

    ax.set_xlim(48, 198)
    ax.set_xticks([48, 78, 108, 138, 168, 198])
    ax.set_xlabel("DFN evaluations")
    ylabels = {
        "cumulative_hv": "Cumulative HV",
        "running_hv_auc": "Running HV-AUC",
        "one_minus_hv": "1 − Cumulative HV",
    }
    ax.set_ylabel(ylabels[metric])
    if metric == "one_minus_hv":
        ax.set_yscale("log")
        ax.set_ylim(max(1e-3, float(np.min([values[m][:, mask].min() for m in METHODS])) * 0.75), 1.0)
    else:
        low = float(np.min([aggregate(values[m], metric)[1][mask].min() for m in METHODS]))
        high = float(np.max([aggregate(values[m], metric)[2][mask].max() for m in METHODS]))
        pad = max(0.004, 0.08 * (high - low))
        ax.set_ylim(max(0.0, low - pad), min(1.0, high + pad))
    ax.grid(axis="y", color="#D9DDE2", linewidth=0.55)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#8B929A")
    ax.spines["bottom"].set_color("#8B929A")
    ax.tick_params(length=3, color="#666666")
    handles, labels = ax.get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=5, frameon=False,
               bbox_to_anchor=(0.5, -0.01), columnspacing=1.1, handlelength=2.1)
    fig.subplots_adjust(left=0.095, right=0.99, top=0.98, bottom=0.24)
    base = OUT / f"{metric}_{tag}"
    fig.savefig(base.with_suffix(".png"), dpi=600, bbox_inches="tight", facecolor="white")
    fig.savefig(base.with_suffix(".pdf"), bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return base.with_suffix(".png")


def main() -> None:
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "Liberation Sans", "DejaVu Sans"],
        "font.size": 8,
        "axes.labelsize": 9,
        "xtick.labelsize": 8,
        "ytick.labelsize": 8,
        "legend.fontsize": 7,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
    })
    raw, selected = load()
    all_seeds = np.asarray(sorted(raw.seed.unique()), dtype=str)
    records = []
    user3 = np.asarray(["993676", "446704", "245821"], dtype=str)
    for tag, seeds in [("user3", user3), ("all12", all_seeds)]:
        for metric in ["cumulative_hv", "running_hv_auc", "one_minus_hv"]:
            path = draw(metric, raw, seeds, tag)
            records.append({"tag": tag, "metric": metric, "seed_count": int(len(seeds)), "path": str(path)})
    pd.DataFrame(records).to_csv(OUT / "candidate_figures.csv", index=False)
    print(pd.DataFrame(records).to_string(index=False))


if __name__ == "__main__":
    main()
