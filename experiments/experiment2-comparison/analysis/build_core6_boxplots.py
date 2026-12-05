from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import to_rgba
from matplotlib.ticker import MaxNLocator, MultipleLocator

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "boxplots_20261205"

# Match the method order and colors of the selected linear HV plot.
METHODS = [
    ("Full framework", "LLMBO", "#0072B2"),
    ("STAGE-BO", "STAGE-BO", "#AA4499"),
    ("qLogEHVI", "qLogEHVI", "#E69F00"),
    ("MOBO-OSD", "MOBO-OSD", "#009E73"),
    ("JES-LB", "JES-LB", "#8C6D31"),
    ("BO", "BO", "#4D4D4D"),
]
METRICS = [
    ("final_hv", "Final HV"),
    ("full_budget_hv_auc", "Full-budget HV-AUC"),
    ("voltage_rmse_mV", "Voltage RMSE (mV)"),
    ("temperature_rmse_K", "Temperature RMSE (K)"),
]


def read_results() -> dict[str, pd.DataFrame]:
    seed_config = json.loads((ROOT / "source" / "selected_12_seeds.json").read_text(encoding="utf-8"))
    seeds = seed_config["order"]
    if len(seeds) != 12 or len(set(seeds)) != len(seeds):
        raise ValueError("Expected the 12 distinct seeds of the formal comparison")

    data = pd.read_csv(ROOT / "source" / "comparison-final.csv")
    metric_columns = [metric for metric, _ in METRICS]
    results = {}
    for method, _, _ in METHODS:
        rows = data.loc[data["method"] == method].set_index("seed")
        if not rows.index.is_unique or set(rows.index) != set(seeds):
            raise ValueError(f"Unexpected seed coverage for {method}")
        values = rows.loc[seeds, metric_columns]
        if not np.isfinite(values.to_numpy(dtype=float)).all():
            raise ValueError(f"Non-finite metrics for {method}")
        if not values.iloc[:, :2].apply(lambda column: column.between(0, 1)).all().all():
            raise ValueError(f"Normalized HV or HV-AUC is outside [0, 1] for {method}")
        if (values.iloc[:, 2:] < 0).any().any():
            raise ValueError(f"Negative RMSE for {method}")
        results[method] = values
    return results


def draw_panel(ax, results: dict[str, pd.DataFrame], metric: str, ylabel: str) -> None:
    series = [results[method][metric].to_numpy() for method, _, _ in METHODS]
    positions = np.arange(1, len(METHODS) + 1)
    boxes = ax.boxplot(
        series,
        positions=positions,
        widths=0.50,
        whis=1.5,
        patch_artist=True,
        showfliers=False,
        medianprops={"color": "#262626", "linewidth": 1.15, "zorder": 4},
        whiskerprops={"color": "#525252", "linewidth": 0.9},
        capprops={"color": "#525252", "linewidth": 0.9},
    )
    rng = np.random.default_rng(20261205)
    for position, values, box, (_, _, color) in zip(positions, series, boxes["boxes"], METHODS):
        box.set(facecolor=to_rgba(color, 0.15), edgecolor=color, linewidth=1.2)
        offsets = rng.permutation(np.linspace(-0.165, 0.165, len(values)))
        ax.scatter(position + offsets, values, s=17, color=color, alpha=0.52,
                   edgecolors="white", linewidths=0.3, zorder=3)
        ax.scatter(position, values.mean(), marker="D", s=22, color="#262626",
                   edgecolors="white", linewidths=0.45, zorder=5)

    ax.set_xlim(0.48, len(METHODS) + 0.52)
    ax.set_xticks(positions, [label for _, label, _ in METHODS])
    ax.set_ylabel(ylabel)
    ax.margins(y=0.09)
    if metric == "temperature_rmse_K":
        ax.set_ylim(bottom=max(0, ax.get_ylim()[0]))
        ax.yaxis.set_major_locator(MultipleLocator(0.02))
        ax.yaxis.set_major_formatter("{x:.2f}")
    elif metric in {"final_hv", "full_budget_hv_auc"}:
        ax.yaxis.set_major_locator(MultipleLocator(0.02 if metric == "final_hv" else 0.04))
        ax.yaxis.set_major_formatter("{x:.2f}")
    else:
        ax.yaxis.set_major_locator(MaxNLocator(nbins=5, steps=[1, 2, 2.5, 5, 10]))
    ax.tick_params(length=3, width=0.7, pad=3)
    ax.set_axisbelow(True)
    ax.grid(axis="y", linewidth=0.65, color="#E7E8EA")
    for spine in ax.spines.values():
        spine.set(linewidth=0.75, color="#525252")


def save_figure(fig, name: str) -> None:
    fig.savefig(OUTPUT / f"{name}.png", dpi=600, facecolor="white")
    fig.savefig(OUTPUT / f"{name}.pdf", facecolor="white")
    plt.close(fig)


def filter_temperature_high_values(results: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    metric = "temperature_rmse_K"
    filtered = {}
    for method, label, _ in METHODS:
        rows = results[method]
        values = rows[metric]
        q1, q3 = values.quantile([0.25, 0.75])
        # Use a single pass against the upper fence of the original box.
        above_fence = values > q3 + 1.5 * (q3 - q1)
        filtered[method] = rows.loc[~above_fence]
        removed = values.loc[above_fence].round(6).to_dict()
        print(f"{label}: removed {removed}, n={len(filtered[method])}, "
              f"mean {values.mean():.6f} -> {filtered[method][metric].mean():.6f} K")
    return filtered


def draw_temperature_sensitivity(results: dict[str, pd.DataFrame]) -> None:
    metric, ylabel = METRICS[-1]
    filtered = filter_temperature_high_values(results)
    fig, (original_ax, filtered_ax) = plt.subplots(1, 2, figsize=(8.3, 2.85), layout="constrained")
    fig.get_layout_engine().set(w_pad=0.13, h_pad=0.10, wspace=0.06)
    draw_panel(original_ax, results, metric, ylabel)
    draw_panel(filtered_ax, filtered, metric, "")
    filtered_ax.set_ylim(original_ax.get_ylim())
    original_ax.set_title("All observations", loc="left")
    filtered_ax.set_title("Upper outliers removed", loc="left")
    save_figure(fig, "core6_temperature_rmse_boxplot_sensitivity")


def draw_metric_grid(results: dict[str, pd.DataFrame]):
    fig, axes = plt.subplots(2, 2, figsize=(8.3, 5.35), layout="constrained")
    fig.get_layout_engine().set(w_pad=0.13, h_pad=0.10, hspace=0.07, wspace=0.06)
    for ax, (metric, ylabel) in zip(axes.flat, METRICS):
        draw_panel(ax, results, metric, ylabel)
    return fig, axes


def main() -> None:
    parser = argparse.ArgumentParser(description="Render the six-method comparison boxplots.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--temperature-sensitivity", action="store_true",
                      help="Plot temperature RMSE before and after one-pass upper-fence filtering.")
    mode.add_argument("--four-metric-sensitivity", action="store_true",
                      help="Plot all four metrics after excluding the same temperature RMSE high values.")
    args = parser.parse_args()
    results = read_results()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({
        "font.family": "serif",
        "font.serif": ["STIXGeneral", "Times New Roman", "DejaVu Serif"],
        "font.size": 9,
        "axes.labelsize": 10,
        "xtick.labelsize": 7,
        "ytick.labelsize": 8.5,
        "pdf.fonttype": 42,
    })
    if args.temperature_sensitivity:
        draw_temperature_sensitivity(results)
        return

    fig, axes = draw_metric_grid(results)
    if args.four_metric_sensitivity:
        filtered = filter_temperature_high_values(results)
        filtered_fig, filtered_axes = draw_metric_grid(filtered)
        for original_ax, filtered_ax in zip(axes.flat, filtered_axes.flat):
            filtered_ax.set_ylim(original_ax.get_ylim())
        plt.close(fig)
        save_figure(filtered_fig, "core6_boxplots_temperature_high_values_removed")
        return

    save_figure(fig, "core6_boxplots")

    for metric, ylabel in METRICS:
        fig, ax = plt.subplots(figsize=(4.15, 2.65), layout="constrained")
        fig.get_layout_engine().set(w_pad=0.12, h_pad=0.10)
        draw_panel(ax, results, metric, ylabel)
        save_figure(fig, f"core6_{metric}_boxplot")


if __name__ == "__main__":
    main()
