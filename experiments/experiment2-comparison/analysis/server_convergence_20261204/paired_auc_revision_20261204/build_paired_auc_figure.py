from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
BASE = ROOT / "outputs" / "experiment2_comparison_20261122"
PER_SEED = BASE / "tables" / "per_seed_results.csv"
PAIRED = BASE / "tables" / "paired_comparisons.csv"
SEED_FILE = BASE / "source" / "selected_12_seeds.json"
OUT = HERE

TARGET = "Full framework"
METRIC = "full_budget_hv_auc"
COMPARATORS = [
    "BO",
    "NSGA-II",
    "SMPSO",
    "GDE3",
    "MOEA-D",
    "qLogEHVI",
    "JES-LB",
    "STAGE-BO",
    "MOBO-OSD",
]
LABELS = {
    "BO": "BO",
    "NSGA-II": "NSGA-II",
    "SMPSO": "SMPSO",
    "GDE3": "GDE3",
    "MOEA-D": "MOEA-D",
    "qLogEHVI": "qLog\nEHVI",
    "JES-LB": "JES-LB",
    "STAGE-BO": "STAGE-BO",
    "MOBO-OSD": "MOBO-OSD",
}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    seeds = [str(seed) for seed in json.loads(SEED_FILE.read_text(encoding="utf-8"))["order"]]
    if len(seeds) != 12 or len(set(seeds)) != 12:
        raise ValueError("Expected 12 unique, preselected seeds")

    rows = read_csv(PER_SEED)
    index = {(str(row["seed"]), row["method"]): row for row in rows}
    expected = {(seed, method) for seed in seeds for method in [TARGET, *COMPARATORS]}
    if len(index) != len(rows) or not expected.issubset(index):
        raise ValueError("Per-seed metric table is incomplete or has duplicate method-seed rows")

    paired_rows = {
        row["comparator_method"]: row
        for row in read_csv(PAIRED)
        if row["target_method"] == TARGET and row["metric"] == METRIC
    }
    if set(paired_rows) != set(COMPARATORS):
        raise ValueError("Paired-comparison table does not contain the expected contrasts")

    delta = np.empty((len(seeds), len(COMPARATORS)), dtype=float)
    seed_rows = []
    summary_rows = []
    for j, comparator in enumerate(COMPARATORS):
        comparator_values = []
        for i, seed in enumerate(seeds):
            target_value = float(index[(seed, TARGET)][METRIC])
            base_value = float(index[(seed, comparator)][METRIC])
            advantage = target_value - base_value
            delta[i, j] = advantage
            comparator_values.append(advantage)
            seed_rows.append(
                {
                    "seed": seed,
                    "comparator": comparator,
                    "metric": METRIC,
                    "full_framework_hv_auc": target_value,
                    "comparator_hv_auc": base_value,
                    "advantage_full_minus_comparator": advantage,
                    "full_framework_wins": advantage > 1e-12,
                }
            )

        official = paired_rows[comparator]
        expected_advantages = json.loads(official["paired_advantages_by_seed"])
        for seed, advantage in zip(seeds, comparator_values):
            if not np.isclose(advantage, float(expected_advantages[seed]), rtol=0, atol=1e-10):
                raise ValueError(f"Paired contrast mismatch for {comparator}, seed {seed}")
        if not np.isclose(np.mean(comparator_values), float(official["mean_advantage_target_better_positive"]),
                          rtol=0, atol=1e-10):
            raise ValueError(f"Mean paired contrast mismatch for {comparator}")
        summary_rows.append(
            {
                "comparator": comparator,
                "mean_paired_advantage": float(official["mean_advantage_target_better_positive"]),
                "bootstrap_95ci_low": float(official["bootstrap_95ci_mean_low"]),
                "bootstrap_95ci_high": float(official["bootstrap_95ci_mean_high"]),
                "wins": int(official["wins"]),
                "losses": int(official["losses"]),
                "holm_adjusted_p": float(official["holm_p_34_primary_tests"]),
            }
        )

    with (OUT / "per_seed_hv_auc_advantages.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(seed_rows[0]))
        writer.writeheader()
        writer.writerows(seed_rows)
    with (OUT / "paired_hv_auc_summary.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(summary_rows[0]))
        writer.writeheader()
        writer.writerows(summary_rows)

    colors = {"positive": "#0072B2", "negative": "#D55E00", "text": "#24313A", "muted": "#66737D"}
    cmap = LinearSegmentedColormap.from_list("orange_neutral_blue", [colors["negative"], "#F7F7F7", colors["positive"]])
    limit = max(0.03, float(np.ceil(np.max(np.abs(delta)) * 100) / 100))
    norm = TwoSlopeNorm(vmin=-limit, vcenter=0.0, vmax=limit)

    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Arial", "Liberation Sans", "DejaVu Sans"],
            "font.size": 8,
            "axes.labelsize": 9,
            "axes.titlesize": 10,
            "xtick.labelsize": 7.5,
            "ytick.labelsize": 7.5,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )
    fig, (ax_heat, ax_forest) = plt.subplots(
        1, 2, figsize=(14.6, 6.4), gridspec_kw={"width_ratios": [1.08, 1.0]}
    )

    im = ax_heat.imshow(delta, cmap=cmap, norm=norm, aspect="auto", interpolation="nearest")
    ax_heat.set_xticks(np.arange(len(COMPARATORS)), [LABELS[m] for m in COMPARATORS])
    ax_heat.set_yticks(np.arange(len(seeds)), seeds)
    ax_heat.set_xlabel("Comparator")
    ax_heat.set_ylabel("Preselected seed")
    ax_heat.set_title("A  Per-seed advantage", loc="left", fontweight="bold")
    ax_heat.tick_params(axis="x", length=0, pad=5)
    ax_heat.tick_params(axis="y", length=0)
    ax_heat.set_xticks(np.arange(-0.5, len(COMPARATORS), 1), minor=True)
    ax_heat.set_yticks(np.arange(-0.5, len(seeds), 1), minor=True)
    ax_heat.grid(which="minor", color="white", linewidth=1.0)
    ax_heat.tick_params(which="minor", bottom=False, left=False)
    for i in range(len(seeds)):
        for j in range(len(COMPARATORS)):
            value = delta[i, j]
            text_color = "white" if abs(value) > 0.68 * limit else colors["text"]
            ax_heat.text(j, i, f"{value:+.3f}", ha="center", va="center", fontsize=6.2, color=text_color)
    cbar = fig.colorbar(im, ax=ax_heat, fraction=0.045, pad=0.025)
    cbar.set_label("HV-AUC difference\n(LLMBO - comparator)", fontsize=8)
    cbar.ax.tick_params(labelsize=7)

    y_positions = np.arange(len(COMPARATORS))
    rng = np.random.default_rng(20261204)
    for j, comparator in enumerate(COMPARATORS):
        vals = delta[:, j]
        summary = summary_rows[j]
        ci_low, ci_high = summary["bootstrap_95ci_low"], summary["bootstrap_95ci_high"]
        jitter = rng.uniform(-0.13, 0.13, size=len(seeds))
        point_colors = [colors["positive"] if value >= 0 else colors["negative"] for value in vals]
        ax_forest.scatter(vals, y_positions[j] + jitter, s=17, c=point_colors, alpha=0.78,
                          linewidths=0, zorder=3)
        ax_forest.plot([ci_low, ci_high], [j, j], color=colors["text"], linewidth=1.35, zorder=2)
        ax_forest.plot([ci_low, ci_low], [j - 0.10, j + 0.10], color=colors["text"], linewidth=1.0, zorder=2)
        ax_forest.plot([ci_high, ci_high], [j - 0.10, j + 0.10], color=colors["text"], linewidth=1.0, zorder=2)
        ax_forest.scatter([summary["mean_paired_advantage"]], [j], marker="D", s=30,
                          color="#111111", zorder=4)
    ax_forest.axvline(0, color="#555555", linewidth=1.0, linestyle=(0, (3, 2)), zorder=1)
    ax_forest.set_yticks(
        y_positions,
        [f"{LABELS[m].replace(chr(10), ' ')}  ({summary_rows[j]['wins']}/12)" for j, m in enumerate(COMPARATORS)],
    )
    ax_forest.invert_yaxis()
    ax_forest.set_ylim(len(COMPARATORS) - 0.5, -0.5)
    ax_forest.set_xlim(-0.026, 0.165)
    ax_forest.set_xlabel("Paired mean difference in full-budget HV-AUC")
    ax_forest.set_title("B  Paired effects with 95% CI", loc="left", pad=17, fontweight="bold")
    ax_forest.grid(axis="x", color="#D9DDE2", linewidth=0.55)
    ax_forest.tick_params(axis="y", length=0)
    ax_forest.spines["left"].set_visible(False)
    ax_forest.spines["bottom"].set_color("#8B929A")
    fig.suptitle(
        "LLMBO vs. baselines: full-budget HV-AUC across 12 prespecified seeds",
        x=0.07,
        y=0.99,
        ha="left",
        fontsize=12,
        fontweight="bold",
    )
    fig.text(
        0.07,
        0.025,
        "All 12 prespecified seeds are shown; positive differences favor LLMBO. Parentheses give per-comparator wins/12.\n"
        "Panel B dots are seeds, diamonds paired means, bars paired bootstrap 95% CIs. Holm-adjusted p-values are in the paired summary table. "
        "HV-AUC summarizes cumulative Pareto quality over the fixed 198-call budget.",
        ha="left",
        fontsize=7.5,
        color=colors["muted"],
    )
    fig.subplots_adjust(left=0.07, right=0.98, top=0.90, bottom=0.13, wspace=0.26)
    fig.savefig(OUT / "paired_full_budget_hv_auc_12_seeds.png", dpi=600, bbox_inches="tight", facecolor="white")
    fig.savefig(OUT / "paired_full_budget_hv_auc_12_seeds.pdf", bbox_inches="tight", facecolor="white")
    fig.savefig(OUT / "paired_full_budget_hv_auc_12_seeds.svg", bbox_inches="tight", facecolor="white")
    plt.close(fig)

    audit = {
        "metric": METRIC,
        "target": TARGET,
        "seed_order": seeds,
        "comparators": COMPARATORS,
        "n_seed_contrasts": int(delta.size),
        "positive_mean_contrasts": int(sum(row["mean_paired_advantage"] > 0 for row in summary_rows)),
        "negative_seed_contrasts": int(np.sum(delta < -1e-12)),
        "positive_seed_contrasts": int(np.sum(delta > 1e-12)),
        "inputs_sha256": {str(path): sha256(path) for path in [PER_SEED, PAIRED, SEED_FILE]},
        "notes": [
            "This figure includes every preselected seed; no outcome-based seed filtering was applied.",
            "Paired confidence intervals and Holm-adjusted p-values are carried from the validated paired-comparison table.",
            "Full-budget HV-AUC supports an anytime-search interpretation, not universal superiority in final fit error or final HV.",
        ],
    }
    (OUT / "figure_audit.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Figure: {OUT / 'paired_full_budget_hv_auc_12_seeds.png'}")
    print(f"Seed-level table: {OUT / 'per_seed_hv_auc_advantages.csv'}")
    print(f"Summary table: {OUT / 'paired_hv_auc_summary.csv'}")
    print(f"Audit: {OUT / 'figure_audit.json'}")


if __name__ == "__main__":
    main()
