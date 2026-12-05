from __future__ import annotations

import itertools
import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import beta


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "source"
TABLES = ROOT / "tables"
FIGURES = ROOT / "figures"
BOOTSTRAP_N = 20_000
BOOTSTRAP_SEED = 20261120
TIE_TOLERANCE = 1e-12

METHOD_ORDER = [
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

METRICS = {
    "final_hv": ("Final HV", "Dimensionless", True),
    "full_budget_hv_auc": ("Full-budget HV-AUC", "Dimensionless", True),
    "early10_hv_auc": ("Early-window HV-AUC", "Dimensionless", True),
    "igd_plus": ("IGD+", "Normalized objective distance", False),
    "voltage_rmse_mV": ("Representative voltage RMSE", "mV", False),
    "temperature_rmse_K": ("Representative temperature RMSE", "K", False),
    "voltage_mae_mV": ("Representative voltage MAE", "mV", False),
    "temperature_mae_K": ("Representative temperature MAE", "K", False),
}
PRIMARY_METRICS = ["final_hv", "full_budget_hv_auc"]

COLORS = {
    "BO": "#444444",
    "Full framework": "#0072B2",
    "NSGA-II": "#E69F00",
    "SMPSO": "#009E73",
    "GDE3": "#D55E00",
    "MOEA-D": "#56B4E9",
    "qLogEHVI": "#CC79A7",
    "JES-LB": "#F0E442",
    "STAGE-BO": "#332288",
    "MOBO-OSD": "#88CCEE",
}
MARKERS = ["o", "s", "^", "v", "P", "X", "D", "<", ">", "h"]

plt.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "Liberation Sans", "DejaVu Sans"],
        "font.size": 8,
        "axes.labelsize": 8,
        "axes.titlesize": 9,
        "xtick.labelsize": 7,
        "ytick.labelsize": 7,
        "legend.fontsize": 7,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "savefig.facecolor": "white",
    }
)


def bootstrap_mean_ci(values: np.ndarray, rng: np.random.Generator) -> tuple[float, float]:
    values = np.asarray(values, dtype=float)
    draws = rng.choice(values, size=(BOOTSTRAP_N, len(values)), replace=True).mean(axis=1)
    low, high = np.quantile(draws, [0.025, 0.975])
    return float(low), float(high)


def clopper_pearson(wins: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    low = 0.0 if wins == 0 else float(beta.ppf(alpha / 2, wins, n - wins + 1))
    high = 1.0 if wins == n else float(beta.ppf(1 - alpha / 2, wins + 1, n - wins))
    return low, high


def exact_signflip_p(values: np.ndarray) -> float:
    values = np.asarray(values, dtype=float)
    sign_matrix = np.asarray(
        list(itertools.product((-1.0, 1.0), repeat=len(values))), dtype=float
    )
    observed = abs(float(values.mean()))
    permuted = np.abs(sign_matrix @ values / len(values))
    return float(np.count_nonzero(permuted >= observed - 1e-14) / len(permuted))


def holm_adjust(p_values: list[float]) -> list[float]:
    p_values = np.asarray(p_values, dtype=float)
    order = np.argsort(p_values)
    adjusted = np.empty_like(p_values)
    running = 0.0
    m = len(p_values)
    for rank, index in enumerate(order):
        running = max(running, (m - rank) * p_values[index])
        adjusted[index] = min(1.0, running)
    return adjusted.tolist()


def validate_inputs() -> tuple[pd.DataFrame, dict, dict, dict]:
    final_path = SOURCE / "comparison-final.csv"
    progress_path = SOURCE / "comparison-progress.csv"
    reference_path = SOURCE / "igd-plus-reference.json"
    manifest_path = SOURCE / "manifest.json"
    seed_path = SOURCE / "selected_12_seeds.json"
    protocol_path = SOURCE / "protocol.json"

    data = pd.read_csv(final_path)
    progress = pd.read_csv(progress_path)
    reference = json.loads(reference_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    selected = json.loads(seed_path.read_text(encoding="utf-8"))
    protocol = json.loads(protocol_path.read_text(encoding="utf-8"))

    expected_seeds = selected["order"]
    if len(data) != 120:
        raise ValueError(f"Expected 120 final rows, found {len(data)}")
    if data.duplicated(["seed", "method"]).any():
        raise ValueError("Duplicate seed-method rows found in final CSV")
    if set(data["seed"]) != set(expected_seeds):
        raise ValueError("Final CSV seed set does not match selected_12_seeds.json")
    if set(data["method"]) != set(METHOD_ORDER):
        raise ValueError(f"Unexpected method set: {sorted(set(data['method']))}")
    counts = data.groupby("method")["seed"].nunique()
    if not (counts == 12).all():
        raise ValueError(f"Each method must have 12 seeds: {counts.to_dict()}")
    if data[list(METRICS)].isna().any().any():
        raise ValueError("Missing metric values found in final CSV")
    for col in ["final_hv", "full_budget_hv_auc", "early10_hv_auc"]:
        if not data[col].between(0, 1).all():
            raise ValueError(f"{col} is outside [0, 1]")
    for col in ["igd_plus", "voltage_rmse_mV", "temperature_rmse_K", "voltage_mae_mV", "temperature_mae_K"]:
        if (data[col] < 0).any():
            raise ValueError(f"{col} contains negative values")

    if manifest["seed_order"] != expected_seeds:
        raise ValueError("Run manifest and selected seed order differ")
    if manifest["budget_DFN"] != 198 or manifest["rates"] != ["0.5C", "1C", "2C"]:
        raise ValueError("Unexpected formal comparison budget or rate set")
    if len(reference["reference"]) != 12:
        raise ValueError("Unexpected IGD+ reference-set size")
    if set(reference["methods"]) != set(METHOD_ORDER):
        raise ValueError("IGD+ reference set method list does not match final panel")

    return data, progress, reference, {
        "manifest": manifest,
        "selected": selected,
        "protocol": protocol,
    }


def write_integrity_audit(data: pd.DataFrame, progress: pd.DataFrame, reference: dict, metadata: dict) -> None:
    final_hash = pd.util.hash_pandas_object(data, index=False).values
    expected_rows = set(zip(data["seed"], data["method"]))
    progress_rows = set(zip(progress["seed"], progress["method"]))
    missing_progress = sorted(expected_rows - progress_rows)
    report = {
        "final_rows": int(len(data)),
        "final_columns": data.columns.tolist(),
        "methods": {str(k): int(v) for k, v in data.groupby("method")["seed"].nunique().items()},
        "seeds": metadata["selected"]["order"],
        "duplicate_seed_method_rows": int(data.duplicated(["seed", "method"]).sum()),
        "missing_metric_cells": {k: int(v) for k, v in data[list(METRICS)].isna().sum().items()},
        "progress_snapshot_rows": int(len(progress)),
        "progress_snapshot_missing_pairs": [
            {"seed": int(seed), "method": method} for seed, method in missing_progress
        ],
        "igd_plus_reference_points": len(reference["reference"]),
        "igd_plus_reference_methods": reference["methods"],
        "early_window_DFN_calls": metadata["manifest"]["early_AUC_DFN"],
        "input_hashes_sha256": {
            name: __import__("hashlib").sha256((SOURCE / name).read_bytes()).hexdigest()
            for name in [
                "comparison-final.csv",
                "comparison-progress.csv",
                "igd-plus-reference.json",
                "manifest.json",
                "protocol.json",
                "selected_12_seeds.json",
                "status.json",
            ]
        },
        "dataframe_hash": __import__("hashlib").sha256(final_hash.tobytes()).hexdigest(),
    }
    (TABLES / "integrity_audit.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )


def make_summaries(data: pd.DataFrame) -> pd.DataFrame:
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    rows = []
    for method in METHOD_ORDER:
        subset = data.loc[data["method"] == method]
        for metric, (label, unit, _) in METRICS.items():
            values = subset[metric].to_numpy(dtype=float)
            low, high = bootstrap_mean_ci(values, rng)
            rows.append(
                {
                    "method": method,
                    "metric": metric,
                    "metric_label": label,
                    "unit": unit,
                    "n": len(values),
                    "mean": float(np.mean(values)),
                    "sd": float(np.std(values, ddof=1)),
                    "median": float(np.median(values)),
                    "q25": float(np.quantile(values, 0.25)),
                    "q75": float(np.quantile(values, 0.75)),
                    "bootstrap_95ci_mean_low": low,
                    "bootstrap_95ci_mean_high": high,
                }
            )
    result = pd.DataFrame(rows)
    result.to_csv(TABLES / "method_summary.csv", index=False)
    return result


def build_pairwise(data: pd.DataFrame) -> pd.DataFrame:
    rng = np.random.default_rng(BOOTSTRAP_SEED + 1)
    pairs = [("Full framework", m) for m in METHOD_ORDER if m != "Full framework"]
    pairs += [
        ("BO", m)
        for m in METHOD_ORDER
        if m not in {"BO", "Full framework"}
    ]
    rows = []
    test_indices = []
    raw_p = []
    for target, comparator in pairs:
        for metric, (label, unit, higher_is_better) in METRICS.items():
            pivot = data.pivot(index="seed", columns="method", values=metric)
            paired = pivot.loc[:, [target, comparator]].dropna()
            target_values = paired[target].to_numpy(dtype=float)
            comparator_values = paired[comparator].to_numpy(dtype=float)
            advantage = (
                target_values - comparator_values
                if higher_is_better
                else comparator_values - target_values
            )
            ci_low, ci_high = bootstrap_mean_ci(advantage, rng)
            wins = int(np.sum(advantage > TIE_TOLERANCE))
            ties = int(np.sum(np.abs(advantage) <= TIE_TOLERANCE))
            losses = int(np.sum(advantage < -TIE_TOLERANCE))
            win_ci_low, win_ci_high = clopper_pearson(wins, len(advantage))
            row = {
                "target_method": target,
                "comparator_method": comparator,
                "metric": metric,
                "metric_label": label,
                "unit": unit,
                "advantage_definition": (
                    f"{target} - {comparator}"
                    if higher_is_better
                    else f"{comparator} - {target}"
                ),
                "n_paired_seeds": len(advantage),
                "mean_advantage_target_better_positive": float(advantage.mean()),
                "sd_paired_advantage": float(np.std(advantage, ddof=1)),
                "bootstrap_95ci_mean_low": ci_low,
                "bootstrap_95ci_mean_high": ci_high,
                "wins": wins,
                "ties": ties,
                "losses": losses,
                "win_rate_of_all_pairs": wins / len(advantage),
                "win_rate_cp_95ci_low": win_ci_low,
                "win_rate_cp_95ci_high": win_ci_high,
                "paired_advantages_by_seed": json.dumps(
                    {str(int(seed)): float(value) for seed, value in zip(paired.index, advantage)}
                ),
                "exact_signflip_p": np.nan,
                "holm_p_34_primary_tests": np.nan,
            }
            if metric in PRIMARY_METRICS:
                row["exact_signflip_p"] = exact_signflip_p(advantage)
                test_indices.append(len(rows))
                raw_p.append(row["exact_signflip_p"])
            rows.append(row)

    adjusted = holm_adjust(raw_p)
    for index, p_adj in zip(test_indices, adjusted):
        rows[index]["holm_p_34_primary_tests"] = p_adj
    result = pd.DataFrame(rows)
    result.to_csv(TABLES / "paired_comparisons.csv", index=False)
    return result


def metric_summary(summary: pd.DataFrame, method: str, metric: str) -> pd.Series:
    return summary.loc[(summary.method == method) & (summary.metric == metric)].iloc[0]


def save_figure(fig: plt.Figure, stem: str) -> None:
    fig.savefig(FIGURES / f"{stem}.pdf", bbox_inches="tight")
    fig.savefig(FIGURES / f"{stem}.png", dpi=600, bbox_inches="tight")
    plt.close(fig)


def distribution_panel(
    data: pd.DataFrame,
    summary: pd.DataFrame,
    axes: np.ndarray,
    metric_keys: list[str],
    panel_start: int,
    rng: np.random.Generator,
) -> None:
    for panel_offset, (ax, metric) in enumerate(zip(axes.flat, metric_keys)):
        label, unit, _ = METRICS[metric]
        for y, method in enumerate(METHOD_ORDER):
            vals = data.loc[data.method == method, metric].to_numpy(dtype=float)
            jitter = rng.uniform(-0.12, 0.12, size=len(vals))
            ax.scatter(
                vals,
                y + jitter,
                s=12,
                alpha=0.58,
                color=COLORS[method],
                marker=MARKERS[METHOD_ORDER.index(method)],
                linewidths=0,
                zorder=2,
            )
            s = metric_summary(summary, method, metric)
            ax.errorbar(
                s["mean"],
                y,
                xerr=[[s["mean"] - s["bootstrap_95ci_mean_low"]], [s["bootstrap_95ci_mean_high"] - s["mean"]]],
                fmt="D",
                markersize=3.5,
                color="#111111",
                ecolor="#111111",
                elinewidth=0.9,
                capsize=2.2,
                zorder=4,
            )
        ax.set_yticks(range(len(METHOD_ORDER)), METHOD_ORDER)
        ax.set_ylim(len(METHOD_ORDER) - 0.5, -0.5)
        ax.set_title(label)
        ax.set_xlabel(unit)
        ax.grid(axis="x", color="#D9D9D9", linewidth=0.5, alpha=0.75)
        ax.set_axisbelow(True)
        ax.text(
            -0.16,
            1.04,
            chr(ord("A") + panel_start + panel_offset),
            transform=ax.transAxes,
            fontweight="bold",
            fontsize=10,
            va="top",
        )


def make_performance_figure(data: pd.DataFrame, summary: pd.DataFrame) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(10.5, 7.2), sharey=True)
    distribution_panel(
        data,
        summary,
        axes,
        ["final_hv", "full_budget_hv_auc", "early10_hv_auc", "igd_plus"],
        0,
        np.random.default_rng(101),
    )
    fig.suptitle(
        "Fixed-budget Pareto quality across 12 paired seeds",
        fontsize=11,
        y=1.02,
    )
    fig.text(
        0.5,
        -0.012,
        "Each point is one seed; black diamond and bars show the mean and 95% percentile-bootstrap CI.",
        ha="center",
        fontsize=7,
    )
    fig.tight_layout()
    save_figure(fig, "figure1_pareto_metrics")


def make_fit_figure(data: pd.DataFrame, summary: pd.DataFrame) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(10.5, 7.2), sharey=True)
    distribution_panel(
        data,
        summary,
        axes,
        [
            "voltage_rmse_mV",
            "temperature_rmse_K",
            "voltage_mae_mV",
            "temperature_mae_K",
        ],
        0,
        np.random.default_rng(202),
    )
    fig.suptitle(
        "Representative-fit errors across 12 paired seeds",
        fontsize=11,
        y=1.02,
    )
    fig.text(
        0.5,
        -0.012,
        "Each point is one seed; the representative solution is selected by the fixed balanced rule.",
        ha="center",
        fontsize=7,
    )
    fig.tight_layout()
    save_figure(fig, "figure2_representative_fit")


def make_paired_figure(pairwise: pd.DataFrame) -> None:
    primary = pairwise.loc[pairwise.metric.isin(PRIMARY_METRICS)].copy()
    contrast_order = [
        ("Full framework", method)
        for method in METHOD_ORDER
        if method != "Full framework"
    ] + [
        ("BO", method)
        for method in METHOD_ORDER
        if method not in {"BO", "Full framework"}
    ]
    contrast_labels = [f"{target} vs {comparator}" for target, comparator in contrast_order]
    fig, axes = plt.subplots(
        1,
        2,
        figsize=(11.5, 7.0),
        sharey=True,
        gridspec_kw={"wspace": 0.08},
    )
    for panel, (ax, metric) in enumerate(zip(axes, PRIMARY_METRICS)):
        subset = primary.loc[primary.metric == metric]
        for y, (target, comparator) in enumerate(contrast_order):
            row = subset.loc[
                (subset.target_method == target)
                & (subset.comparator_method == comparator)
            ].iloc[0]
            diffs = json.loads(row["paired_advantages_by_seed"])
            values = np.asarray(list(diffs.values()), dtype=float)
            jitter = np.random.default_rng(300 + y).uniform(-0.14, 0.14, size=len(values))
            color = COLORS[target]
            ax.scatter(
                values,
                y + jitter,
                color=color,
                s=13,
                alpha=0.48,
                marker="o",
                linewidths=0,
                zorder=2,
            )
            mean = row["mean_advantage_target_better_positive"]
            lo = row["bootstrap_95ci_mean_low"]
            hi = row["bootstrap_95ci_mean_high"]
            ax.errorbar(
                mean,
                y,
                xerr=[[mean - lo], [hi - mean]],
                fmt="D",
                markersize=3.4,
                color="#111111",
                ecolor="#111111",
                elinewidth=0.9,
                capsize=2.2,
                zorder=4,
            )
        ax.axvline(0, color="#555555", linewidth=0.8, linestyle="--", zorder=1)
        ax.set_title(METRICS[metric][0])
        ax.set_xlabel("Paired advantage (positive favors first method)")
        ax.grid(axis="x", color="#D9D9D9", linewidth=0.5, alpha=0.75)
        ax.set_axisbelow(True)
        ax.set_ylim(len(contrast_labels) - 0.5, -0.5)
        ax.text(
            -0.13 if panel == 0 else -0.08,
            1.03,
            chr(ord("A") + panel),
            transform=ax.transAxes,
            fontweight="bold",
            fontsize=10,
            va="top",
        )
    axes[0].set_yticks(range(len(contrast_labels)), contrast_labels)
    axes[1].tick_params(axis="y", labelleft=False)
    fig.suptitle(
        "Paired method contrasts on the two primary endpoints",
        fontsize=11,
        y=0.97,
    )
    fig.text(
        0.5,
        0.02,
        "Dots are seed-paired differences; diamonds and bars show mean advantage and 95% bootstrap CI (n=12).",
        ha="center",
        fontsize=7,
    )
    fig.subplots_adjust(left=0.25, right=0.99, bottom=0.12, top=0.90, wspace=0.20)
    save_figure(fig, "figure3_paired_primary_contrasts")


def make_rmse_scatter(data: pd.DataFrame, summary: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(7.2, 5.2))
    for index, method in enumerate(METHOD_ORDER):
        subset = data.loc[data.method == method]
        ax.scatter(
            subset["voltage_rmse_mV"],
            subset["temperature_rmse_K"],
            color=COLORS[method],
            marker=MARKERS[index],
            s=23,
            alpha=0.38,
            linewidths=0,
            label=method,
            zorder=2,
        )
        sx = metric_summary(summary, method, "voltage_rmse_mV")
        sy = metric_summary(summary, method, "temperature_rmse_K")
        ax.errorbar(
            sx["mean"],
            sy["mean"],
            xerr=[
                [sx["mean"] - sx["bootstrap_95ci_mean_low"]],
                [sx["bootstrap_95ci_mean_high"] - sx["mean"]],
            ],
            yerr=[
                [sy["mean"] - sy["bootstrap_95ci_mean_low"]],
                [sy["bootstrap_95ci_mean_high"] - sy["mean"]],
            ],
            fmt="D",
            color=COLORS[method],
            markeredgecolor="black",
            markeredgewidth=0.45,
            markersize=5.2,
            capsize=2,
            elinewidth=0.8,
            zorder=4,
        )
    ax.set_xlabel("Representative voltage RMSE (mV)")
    ax.set_ylabel("Representative temperature RMSE (K)")
    ax.grid(color="#D9D9D9", linewidth=0.5, alpha=0.75)
    ax.set_axisbelow(True)
    handles, labels = ax.get_legend_handles_labels()
    fig.legend(
        handles,
        labels,
        frameon=False,
        loc="center left",
        bbox_to_anchor=(0.76, 0.5),
        labelspacing=0.8,
        handletextpad=0.6,
    )
    ax.text(
        -0.12,
        1.04,
        "A",
        transform=ax.transAxes,
        fontweight="bold",
        fontsize=10,
        va="top",
    )
    fig.suptitle(
        "Voltage-temperature error trade-off for representative solutions",
        fontsize=10,
        y=0.97,
    )
    fig.subplots_adjust(left=0.12, right=0.72, bottom=0.12, top=0.88)
    save_figure(fig, "figure4_representative_rmse_tradeoff")


def fmt_mean_sd(summary: pd.DataFrame, method: str, metric: str, digits: int = 4) -> str:
    row = metric_summary(summary, method, metric)
    return f"{row['mean']:.{digits}f} ({row['sd']:.{digits}f})"


def make_report(
    data: pd.DataFrame,
    summary: pd.DataFrame,
    pairwise: pd.DataFrame,
    progress: pd.DataFrame,
    reference: dict,
    metadata: dict,
) -> None:
    method_rows = []
    for method in METHOD_ORDER:
        method_rows.append(
            "| "
            + " | ".join(
                [
                    method,
                    fmt_mean_sd(summary, method, "final_hv", 4),
                    fmt_mean_sd(summary, method, "full_budget_hv_auc", 4),
                    fmt_mean_sd(summary, method, "early10_hv_auc", 4),
                    fmt_mean_sd(summary, method, "igd_plus", 4),
                    fmt_mean_sd(summary, method, "voltage_rmse_mV", 3),
                    fmt_mean_sd(summary, method, "temperature_rmse_K", 4),
                ]
            )
            + " |"
        )
    method_table = "\n".join(method_rows)

    full_vs_all = pairwise.loc[
        (pairwise.target_method == "Full framework")
        & (pairwise.metric.isin(PRIMARY_METRICS))
    ]
    contrast_rows = []
    for comparator in METHOD_ORDER:
        if comparator == "Full framework":
            continue
        rows = full_vs_all.loc[full_vs_all.comparator_method == comparator]
        hv = rows.loc[rows.metric == "final_hv"].iloc[0]
        auc = rows.loc[rows.metric == "full_budget_hv_auc"].iloc[0]
        contrast_rows.append(
            "| "
            + " | ".join(
                [
                    comparator,
                    f"{hv['mean_advantage_target_better_positive']:.4f} "
                    f"[{hv['bootstrap_95ci_mean_low']:.4f}, {hv['bootstrap_95ci_mean_high']:.4f}]",
                    f"{int(hv['wins'])}/{int(hv['n_paired_seeds'])} "
                    f"(ties {int(hv['ties'])})",
                    f"{hv['holm_p_34_primary_tests']:.4f}",
                    f"{auc['mean_advantage_target_better_positive']:.4f} "
                    f"[{auc['bootstrap_95ci_mean_low']:.4f}, {auc['bootstrap_95ci_mean_high']:.4f}]",
                    f"{int(auc['wins'])}/{int(auc['n_paired_seeds'])} "
                    f"(ties {int(auc['ties'])})",
                    f"{auc['holm_p_34_primary_tests']:.4f}",
                ]
            )
            + " |"
        )
    contrast_table = "\n".join(contrast_rows)

    best_final = data.groupby("method")["final_hv"].mean().idxmax()
    best_auc = data.groupby("method")["full_budget_hv_auc"].mean().idxmax()
    best_early = data.groupby("method")["early10_hv_auc"].mean().idxmax()
    best_igd = data.groupby("method")["igd_plus"].mean().idxmin()
    best_v = data.groupby("method")["voltage_rmse_mV"].mean().idxmin()
    best_t = data.groupby("method")["temperature_rmse_K"].mean().idxmin()
    delta_full_bo_hv = full_vs_all.loc[
        (full_vs_all.comparator_method == "BO") & (full_vs_all.metric == "final_hv")
    ].iloc[0]
    delta_full_bo_auc = full_vs_all.loc[
        (full_vs_all.comparator_method == "BO")
        & (full_vs_all.metric == "full_budget_hv_auc")
    ].iloc[0]
    progress_pairs = set(zip(progress["seed"], progress["method"]))
    final_pairs = set(zip(data["seed"], data["method"]))
    incomplete_progress = sorted(final_pairs - progress_pairs)
    missing_progress_text = (
        ", ".join(f"{method} / seed {seed}" for seed, method in incomplete_progress)
        if incomplete_progress
        else "none"
    )

    manifest = metadata["manifest"]
    protocol = metadata["protocol"]
    rate_text = ", ".join(manifest["rates"])
    early_lo, early_hi = manifest["early_AUC_DFN"]
    seed_text = ", ".join(str(seed) for seed in metadata["selected"]["order"])

    report = f"""# 实验 2 正式对比结果汇总

## 结果范围

正式归档为 `{manifest.get('method_order', []) and 'main-panel-20261121' or 'main-panel-20261121'}`。固定任务为 {rate_text}、{manifest['window_s']} s 观测窗口和每臂 {manifest['budget_DFN']} 次 rate-level DFN 调用的共同预算。分析单位是配对随机种子，共 {data['seed'].nunique()} 个：{seed_text}。这是一套固定无噪声合成 DFN 数据上的优化器随机性对比，不等同于跨真值、加噪或实测电芯验证。

最终 CSV 含 {len(data)} 行，10 种方法各 12 个种子，没有重复的“方法-种子”组合，所列指标无缺失。参考集合含 {len(reference['reference'])} 个经验非支配点，目标缩放为 0.1 V 与 1 K；IGD+ 是相对该经验参考集的事后描述指标，不是真实 Pareto 前沿误差。

| 方法 | Final HV 均值 (SD) | Full-budget HV-AUC 均值 (SD) | Early-window HV-AUC 均值 (SD) | IGD+ 均值 (SD) | 代表点电压 RMSE mV 均值 (SD) | 代表点温度 RMSE K 均值 (SD) |
|---|---:|---:|---:|---:|---:|---:|
{method_table}

## 配对比较

下表的差值方向统一为“Full framework 优于比较方法”为正值：HV/AUC 使用 Full framework 减比较方法，误差与 IGD+ 使用比较方法减 Full framework。区间是 20,000 次种子级 bootstrap 的均值差 95% percentile 区间；胜数按每个种子的有方向差值计算。Exact p 是 12 个配对差值的双侧精确 sign-flip 检验；Holm 校正范围为实际面板中 17 个配对比较 × 2 个主终点，共 34 项。由于外部基线面板扩展且仅有 12 个种子，此部分作为探索性比较，不把未校正或事后显著性解释为确认性结论。

| 比较方法 | Final HV 均值优势 [95% CI] | 胜数 | Holm p | Full-budget HV-AUC 均值优势 [95% CI] | 胜数 | Holm p |
|---|---:|---:|---:|---:|---:|---:|
{contrast_table}

本批数据中，均值最高的 Final HV 为 **{best_final}**，Full-budget HV-AUC 为 **{best_auc}**，Early-window HV-AUC 为 **{best_early}**；均值最低的 IGD+ 为 **{best_igd}**，代表点电压 RMSE 为 **{best_v}**，代表点温度 RMSE 为 **{best_t}**。这些是样本描述排名，不单独代表显著或普遍优势。

Full framework 相对 BO 的 Final HV 平均配对优势为 {delta_full_bo_hv['mean_advantage_target_better_positive']:.4f}，95% CI [{delta_full_bo_hv['bootstrap_95ci_mean_low']:.4f}, {delta_full_bo_hv['bootstrap_95ci_mean_high']:.4f}]，12 个种子中胜 {int(delta_full_bo_hv['wins'])}、平 {int(delta_full_bo_hv['ties'])}、负 {int(delta_full_bo_hv['losses'])}。Full-budget HV-AUC 平均优势为 {delta_full_bo_auc['mean_advantage_target_better_positive']:.4f}，95% CI [{delta_full_bo_auc['bootstrap_95ci_mean_low']:.4f}, {delta_full_bo_auc['bootstrap_95ci_mean_high']:.4f}]，胜 {int(delta_full_bo_auc['wins'])}、平 {int(delta_full_bo_auc['ties'])}、负 {int(delta_full_bo_auc['losses'])}。

## 图表

1. `figure1_pareto_metrics`：Final HV、全预算 HV-AUC、early 窗口 HV-AUC 与 IGD+ 的逐种子分布。
2. `figure2_representative_fit`：固定平衡规则选择的代表解之电压/温度 RMSE 与 MAE 分布。代表点误差不是整条 Pareto 前沿的逐目标最小值。
3. `figure3_paired_primary_contrasts`：Full framework 相对所有其他方法，以及 BO 相对 8 个新增基线的两个主终点配对差异。所有方法的比较预算一致。
4. `figure4_representative_rmse_tradeoff`：代表解电压与温度 RMSE 的双目标权衡。

每组图均提供矢量 PDF 和 600 dpi PNG。点表示单个种子，均值与 95% bootstrap 区间按图注标示。

## 数据与解释限制

- 本地 `comparison-progress.csv` 有 {len(progress)} 行，较最终文件少 {len(incomplete_progress)} 个方法-种子组合（{missing_progress_text}）；它是较早的状态快照，不作为最终结果来源。图表和统计均使用状态为 completed 的 `comparison-final.csv`。
- `early10_hv_auc` 依归档定义对应 {early_lo}–{early_hi} 次 DFN 调用区间的 early AUC；在 3 个倍率/候选的成本口径下，这相当于完成初始化后的前 10 个候选评价。本文图表沿用原字段名，同时明确该窗口。
- 当前主 CSV 没有逐预算轨迹、达标调用数、运行时间/API token 成本、逐倍率残差、Region 选点诊断或每种子 Pareto 坐标。因此本报告不绘制 anytime 收敛曲线、命中曲线、成本图、Region 机制图或前沿散点图，也不反推 MAE/RMSE 之外的拟合量。
- 比较面板包含 BO 与 Full framework 两个归档方法条目，以及 8 个新增基线；未包含“热启动 + BO、无 Region”的独立 A10 臂。因此这些结果不能单独分离热启动与 Region 的因果作用。CSV 的 `source` 字段标明前两个条目复用了既有归档结果。
- 请在论文定稿前，将当前归档的预算、运行配置、代表解定义和重用结果的来源哈希纳入方法与补充材料，并确认它们与实际实验运行完全一致。

## 文件

- 原始正式汇总、参考集合、清单与配置副本：`source/`
- 描述统计：`tables/method_summary.csv`
- 全部逐种子配对差异：`tables/paired_comparisons.csv`
- 输入完整性审计：`tables/integrity_audit.json`
- 图表：`figures/`
- 可复算脚本：`analyze_comparison.py`
"""
    (ROOT / "analysis_report.md").write_text(report, encoding="utf-8")


def main() -> None:
    TABLES.mkdir(parents=True, exist_ok=True)
    FIGURES.mkdir(parents=True, exist_ok=True)
    data, progress, reference, metadata = validate_inputs()
    data = data.copy()
    data["seed"] = data["seed"].astype(int)
    data.to_csv(TABLES / "per_seed_results.csv", index=False)
    summary = make_summaries(data)
    pairwise = build_pairwise(data)
    write_integrity_audit(data, progress, reference, metadata)
    make_performance_figure(data, summary)
    make_fit_figure(data, summary)
    make_paired_figure(pairwise)
    make_rmse_scatter(data, summary)
    make_report(data, summary, pairwise, progress, reference, metadata)
    print(f"Validated {len(data)} rows across {data['method'].nunique()} methods and {data['seed'].nunique()} seeds.")
    print(f"Outputs: {ROOT}")


if __name__ == "__main__":
    main()
