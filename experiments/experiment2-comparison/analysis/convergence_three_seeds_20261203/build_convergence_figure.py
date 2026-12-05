import csv
import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


BASE = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parent
TRAJECTORY_SOURCE = (
    Path(r"D:\A科研相关\参数识别\server_setup_20261118")
    / "formal_30seed_results_20261120"
    / "analysis-final-20261121"
    / "candidate_trajectories.csv"
)
FINAL_SOURCE = BASE / "source" / "comparison-final.csv"
SEEDS = ["993676", "446704", "245821"]
ARM_ORDER = ["A00", "A10", "A01", "A11"]
ARM_LABELS = {
    "A00": "BO",
    "A10": "WarmStart + BO",
    "A01": "BO + Region",
    "A11": "Full framework",
}
COLORS = {
    "A00": "#0072B2",
    "A10": "#E69F00",
    "A01": "#009E73",
    "A11": "#D55E00",
}
STYLES = {"A00": "-", "A10": "--", "A01": "-.", "A11": "-"}


def read_rows(path):
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def main():
    if not TRAJECTORY_SOURCE.is_file():
        raise FileNotFoundError(TRAJECTORY_SOURCE)
    if not FINAL_SOURCE.is_file():
        raise FileNotFoundError(FINAL_SOURCE)

    source_rows = read_rows(TRAJECTORY_SOURCE)
    selected = [
        row for row in source_rows if row["seed"] in SEEDS and row["arm"] in ARM_ORDER
    ]
    expected = len(SEEDS) * len(ARM_ORDER) * 66
    if len(selected) != expected:
        raise ValueError(f"Expected {expected} trajectory rows, found {len(selected)}")

    grouped = {}
    for row in selected:
        key = (row["seed"], row["arm"])
        grouped.setdefault(key, []).append(row)
    for key, rows in grouped.items():
        rows.sort(key=lambda row: int(row["evaluation_ordinal"]))
        if len(rows) != 66:
            raise ValueError(f"{key} has {len(rows)} evaluations, expected 66")
        calls = [int(row["cumulative_DFN"]) for row in rows]
        if calls != sorted(calls) or calls[-1] != 198:
            raise ValueError(f"Unexpected DFN call sequence for {key}: {calls[-1]}")
        hvs = [float(row["HV"]) for row in rows]
        if any(not math.isfinite(value) for value in hvs):
            raise ValueError(f"Non-finite HV values in {key}")
        if any(right + 1e-12 < left for left, right in zip(hvs, hvs[1:])):
            raise ValueError(f"HV is not monotone for {key}")

    # Cross-check the archived BO and full-framework endpoints against the
    # separately prepared comparison table before plotting.
    final_rows = read_rows(FINAL_SOURCE)
    final_index = {(r["seed"], r["method"]): float(r["final_hv"]) for r in final_rows}
    endpoint_checks = []
    for seed in SEEDS:
        for arm, method in (("A00", "BO"), ("A11", "Full framework")):
            actual = float(grouped[(seed, arm)][-1]["HV"])
            expected_hv = final_index[(seed, method)]
            if not math.isclose(actual, expected_hv, rel_tol=0, abs_tol=1e-12):
                raise ValueError(f"Endpoint mismatch for seed={seed}, method={method}")
            endpoint_checks.append(
                {"seed": seed, "arm": arm, "final_hv_trajectory": actual, "final_hv_table": expected_hv}
            )

    csv_path = OUT / "selected_three_seed_trajectories.csv"
    columns = list(selected[0].keys())
    with csv_path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(selected)

    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Arial", "Liberation Sans", "DejaVu Sans"],
            "font.size": 9,
            "axes.labelsize": 9,
            "axes.titlesize": 10,
            "xtick.labelsize": 8,
            "ytick.labelsize": 8,
            "legend.fontsize": 8,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )
    fig, axes = plt.subplots(1, 3, figsize=(10.4, 3.45), sharex=True, sharey=True)
    for ax, seed in zip(axes, SEEDS):
        for arm in ARM_ORDER:
            rows = grouped[(seed, arm)]
            x = [0] + [int(row["cumulative_DFN"]) for row in rows]
            y = [0.0] + [float(row["HV"]) for row in rows]
            ax.step(
                x,
                y,
                where="post",
                color=COLORS[arm],
                linestyle=STYLES[arm],
                linewidth=2.2 if arm == "A11" else 1.55,
                label=ARM_LABELS[arm],
                zorder=3 if arm == "A11" else 2,
            )
        ax.axvline(48, color="#777777", linewidth=0.85, linestyle=":", zorder=1)
        ax.text(50, 0.045, "initial pool\ncomplete", color="#666666", fontsize=7, va="bottom")
        ax.set_title(f"Seed {seed}", pad=8)
        ax.set_xlim(0, 198)
        ax.set_ylim(0, 1.015)
        ax.set_xticks([0, 48, 78, 128, 178, 198])
        ax.set_yticks(np.arange(0, 1.01, 0.2))
        ax.grid(axis="y", color="#E5E7EB", linewidth=0.65)
        ax.tick_params(length=3, color="#666666")
        ax.spines["left"].set_color("#777777")
        ax.spines["bottom"].set_color("#777777")

    axes[0].set_ylabel("Cumulative hypervolume (HV)")
    for ax in axes:
        ax.set_xlabel("Cumulative DFN solver calls")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(
        handles,
        labels,
        loc="upper center",
        bbox_to_anchor=(0.5, 1.035),
        ncol=4,
        frameon=False,
        handlelength=2.4,
        columnspacing=1.6,
    )
    fig.subplots_adjust(left=0.075, right=0.995, bottom=0.18, top=0.82, wspace=0.16)
    fig.savefig(OUT / "three_seed_hv_convergence.png", dpi=600, bbox_inches="tight", facecolor="white")
    fig.savefig(OUT / "three_seed_hv_convergence.pdf", bbox_inches="tight", facecolor="white")
    plt.close(fig)

    audit = {
        "source": str(TRAJECTORY_SOURCE),
        "final_table_source": str(FINAL_SOURCE),
        "seeds": SEEDS,
        "arms": ARM_ORDER,
        "rows": len(selected),
        "evaluations_per_seed_arm": 66,
        "final_cumulative_dfn_calls": 198,
        "hv_monotone_all_series": True,
        "bo_and_full_framework_endpoints_match_final_table": endpoint_checks,
        "conditions": {
            "rates": ["0.5C", "1C", "2C"],
            "window_s": 60,
            "hv_reference_point": "(100 mV, 1 K)",
            "data": "fixed noise-free synthetic DFN dataset",
        },
        "note": "Three selected case-study seeds; not an across-seed population estimate.",
    }
    (OUT / "figure_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
