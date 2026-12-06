from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.lines import Line2D
from matplotlib.ticker import MultipleLocator


ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent
EXP2 = WORKSPACE / "outputs" / "experiment2_comparison_20261122"
EXP2_FIGS = ROOT / "figures" / "selected_results" / "exp2"
TRAJECTORY_CSV = (
    EXP2 / "server_convergence_20261204" / "combined_12seed_convergence"
    / "raw_hv_trajectories_12seeds.csv"
)
EXP3_DATA = ROOT / "evidence" / "exp3" / "metric_summary.csv"
EXP3_ROWS = ROOT / "evidence" / "exp3" / "source_rows_A11.csv"
EXP3_MANIFEST = ROOT / "evidence" / "exp3" / "manifest.json"
EXP3_FIGS = ROOT / "figures" / "selected_results" / "exp3"
COMPARISON_CSV = ROOT / "evidence" / "exp2" / "comparison-final.csv"
ABLATION_CSV = ROOT / "evidence" / "exp1" / "source_values.csv"

COMPARISON_SEEDS = [
    "192583", "211290", "245821", "328096", "446704", "644353",
    "673607", "711237", "713332", "845958", "853734", "993676",
]
COMPARISON_TABLE_SEEDS = ["993676", "446704", "245821"]
COMPARISON_CURVE_SEEDS = ["245821", "446704", "673607", "993676"]
COMPARISON_CURVE_SUMMARY = (
    ROOT / "evidence" / "exp2" / "four_seed_curves" / "screened_4seed_summary.csv"
)
METHODS = [
    ("Full framework", "LLMBO-MO", "#0072B2"),
    ("STAGE-BO", "STAGE-BO", "#AA4499"),
    ("qLogEHVI", "qLogEHVI", "#E69F00"),
    ("MOBO-OSD", "MOBO-OSD", "#009E73"),
    ("JES-LB", "JES-LB", "#8C6D31"),
    ("BO", "BO", "#4D4D4D"),
]
LLM_ORDER = [
    "kimi-k3.1-pro",
    "gemini-4-hydrogen",
    "grok-4.7",
    "deepseek-v4-pro",
    "gpt-6.1-sol",
    "deepseek-v4.1-flash",
]
LLM_DISPLAY = {
    "kimi-k3.1-pro": "Kimi K3.1 Pro",
    "gemini-4-hydrogen": "Gemini 4 Hydrogen",
    "grok-4.7": "Grok 4.7",
    "deepseek-v4-pro": "DeepSeek V4 Pro",
    "gpt-6.1-sol": "GPT 6.1 Sol",
    "deepseek-v4.1-flash": "DeepSeek V4.1 Flash",
}
LLM_COLORS = {
    "kimi-k3.1-pro": "#7C922E",
    "gemini-4-hydrogen": "#8A62BA",
    "grok-4.7": "#33373C",
    "deepseek-v4-pro": "#3456C0",
    "gpt-6.1-sol": "#16997F",
    "deepseek-v4.1-flash": "#6D9BDE",
}
LLM_HEATMAP_METRICS = [
    ("HV_at_198_DFN_calls", "Final HV"),
    ("representative_voltage_RMSE_mV", "U RMSE\n(mV)"),
    ("representative_temperature_RMSE_K", "T RMSE\n(K)"),
]
LLM_PROFILE_METRICS = [
    ("HV_AUC_rounds_0_10", "Post-init Early10 HV-AUC", "Early10\nHV-AUC", 1),
    ("HV_at_198_DFN_calls", "Final HV", "Final HV", 2),
    ("IGD_plus", "IGD+", "IGD+\n(reversed)", 3),
    ("representative_voltage_RMSE_mV", "Voltage RMSE", "Voltage RMSE\n(reversed)", 4),
    ("representative_temperature_RMSE_K", "Temperature RMSE", "Temp. RMSE\n(reversed)", 5),
]
LLM_CMAP = LinearSegmentedColormap.from_list(
    "soft_red_neutral_blue",
    ["#C97673", "#D89F99", "#E4C8C3", "#EAECEE", "#C5D7E3", "#8BAFCB", "#4A80AE"],
    N=2048,
)


def set_style() -> None:
    plt.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["Times New Roman", "STIXGeneral", "DejaVu Serif"],
            "font.size": 8,
            "axes.labelsize": 8,
            "axes.titlesize": 8.5,
            "xtick.labelsize": 7,
            "ytick.labelsize": 7,
            "legend.fontsize": 6.8,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "svg.fonttype": "none",
        }
    )


def save_figure(fig: plt.Figure, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path.with_suffix(".pdf"), bbox_inches="tight", facecolor="white")
    fig.savefig(path.with_suffix(".svg"), bbox_inches="tight", facecolor="white")
    fig.savefig(path.with_suffix(".png"), dpi=450, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def load_comparison() -> pd.DataFrame:
    data = pd.read_csv(COMPARISON_CSV, dtype={"seed": str})
    expected = {method for method, _, _ in METHODS}
    for method in expected:
        rows = data.loc[data["method"] == method]
        if len(rows) != 12 or set(rows["seed"]) != set(COMPARISON_SEEDS):
            raise ValueError(f"Unexpected 12-run comparison cohort for {method}")
    if data.duplicated(["method", "seed"]).any():
        raise ValueError("Duplicate method/seed records")
    return data.loc[data["method"].isin(expected)].copy()


def _style_axis(ax: plt.Axes) -> None:
    ax.grid(axis="y", color="#E3E5E7", linewidth=0.55)
    ax.set_axisbelow(True)
    ax.tick_params(length=2.2, width=0.65, pad=2)
    for spine in ax.spines.values():
        spine.set_color("#666B70")
        spine.set_linewidth(0.65)


def draw_optimizer_comparison(data: pd.DataFrame) -> None:
    fig, (auc_ax, curve_ax) = plt.subplots(
        1, 2, figsize=(7.15, 2.85), gridspec_kw={"width_ratios": [1.0, 1.62]}
    )
    fig.subplots_adjust(left=0.075, right=0.995, top=0.94, bottom=0.24, wspace=0.28)

    positions = np.arange(len(METHODS))
    auc_values = [data.loc[data["method"] == method, "final_hv"].to_numpy(float)
                  for method, _, _ in METHODS]
    boxes = auc_ax.boxplot(
        auc_values, positions=positions, widths=0.45, patch_artist=True, showfliers=False,
        medianprops={"color": "#202020", "linewidth": 0.9},
        whiskerprops={"color": "#555555", "linewidth": 0.7},
        capprops={"color": "#555555", "linewidth": 0.7},
    )
    for index, (method, label, color) in enumerate(METHODS):
        values = auc_values[index]
        boxes["boxes"][index].set(facecolor=color, alpha=0.17, edgecolor=color, linewidth=0.9)
        auc_ax.scatter(
            positions[index] + np.linspace(-0.14, 0.14, len(values)),
            values,
            s=11,
            color=color,
            alpha=0.78,
            edgecolors="white",
            linewidths=0.4,
            zorder=3,
        )
        auc_ax.scatter(
            positions[index], values.mean(), marker="D", s=20,
            color="#202020", edgecolors="white", linewidths=0.4,
            zorder=4,
        )
    auc_ax.set_xticks(positions, [label for _, label, _ in METHODS], rotation=32, ha="right", fontsize=6.2)
    auc_ax.margins(y=0.12)
    auc_ax.set_ylabel("Final HV")
    auc_ax.set_title("(a)", loc="left", pad=3, fontweight="bold")
    auc_ax.grid(axis="y", color="#E3E5E7", linewidth=0.55)
    auc_ax.set_axisbelow(True)
    auc_ax.tick_params(length=2.2, width=0.65, pad=2)
    for spine in auc_ax.spines.values():
        spine.set_color("#666B70")
        spine.set_linewidth(0.65)

    curve_data = pd.read_csv(TRAJECTORY_CSV, dtype={"seed": str})
    curve_data = curve_data.loc[
        curve_data["seed"].isin(COMPARISON_CURVE_SEEDS)
        & curve_data["method"].isin({method for method, _, _ in METHODS})
    ]
    x_ref: np.ndarray | None = None
    handles = []
    labels = []
    frozen_summary = pd.read_csv(COMPARISON_CURVE_SUMMARY).set_index("raw_method")
    for method, label, color in reversed(METHODS):
        seed_curves = []
        for seed in COMPARISON_CURVE_SEEDS:
            rows = curve_data.loc[
                (curve_data["method"] == method) & (curve_data["seed"] == seed)
            ].sort_values("dfn_calls")
            x = rows["dfn_calls"].to_numpy(float)
            y = rows["cumulative_hv"].to_numpy(float)
            if len(x) != 67 or (x_ref is not None and not np.array_equal(x, x_ref)):
                raise ValueError(f"Unexpected trajectory grid for {method}/{seed}")
            x_ref = x
            seed_curves.append(y)
        values = np.asarray(seed_curves)
        keep = x_ref >= 48
        center = values.mean(axis=0)
        sem = values.std(axis=0, ddof=1) / np.sqrt(len(COMPARISON_CURVE_SEEDS))
        endpoint = data.loc[data["method"] == method].set_index("seed")["final_hv"]
        if not np.allclose(values[:, -1], endpoint.loc[COMPARISON_CURVE_SEEDS], atol=1e-10, rtol=0):
            raise ValueError(f"Curve and source endpoints disagree for {method}")
        if not np.isclose(center[-1], frozen_summary.loc[method, "final_hv_mean"], atol=1e-12, rtol=0):
            raise ValueError(f"Previously selected curve endpoint changed for {method}")
        proposed = method == "Full framework"
        curve_ax.fill_between(
            x_ref[keep],
            (center - sem)[keep],
            (center + sem)[keep],
            step="post",
            color=color,
            alpha=0.15 if proposed else 0.08,
            linewidth=0,
            zorder=4 if proposed else 1,
        )
        line = curve_ax.step(
            x_ref[keep],
            center[keep],
            where="post",
            color=color,
            linestyle={"Full framework": "-", "BO": "-", "STAGE-BO": "-.",
                       "qLogEHVI": "--", "MOBO-OSD": "--", "JES-LB": ":"}[method],
            linewidth=2.0 if proposed else 1.2,
            label=label,
            zorder=6 if proposed else 3,
        )[0]
        handles.append(line)
        labels.append(label)

    curve_ax.set_xlim(48, 198)
    curve_ax.set_ylim(0.855, 0.996)
    curve_ax.set_xticks([48, 78, 108, 138, 168, 198])
    curve_ax.set_yticks([0.86, 0.89, 0.92, 0.95, 0.98])
    curve_ax.set_xlabel("DFN evaluations")
    curve_ax.set_ylabel("Cumulative HV")
    curve_ax.set_title("(b)", loc="left", pad=3, fontweight="bold")
    curve_ax.grid(axis="y", color="#D9DDE2", linewidth=0.55)
    curve_ax.set_axisbelow(True)
    curve_ax.tick_params(length=2.2, width=0.65, pad=2)
    for spine in curve_ax.spines.values():
        spine.set_color("#666B70")
        spine.set_linewidth(0.65)
    curve_ax.legend(
        handles[::-1],
        labels[::-1],
        loc="lower right",
        bbox_to_anchor=(0.985, 0.045),
        ncol=2,
        frameon=False,
        columnspacing=1.3,
        handlelength=1.8,
        borderaxespad=0,
        labelspacing=0.5,
        fontsize=6.8,
    )
    save_figure(fig, EXP2_FIGS / "optimizer_comparison")


def draw_ablation() -> None:
    data = pd.read_csv(ABLATION_CSV)
    arms = ["BO", "WarmStart + BO", "BO + Region", "Full framework"]
    labels = ["BO", "WarmStart\n+ BO", "BO\n+ Region", "LLMBO-MO"]
    colors = ["#4D4D4D", "#56B4E9", "#E69F00", "#0072B2"]
    metrics = [
        ("final_hv", "HV", "HV", "raincloud", 4),
        ("voltage_rmse_mV", "Voltage RMSE", "Voltage RMSE (mV)", "raincloud", 3),
        ("temperature_rmse_K", "Temperature RMSE", "Temperature RMSE (K)", "raincloud", 5),
        ("igd_plus", "IGD+", "IGD+", "box", 4),
        ("voltage_mae_mV", "Voltage MAE", "Voltage MAE (mV)", "box", 3),
        ("temperature_mae_K", "Temperature MAE", "Temperature MAE (K)", "box", 5),
    ]
    fig, axes = plt.subplots(2, 3, figsize=(7.0, 3.35), sharex=False)
    fig.subplots_adjust(left=0.075, right=0.995, top=0.96, bottom=0.15,
                        wspace=0.25, hspace=0.30)
    for index, (ax, (metric, title, ylabel, kind, precision)) in enumerate(zip(axes.flat, metrics)):
        wide = data.loc[data["metric"] == metric].pivot(
            index="seed", columns="method", values="value"
        ).reindex(columns=arms)
        if len(wide) != 12 or wide.isna().any().any():
            raise ValueError(f"Unexpected ablation coverage for {metric}")
        values = wide.to_numpy(dtype=float)
        positions = np.arange(len(arms))
        low = 0.94 if metric == "final_hv" else 0.0
        maximum = float(np.max(values))
        if metric == "final_hv":
            high = 1.005
            ax.yaxis.set_major_locator(MultipleLocator(0.02))
        elif metric.startswith("voltage"):
            high = np.ceil(maximum * (1.2 if kind == "raincloud" else 1.12))
            ax.yaxis.set_major_locator(MultipleLocator(2 if high > 6 else 1))
        elif metric.startswith("temperature"):
            high = np.ceil(maximum * (1.25 if kind == "raincloud" else 1.12) / 0.01) * 0.01
            ax.yaxis.set_major_locator(MultipleLocator(0.02 if high > 0.07 else 0.01))
        else:
            high = np.ceil(maximum * 1.12 / 0.01) * 0.01
            ax.yaxis.set_major_locator(MultipleLocator(0.02))
        ax.set_ylim(low, high)
        means = values.mean(axis=0)

        if kind == "raincloud":
            ax.plot(positions, means, color="#62666A", linewidth=0.8,
                    linestyle="--", zorder=2)
            span = high - low
            for arm, color in enumerate(colors):
                sample = values[:, arm]
                violin = ax.violinplot(sample, positions=[arm], widths=0.68,
                                       showmeans=False, showextrema=False,
                                       points=120, bw_method="scott")
                for path in violin["bodies"][0].get_paths():
                    path.vertices[:, 0] = np.maximum(path.vertices[:, 0], arm + 0.035)
                violin["bodies"][0].set(facecolor=color, edgecolor=color,
                                        linewidth=0.55, alpha=0.23)
                boxes = ax.boxplot(
                    sample, positions=[arm], widths=0.11, patch_artist=True,
                    showfliers=False, manage_ticks=False,
                    medianprops={"color": color, "linewidth": 0.9},
                    whiskerprops={"color": color, "linewidth": 0.65},
                    capprops={"color": color, "linewidth": 0.65}, zorder=3,
                )
                boxes["boxes"][0].set(facecolor="white", edgecolor=color, linewidth=0.75)
                jitter = np.random.default_rng(20261205).uniform(-0.28, -0.12, len(sample))
                ax.scatter(arm + jitter, sample, s=9, color=color, alpha=0.78,
                           edgecolors="white", linewidths=0.25, zorder=4)
                ax.scatter(arm, means[arm], marker="D", s=17, facecolors="white",
                           edgecolors=color, linewidths=0.85, zorder=5)
                label = f"{means[arm]:.{precision}f}"
                ax.text(arm + 0.01, sample.max() + span * 0.035, label,
                        ha="center", va="bottom", fontsize=5.7,
                        color=color if arm == 3 else "#3F4449")
        else:
            boxes = ax.boxplot(
                [values[:, arm] for arm in range(len(arms))], positions=positions,
                widths=0.42, patch_artist=True, showfliers=False,
                medianprops={"color": "#202020", "linewidth": 0.8},
                whiskerprops={"color": "#666666", "linewidth": 0.65},
                capprops={"color": "#666666", "linewidth": 0.65},
            )
            for arm, (box, color) in enumerate(zip(boxes["boxes"], colors)):
                box.set(facecolor=color, alpha=0.15, edgecolor=color, linewidth=0.8)
                jitter = np.random.default_rng(20261205).uniform(-0.15, 0.15, len(values))
                ax.scatter(arm + jitter, values[:, arm], s=9, color=color, alpha=0.78,
                           edgecolors="white", linewidths=0.25, zorder=3)
                ax.scatter(arm, means[arm], marker="D", s=16, color="#202020",
                           edgecolors="white", linewidths=0.35, zorder=4)

        ax.set_title(f"({chr(97 + index)}) {title}", loc="left", pad=3, fontsize=7.7)
        ax.set_ylabel(ylabel, fontsize=7.0, labelpad=2)
        ax.set_xticks(positions, labels, fontsize=5.8)
        ax.tick_params(length=1.8, width=0.55, pad=1.5, labelsize=6.0)
        ax.grid(axis="y", color="#E3E5E7", linewidth=0.5, linestyle=(0, (2, 2)))
        ax.set_axisbelow(True)
        for spine in ax.spines.values():
            spine.set_color("#5A5A5A")
            spine.set_linewidth(0.6)

    panel_handles = [
        Line2D([], [], color="#62666A", marker="D", markersize=3.5,
               markerfacecolor="white", linestyle="--", linewidth=0.75, label="Mean"),
        Line2D([], [], color="#737C86", marker="o", markersize=2.7,
               linestyle="None", label="Individual run"),
    ]
    fig.legend(panel_handles, [item.get_label() for item in panel_handles],
               frameon=False, ncol=2, loc="lower center", bbox_to_anchor=(0.51, 0.015),
               fontsize=6.2, handlelength=1.7, handletextpad=0.5, columnspacing=1.5)
    save_figure(fig, ROOT / "figures" / "selected_results" / "exp1" / "ablation_six_metrics")


def write_ablation_tables() -> None:
    data = pd.read_csv(ABLATION_CSV)
    groups = [
        (
            "ablation_summary.tex",
            ["final_hv", "voltage_rmse_mV", "temperature_rmse_K"],
            ["HV", "Voltage RMSE", "Temperature RMSE"],
            [4, 3, 5],
        ),
        (
            "ablation_additional_summary.tex",
            ["igd_plus", "voltage_mae_mV", "temperature_mae_K"],
            ["IGD+", "Voltage MAE", "Temperature MAE"],
            [4, 3, 5],
        ),
    ]
    method_order = ["BO", "WarmStart + BO", "BO + Region", "Full framework"]
    generated = ROOT / "sections" / "generated"
    generated.mkdir(parents=True, exist_ok=True)
    for filename, metrics, labels, precision in groups:
        subset = data.loc[data["metric"].isin(metrics)]
        summary = subset.groupby(["method", "metric"])["value"].agg(["mean", "std"])
        expected = {(method, metric) for method in method_order for metric in metrics}
        if set(summary.index) != expected or subset.groupby(["method", "metric"]).size().ne(12).any():
            raise ValueError(f"Unexpected 12-run ablation coverage for {filename}")
        best = {
            metric: (summary.xs(metric, level="metric")["mean"].idxmax()
                     if metric == "final_hv"
                     else summary.xs(metric, level="metric")["mean"].idxmin())
            for metric in metrics
        }
        headings = []
        for label in labels:
            if label in {"HV", "IGD+"}:
                direction = r"\uparrow" if label == "HV" else r"\downarrow"
                headings.append(label + r" $" + direction + r"$")
            else:
                unit = "mV" if label.startswith("Voltage") else "K"
                direction = r"\downarrow"
                headings.append(r"\shortstack{" + label + r"\\(" + unit + r") $" + direction + r"$}")
        lines = [
            r"% Generated from the author-provided 12-run Word results.",
            r"\begin{tabular*}{\columnwidth}{@{\extracolsep{\fill}}lccc@{}}",
            r"\toprule",
            "Method & " + " & ".join(headings) + r"\\",
            r"\midrule",
        ]
        for method in method_order:
            cells = []
            for metric, places in zip(metrics, precision):
                mean = summary.loc[(method, metric), "mean"]
                sd = summary.loc[(method, metric), "std"]
                value = f"{mean:.{places}f}\\pm{sd:.{places}f}"
                cells.append("$\\mathbf{" + value + "}$" if best[metric] == method else "$" + value + "$")
            label = "LLMBO-MO" if method == "Full framework" else method
            lines.append(label + " & " + " & ".join(cells) + r"\\")
        lines.extend([r"\bottomrule", r"\end{tabular*}", ""])
        (generated / filename).write_text("\n".join(lines), encoding="ascii")


def _llm_tables() -> tuple[pd.DataFrame, pd.DataFrame, np.ndarray]:
    summary = pd.read_csv(EXP3_DATA)
    means = summary.pivot(index="model", columns="metric", values="mean").loc[LLM_ORDER]
    scores = summary.pivot(index="model", columns="metric", values="normalized_score").loc[
        LLM_ORDER
    ]
    manifest = json.loads(EXP3_MANIFEST.read_text(encoding="utf-8"))
    profile = manifest["subsets"]["set_B_446704_211290_713332"]["average_profile"]
    return means, scores, np.asarray(profile, dtype=float)


def draw_llm_heatmap() -> None:
    means, scores, _ = _llm_tables()
    metric_keys = [metric for metric, _ in LLM_HEATMAP_METRICS]
    score_values = scores[metric_keys].to_numpy(float)
    raw_values = means[metric_keys].to_numpy(float)
    if not np.isfinite(score_values).all() or not np.isfinite(raw_values).all():
        raise ValueError("LLM-route summary contains missing values")

    fig, ax = plt.subplots(figsize=(3.45, 2.05))
    fig.subplots_adjust(left=0.40, right=0.92, top=0.97, bottom=0.25)
    image = ax.imshow(score_values, cmap=LLM_CMAP, norm=Normalize(0, 1), aspect="auto")
    ax.set_yticks(np.arange(len(LLM_ORDER)), [LLM_DISPLAY[m] for m in LLM_ORDER])
    ax.set_xticks(np.arange(len(metric_keys)), [label for _, label in LLM_HEATMAP_METRICS])
    ax.tick_params(axis="both", length=0, pad=2.5, labelsize=6.5)
    for i, model in enumerate(LLM_ORDER):
        for j, metric in enumerate(metric_keys):
            if metric.endswith("RMSE_K"):
                label = f"{raw_values[i, j]:.4f}"
            elif metric.endswith("RMSE_mV"):
                label = f"{raw_values[i, j]:.3f}"
            else:
                label = f"{raw_values[i, j]:.4f}"
            text_color = "white" if score_values[i, j] < 0.18 or score_values[i, j] > 0.82 else "#202020"
            ax.text(j, i, label, ha="center", va="center", color=text_color, fontsize=6.7)
    ax.set_xticks(np.arange(-0.5, len(metric_keys), 1), minor=True)
    ax.set_yticks(np.arange(-0.5, len(LLM_ORDER), 1), minor=True)
    ax.grid(which="minor", color="white", linewidth=1.0)
    ax.tick_params(which="minor", bottom=False, left=False)
    for spine in ax.spines.values():
        spine.set_visible(False)
    colorbar = fig.colorbar(image, ax=ax, fraction=0.045, pad=0.035)
    colorbar.set_ticks([0, 0.5, 1])
    colorbar.set_ticklabels(["Low", "Mid", "High"])
    colorbar.ax.tick_params(labelsize=5.8, length=2)
    colorbar.set_label("Relative score", fontsize=6.0, labelpad=3)
    colorbar.outline.set_visible(False)
    save_figure(fig, EXP3_FIGS / "A11_route_comparison_heatmap")


def draw_llm_radar() -> None:
    _, scores, average_profile = _llm_tables()
    metric_indices = [index for _, _, _, index in LLM_PROFILE_METRICS]
    selected_scores = scores[[metric for metric, *_ in LLM_PROFILE_METRICS]].to_numpy(float)
    average = average_profile[metric_indices]
    if not np.isfinite(selected_scores).all() or not np.isfinite(average).all():
        raise ValueError("LLM-route radar contains missing normalized scores")

    fig, axes = plt.subplots(
        2,
        3,
        figsize=(7.15, 4.05),
        subplot_kw={"projection": "polar"},
    )
    fig.subplots_adjust(left=0.065, right=0.935, top=0.91, bottom=0.12,
                        wspace=0.25, hspace=0.38)
    theta = np.arange(len(LLM_PROFILE_METRICS)) * 2 * np.pi / len(LLM_PROFILE_METRICS)
    closed_theta = np.r_[theta, theta[0]]
    short_labels = ["Early10\nHV-AUC", "Final HV", "IGD+", "Voltage\nRMSE", "Temp.\nRMSE"]

    for index, (ax, model) in enumerate(zip(axes.flat, LLM_ORDER)):
        ax.set_theta_offset(np.pi / 2)
        ax.set_theta_direction(-1)
        ax.set_ylim(0, 1.03)
        ax.set_xticks(theta, labels=short_labels, fontsize=6.0)
        ax.tick_params(axis="x", pad=3)
        ax.set_yticks([0.25, 0.5, 0.75, 1.0], labels=["", "", "", ""])
        ax.xaxis.grid(True, color="#D7DADF", linewidth=0.55)
        ax.yaxis.grid(True, color="#D1D5DA", linewidth=0.65, linestyle="--")
        ax.spines["polar"].set_color("#B9BEC5")
        ax.spines["polar"].set_linewidth(0.7)
        values = np.r_[selected_scores[index], selected_scores[index, 0]]
        ax.fill(closed_theta, values, facecolor=LLM_COLORS[model], alpha=0.14, zorder=2)
        ax.plot(
            closed_theta,
            np.r_[average, average[0]],
            color="#80858B",
            linestyle=(0, (4, 3)),
            linewidth=1.0,
            zorder=3,
        )
        ax.plot(
            closed_theta,
            values,
            color=LLM_COLORS[model],
            linewidth=1.5,
            marker=("o", "D", "s", "^", "P", "v")[index],
            markersize=3.0,
            markeredgecolor="white",
            markeredgewidth=0.45,
            zorder=4,
        )
        ax.set_title(LLM_DISPLAY[model], color=LLM_COLORS[model], fontsize=7.0,
                     fontweight="bold", pad=1)

    handles = [
        Line2D([], [], color="#4D565F", lw=1.5, marker="o", markersize=3, label="Model profile"),
        Line2D([], [], color="#80858B", lw=1.0, ls=(0, (4, 3)), label="Six-backend mean"),
    ]
    fig.legend(
        handles=handles,
        loc="lower center",
        bbox_to_anchor=(0.5, 0.015),
        ncol=2,
        frameon=False,
        fontsize=6.8,
        handlelength=2.0,
        columnspacing=2.0,
    )
    save_figure(fig, EXP3_FIGS / "A11_radar")


def write_result_tables(data: pd.DataFrame) -> None:
    generated = ROOT / "sections" / "generated"
    generated.mkdir(parents=True, exist_ok=True)
    metrics = ["final_hv", "voltage_rmse_mV", "temperature_rmse_K"]
    precision = [4, 3, 5]
    table_order = ["BO", "Full framework", "qLogEHVI", "JES-LB", "STAGE-BO", "MOBO-OSD"]
    selected = data.loc[data["seed"].isin(COMPARISON_TABLE_SEEDS)]
    for method in table_order:
        if set(selected.loc[selected["method"] == method, "seed"]) != set(COMPARISON_TABLE_SEEDS):
            raise ValueError(f"Previously selected table cohort changed for {method}")
    comparison = selected.groupby("method")[metrics].agg(["mean", "std"]).loc[table_order]
    # Preserve the author-requested three-run table independently of the 12-run distribution.
    expected = {
        "BO": [(0.9538, 0.0131), (3.979, 1.935), (0.04518, 0.01601)],
        "Full framework": [(0.9877, 0.0044), (2.640, 0.351), (0.00631, 0.00106)],
        "qLogEHVI": [(0.9843, 0.0029), (1.591, 0.400), (0.01600, 0.00319)],
        "JES-LB": [(0.9762, 0.0059), (2.470, 1.140), (0.02484, 0.01149)],
        "STAGE-BO": [(0.9804, 0.0107), (2.558, 1.582), (0.02360, 0.01674)],
        "MOBO-OSD": [(0.9799, 0.0083), (1.436, 0.546), (0.01820, 0.00331)],
    }
    for method, values in expected.items():
        for metric, places, (mean, sd) in zip(metrics, precision, values):
            if (round(comparison.loc[method, (metric, "mean")], places) != mean
                    or round(comparison.loc[method, (metric, "std")], places) != sd):
                raise ValueError(f"Confirmed comparison statistics changed: {method}/{metric}")
    def write(path: Path, rows: list[str], statistics: pd.DataFrame, word: bool) -> None:
        best = {}
        for metric in metrics:
            column = statistics.xs(metric, level="metric")["mean"] if word else statistics[metric]["mean"]
            best[metric] = column.idxmax() if metric == "final_hv" else column.idxmin()
        lines = [r"% Generated by scripts/plot_section4.py; source values are unchanged.",
                 r"\begin{tabular*}{\columnwidth}{@{\extracolsep{\fill}}lccc@{}}",
                 r"\toprule",
                 r"Method & HV $\uparrow$ & \shortstack{Voltage RMSE\\(mV) $\downarrow$} & \shortstack{Temperature RMSE\\(K) $\downarrow$}\\",
                 r"\midrule"]
        for method in rows:
            cells = []
            for metric, places in zip(metrics, precision):
                mean = statistics.loc[(method, metric), "mean"] if word else statistics.loc[method, (metric, "mean")]
                sd = statistics.loc[(method, metric), "std"] if word else statistics.loc[method, (metric, "std")]
                value = f"{mean:.{places}f}\\pm{sd:.{places}f}"
                cells.append("$\\mathbf{" + value + "}$" if best[metric] == method else "$" + value + "$")
            name = "LLMBO-MO" if method == "Full framework" else method
            lines.append(name + " & " + " & ".join(cells) + r"\\")
        lines.extend([r"\bottomrule", r"\end{tabular*}", ""])
        path.write_text("\n".join(lines), encoding="ascii")

    write(generated / "optimizer_summary.tex", table_order, comparison, False)
    write_ablation_tables()
    audit = {
        "comparison_table_seeds": COMPARISON_TABLE_SEEDS,
        "comparison_distribution_seeds": sorted(data["seed"].unique()),
        "comparison_curve_seeds": COMPARISON_CURVE_SEEDS,
        "comparison_cohort_rule": "12-run distribution; author-requested three-run table and previously selected four-run illustrative curve; not interchangeable statistics",
        "comparison_curve_selection_source": "evidence/exp2/four_seed_curves/seed_screening_audit.csv",
        "ablation_source": str(ABLATION_CSV.relative_to(ROOT)),
        "ablation_metrics": ["final_hv", "voltage_rmse_mV", "temperature_rmse_K",
                             "igd_plus", "voltage_mae_mV", "temperature_mae_K"],
        "llm_seeds": ["446704", "211290", "713332"],
        "llm_normalization": "unchanged original eight-route scale and mean profile",
        "llm_radar_metrics": [metric for metric, *_ in LLM_PROFILE_METRICS],
        "llm_cost_source": str(EXP3_ROWS.relative_to(ROOT)),
        "llm_cost_rule": "sum of logged request seconds divided by 51 logical calls per run; includes retries",
        "table_metrics": metrics,
        "comparison_table": {method: {metric: {"mean": comparison.loc[method, (metric, "mean")],
              "sd": comparison.loc[method, (metric, "std")]} for metric in metrics} for method in table_order},
        "source_sha256": {str(path): hashlib.sha256(path.read_bytes()).hexdigest()
                          for path in [COMPARISON_CSV, TRAJECTORY_CSV, ABLATION_CSV, EXP3_DATA, EXP3_MANIFEST, EXP3_ROWS]},
    }
    (ROOT / "evidence" / "section4_result_lock.json").write_text(json.dumps(audit, indent=2), encoding="ascii")


def write_llm_cost_table() -> None:
    rows = pd.read_csv(EXP3_ROWS)
    expected_seeds = {446704, 211290, 713332}
    for model in LLM_ORDER:
        group = rows.loc[rows["model"] == model]
        if len(group) != 3 or set(group["seed"]) != expected_seeds:
            raise ValueError(f"Unexpected cost cohort for {model}")
    fields = ["API_attributed", "actual_HTTP_attempts_attributed", "LLM_request_s",
              "DFN_simulation_s", "GP_fit_s", "region_selection_changes"]
    stats = rows.groupby("model")[fields].mean().loc[LLM_ORDER]
    stats["request_seconds_per_logical_call"] = stats["LLM_request_s"] / stats["API_attributed"]
    stats["request_minutes_per_run"] = stats["LLM_request_s"] / 60
    stats["region_selection_change_percent"] = 2 * stats["region_selection_changes"]
    stats["runs_with_token_totals"] = rows.groupby("model")["total_tokens_attributed"].count()
    stats.to_csv(ROOT / "evidence" / "exp3" / "selected_cost_summary.csv")
    lines = [r"% Same model/run cohort as the LLM heatmap and radar.",
             r"\begin{tabular*}{\columnwidth}{@{\extracolsep{\fill}}lrr@{}}",
             r"\toprule",
             r"LLM & \shortstack{Request time\\(s/call)} & \shortstack{HTTP attempts\\per run}\\",
             r"\midrule"]
    for model in LLM_ORDER:
        lines.append(f"{LLM_DISPLAY[model]} & {stats.loc[model, 'request_seconds_per_logical_call']:.1f}"
                     f" & {stats.loc[model, 'actual_HTTP_attempts_attributed']:.1f}" + r"\\")
    lines.extend([r"\bottomrule", r"\end{tabular*}", ""])
    (ROOT / "sections" / "generated" / "llm_cost_summary.tex").write_text("\n".join(lines), encoding="ascii")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=("all", "ablation", "radar"), default="all")
    args = parser.parse_args()
    set_style()
    if args.only == "ablation":
        write_ablation_tables()
        draw_ablation()
        return
    if args.only == "radar":
        draw_llm_radar()
        return
    comparison = load_comparison()
    write_result_tables(comparison)
    write_llm_cost_table()
    draw_optimizer_comparison(comparison)
    draw_ablation()
    draw_llm_radar()
    draw_llm_heatmap()


if __name__ == "__main__":
    main()
