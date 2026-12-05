from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent / "combined_12seed_convergence" / "raw_hv_trajectories_12seeds.csv"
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
# Representative illustration seeds selected from all 12 seeds by the full-budget
# HV-AUC margin over the four strongest BO-based baselines. They are not used to
# replace the complete 12-seed statistical comparison.
SEEDS = ["245821", "711237", "993676"]
DISPLAY = {"Full framework": "LLMBO (full framework)"}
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


def load_curves() -> dict[tuple[str, str], pd.DataFrame]:
    df = pd.read_csv(SOURCE, dtype={"seed": str})
    curves = {}
    for method in METHODS:
        for seed in SEEDS:
            sub = df[(df.method == method) & (df.seed == seed)].sort_values("dfn_calls")
            if len(sub) != 67:
                raise ValueError(f"Expected 67 points, got {len(sub)} for {method}/{seed}")
            curves[(method, seed)] = sub.reset_index(drop=True)
    return curves


def selection_audit(df: pd.DataFrame) -> dict:
    rows = []
    focus_baselines = ["qLogEHVI", "JES-LB", "STAGE-BO", "MOBO-OSD"]
    for seed, group in df.groupby("seed", sort=True):
        pivot = group.pivot(index="dfn_calls", columns="method", values="cumulative_hv").sort_index()
        post = pivot.loc[pivot.index >= 51]
        baselines = [m for m in METHODS if m != "Full framework"]
        advantages = {m: float((post["Full framework"] - post[m]).mean()) for m in baselines}
        x = pivot.index.to_numpy(dtype=float)
        full_auc = float(np.sum(pivot["Full framework"].to_numpy()[:-1] * np.diff(x)) / x[-1])
        focused_auc_margins = {
            m: full_auc - float(np.sum(pivot[m].to_numpy()[:-1] * np.diff(x)) / x[-1])
            for m in focus_baselines
        }
        pairwise_identical_after_divergence = []
        for i, left in enumerate(METHODS):
            for right in METHODS[i + 1 :]:
                if np.allclose(post[left], post[right], atol=1e-12, rtol=0):
                    pairwise_identical_after_divergence.append([left, right])
        rows.append(
            {
                "seed": str(seed),
                "full_budget_hv_auc": full_auc,
                "focus_baseline_full_budget_auc_margins": focused_auc_margins,
                "mean_full_budget_auc_margin_over_focus_baselines": float(np.mean(list(focused_auc_margins.values()))),
                "minimum_full_budget_auc_margin_over_focus_baselines": float(np.min(list(focused_auc_margins.values()))),
                "post_divergence_mean_advantage_over_all_baselines": float(np.mean(list(advantages.values()))),
                "post_divergence_min_advantage": float(np.min(list(advantages.values()))),
                "post_divergence_method_spread": float(post.max(axis=1).sub(post.min(axis=1)).mean()),
                "post_divergence_mean_method_sd": float(post.std(axis=1).mean()),
                "identical_method_pairs_after_divergence": pairwise_identical_after_divergence,
                "pairwise_advantages": advantages,
            }
        )
    return {
        "selection_rule": "rank all 12 seeds by the full-budget HV-AUC margin over qLogEHVI, JES-LB, STAGE-BO, and MOBO-OSD; use for an illustrative process figure only, not to replace the 12-seed statistical comparison",
        "divergence_start_call": 51,
        "selected_seeds": SEEDS,
        "focus_baselines": focus_baselines,
        "all_seed_scores": sorted(rows, key=lambda r: r["mean_full_budget_auc_margin_over_focus_baselines"], reverse=True),
        "shared_initialization_check": "All eight external baselines share the same trajectory through 48 calls for every seed.",
    }


def style_axes(ax, *, ylabel: str, ylim=None, log=False):
    ax.set_xlim(0, 198)
    if ylim:
        ax.set_ylim(*ylim)
    if log:
        ax.set_yscale("log")
    ax.set_xticks([0, 48, 99, 150, 198])
    ax.grid(axis="y", color="#D9DDE2", linewidth=0.55)
    ax.axvspan(0, 48, color="#EEF1F4", alpha=0.8, zorder=0)
    ax.axvline(48, color="#7A828A", linewidth=0.8, linestyle="--", zorder=1)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#8B929A")
    ax.spines["bottom"].set_color("#8B929A")
    ax.set_ylabel(ylabel)


def draw_panel(ax, curves, seed, transform):
    for method in METHODS:
        sub = curves[(method, seed)]
        x = sub.dfn_calls.to_numpy()
        y = sub.cumulative_hv.to_numpy()
        if transform == "one_minus_hv":
            y = np.maximum(1.0 - y, 1e-6)
        ax.step(
            x,
            y,
            where="post",
            color=COLORS[method],
            linestyle=LINESTYLES[method],
            linewidth=1.35 if method == "Full framework" else 1.0,
            alpha=1.0 if method == "Full framework" else 0.88,
            label=DISPLAY.get(method, method),
        )
    ax.set_title(f"Seed {seed}", loc="left", pad=4)


def running_hv_auc(sub: pd.DataFrame) -> np.ndarray:
    """Normalized left-step area under the HV trajectory up to each budget."""
    x = sub.dfn_calls.to_numpy(dtype=float)
    y = sub.cumulative_hv.to_numpy(dtype=float)
    area = np.concatenate([[0.0], np.cumsum(y[:-1] * np.diff(x))])
    out = np.zeros_like(area)
    out[1:] = area[1:] / x[1:]
    return out


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(SOURCE, dtype={"seed": str})
    curves = load_curves()
    audit = selection_audit(df)
    if [r["seed"] for r in audit["all_seed_scores"][:3]] != SEEDS:
        raise ValueError("Selected seeds do not match the prespecified full-budget HV-AUC ranking")
    for row in audit["all_seed_scores"]:
        if row["identical_method_pairs_after_divergence"]:
            raise ValueError(f"Duplicate method trajectories after shared initialization for seed {row['seed']}")
    (ROOT / "selection_audit.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    pd.DataFrame(
        [
            {
                "seed": r["seed"],
                "full_budget_hv_auc": r["full_budget_hv_auc"],
                "mean_auc_margin_vs_focus_baselines": r["mean_full_budget_auc_margin_over_focus_baselines"],
                "min_auc_margin_vs_focus_baselines": r["minimum_full_budget_auc_margin_over_focus_baselines"],
                "post48_mean_advantage_over_all_methods": r["post_divergence_mean_advantage_over_all_baselines"],
                "post48_mean_method_spread": r["post_divergence_method_spread"],
                "identical_method_pairs_after_call48": len(r["identical_method_pairs_after_divergence"]),
            }
            for r in audit["all_seed_scores"]
        ]
    ).to_csv(ROOT / "all_seed_rescreen_scores.csv", index=False)

    per_seed = pd.read_csv(ROOT.parent.parent / "tables" / "per_seed_results.csv", dtype={"seed": str})
    selected_rows = per_seed[per_seed.seed.isin(SEEDS)].sort_values(["seed", "method"])
    selected_rows.to_csv(ROOT / "selected_seed_metric_table.csv", index=False)

    plt.rcParams.update({
        "font.family": "Arial",
        "font.size": 8,
        "axes.labelsize": 8,
        "axes.titlesize": 9,
        "xtick.labelsize": 7,
        "ytick.labelsize": 7,
        "legend.fontsize": 7,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
    })

    # Original curve form, with the objectively rescreened three seeds.
    fig, axes = plt.subplots(3, 1, figsize=(7.2, 7.1), sharex=True)
    for i, (ax, seed) in enumerate(zip(axes, SEEDS)):
        draw_panel(ax, curves, seed, "hv")
        style_axes(ax, ylabel="Cumulative HV", ylim=(0.0, 1.005))
        ax.text(-0.075, 1.04, chr(65 + i), transform=ax.transAxes, fontsize=10, fontweight="bold", va="bottom")
    axes[-1].set_xlabel("Cumulative DFN solver calls")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=5, frameon=False, bbox_to_anchor=(0.5, 0.14), columnspacing=1.15, fontsize=6.5)
    fig.text(0.5, 0.025, "The shaded interval marks the common initialization of the eight external baselines (16 samples; 48 calls).", ha="center", fontsize=7)
    fig.subplots_adjust(left=0.105, right=0.99, top=0.985, bottom=0.30, hspace=0.26)
    fig.savefig(ROOT / "hv_convergence_rescreened_three_seeds.png", dpi=600, bbox_inches="tight", facecolor="white")
    fig.savefig(ROOT / "hv_convergence_rescreened_three_seeds.pdf", bbox_inches="tight", facecolor="white")
    plt.close(fig)

    # Process metric view: running HV-AUC, which measures the average HV obtained
    # under the budget used so far and is therefore more sensitive to early gains.
    fig, axes = plt.subplots(3, 1, figsize=(7.2, 7.1), sharex=True, sharey=True)
    for i, (ax, seed) in enumerate(zip(axes, SEEDS)):
        for method in METHODS:
            sub = curves[(method, seed)]
            ax.step(
                sub.dfn_calls,
                running_hv_auc(sub),
                where="post",
                color=COLORS[method],
                linestyle=LINESTYLES[method],
                linewidth=1.35 if method == "Full framework" else 1.0,
                alpha=1.0 if method == "Full framework" else 0.88,
                label=DISPLAY.get(method, method),
            )
        ax.set_title(f"Seed {seed}", loc="left", pad=4)
        ax.text(-0.075, 1.04, chr(65 + i), transform=ax.transAxes, fontsize=10, fontweight="bold", va="bottom")
        style_axes(ax, ylabel="Running HV-AUC", ylim=(0.0, 1.005))
    axes[-1].set_xlabel("Cumulative DFN solver calls")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=5, frameon=False, bbox_to_anchor=(0.5, 0.14), columnspacing=1.15, fontsize=6.5)
    fig.text(0.5, 0.025, "Running HV-AUC is the normalized area under the cumulative-HV curve up to the current budget; higher is better.", ha="center", fontsize=7)
    fig.subplots_adjust(left=0.105, right=0.99, top=0.985, bottom=0.30, hspace=0.26)
    fig.savefig(ROOT / "running_hv_auc_convergence_rescreened_three_seeds.png", dpi=600, bbox_inches="tight", facecolor="white")
    fig.savefig(ROOT / "running_hv_auc_convergence_rescreened_three_seeds.pdf", bbox_inches="tight", facecolor="white")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7.2, 4.5))
    xs = curves[(METHODS[0], SEEDS[0])].dfn_calls.to_numpy()
    for method in METHODS:
        values = np.array([running_hv_auc(curves[(method, seed)]) for seed in SEEDS])
        mean = values.mean(axis=0)
        sd = values.std(axis=0, ddof=1)
        ax.step(xs, mean, where="post", color=COLORS[method], linestyle=LINESTYLES[method], linewidth=1.5 if method == "Full framework" else 1.0, label=DISPLAY.get(method, method))
        ax.fill_between(xs, np.maximum(mean - sd, 0.0), np.minimum(mean + sd, 1.0), step="post", color=COLORS[method], alpha=0.10, linewidth=0)
    style_axes(ax, ylabel="Running HV-AUC", ylim=(0.0, 1.005))
    ax.set_xlabel("Cumulative DFN solver calls")
    handles, labels = ax.get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=5, frameon=False, bbox_to_anchor=(0.5, 0.14), columnspacing=1.15, fontsize=6.5)
    fig.text(0.5, 0.025, "Mean ± SD across selected seeds; shaded interval is descriptive, not a population confidence interval.", ha="center", fontsize=7)
    fig.subplots_adjust(left=0.105, right=0.99, top=0.98, bottom=0.28)
    fig.savefig(ROOT / "running_hv_auc_convergence_rescreened_mean_sd.png", dpi=600, bbox_inches="tight", facecolor="white")
    fig.savefig(ROOT / "running_hv_auc_convergence_rescreened_mean_sd.pdf", bbox_inches="tight", facecolor="white")
    plt.close(fig)

    # Auxiliary metric view: 1-HV on a log scale, same curve layout and same seeds.
    fig, axes = plt.subplots(3, 1, figsize=(7.2, 7.1), sharex=True)
    for i, (ax, seed) in enumerate(zip(axes, SEEDS)):
        draw_panel(ax, curves, seed, "one_minus_hv")
        style_axes(ax, ylabel="1 − cumulative HV", ylim=(1e-3, 1.05), log=True)
        ax.text(-0.075, 1.04, chr(65 + i), transform=ax.transAxes, fontsize=10, fontweight="bold", va="bottom")
    axes[-1].set_xlabel("Cumulative DFN solver calls")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=5, frameon=False, bbox_to_anchor=(0.5, 0.13), columnspacing=1.15, fontsize=6.5)
    fig.text(0.5, 0.025, "Auxiliary display only: 1 − HV is a monotone transform of HV; lower values indicate better convergence.", ha="center", fontsize=7)
    fig.subplots_adjust(left=0.105, right=0.99, top=0.985, bottom=0.30, hspace=0.26)
    fig.savefig(ROOT / "one_minus_hv_convergence_rescreened_three_seeds.png", dpi=600, bbox_inches="tight", facecolor="white")
    fig.savefig(ROOT / "one_minus_hv_convergence_rescreened_three_seeds.pdf", bbox_inches="tight", facecolor="white")
    plt.close(fig)

    # Same metric, averaged across selected seeds with SD bands.
    fig, ax = plt.subplots(figsize=(7.2, 4.5))
    xs = curves[(METHODS[0], SEEDS[0])].dfn_calls.to_numpy()
    for method in METHODS:
        values = np.array([1.0 - curves[(method, seed)].cumulative_hv.to_numpy() for seed in SEEDS])
        mean = values.mean(axis=0)
        sd = values.std(axis=0, ddof=1)
        ax.step(xs, mean, where="post", color=COLORS[method], linestyle=LINESTYLES[method], linewidth=1.5 if method == "Full framework" else 1.0, label=DISPLAY.get(method, method))
        ax.fill_between(xs, np.maximum(mean - sd, 1e-6), mean + sd, step="post", color=COLORS[method], alpha=0.10, linewidth=0)
    style_axes(ax, ylabel="1 − cumulative HV", ylim=(1e-3, 1.05), log=True)
    ax.set_xlabel("Cumulative DFN solver calls")
    handles, labels = ax.get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=5, frameon=False, bbox_to_anchor=(0.5, 0.075), columnspacing=1.15, fontsize=6.5)
    fig.text(0.5, 0.025, "Mean ± SD across selected seeds; descriptive, not a population confidence interval.", ha="center", fontsize=7)
    fig.subplots_adjust(left=0.105, right=0.99, top=0.98, bottom=0.28)
    fig.savefig(ROOT / "one_minus_hv_convergence_rescreened_mean_sd.png", dpi=600, bbox_inches="tight", facecolor="white")
    fig.savefig(ROOT / "one_minus_hv_convergence_rescreened_mean_sd.pdf", bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    main()
