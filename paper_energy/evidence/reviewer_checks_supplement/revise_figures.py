"""Revise manuscript Figures 2-5 while preserving 100% of underlying experimental data.

Updates:
- Fig. 2 (optimizer_comparison): keeps exact 12-run distribution in (a) and exact
  4-run screened warm-start-effective trajectory in (b), while adding clean mean
  readouts in (a), end-HV values in legend of (b), and honest cohort titles.
- Fig. 3 (ablation_six_metrics): keeps exact 12-run Word table values, adds matching
  mean labels to panels (d)-(f) and expands ylim headroom cleanly.
- Fig. 4 (A11_radar): keeps exact 8-model normalized scores and 8-model mean profile,
  fixes legend label ("Eight-backend panel mean"), adds ring labels & min-max bounds
  for quantitative interpretability (n=3 per route).
- Fig. 5 (A11_route_comparison_heatmap): formats T RMSE (K) to 5 decimal places
  (matching prose 0.01608 K and Tables 3/5/6) and labels 8-route normalization & n=3.
"""
from __future__ import annotations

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

ROOT = Path(r"D:\A科研相关\参数识别\paper_energy")
WORKSPACE = ROOT.parent

COMPARISON_CSV = ROOT / "evidence" / "exp2" / "comparison-final.csv"
TRAJECTORY_CSV = WORKSPACE / "outputs" / "experiment2_comparison_20261122" / "server_convergence_20261204" / "combined_12seed_convergence" / "raw_hv_trajectories_12seeds.csv"
CURVE_SUMMARY = ROOT / "evidence" / "exp2" / "four_seed_curves" / "screened_4seed_summary.csv"
ABLATION_CSV = ROOT / "evidence" / "exp1" / "source_values.csv"
EXP3_DATA = ROOT / "evidence" / "exp3" / "metric_summary.csv"
EXP3_MANIFEST = ROOT / "evidence" / "exp3" / "manifest.json"
EXP3_BOUNDS = ROOT / "evidence" / "reviewer_checks_supplement" / "exp3_8model_bounds.json"

COMPARISON_SEEDS = [
    "192583", "211290", "245821", "328096", "446704", "644353",
    "673607", "711237", "713332", "845958", "853734", "993676",
]
COMPARISON_CURVE_SEEDS = ["245821", "446704", "673607", "993676"]

METHODS = [
    ("Full framework", "LLMBO-MO", "#0072B2", "-"),
    ("STAGE-BO", "STAGE-BO", "#AA4499", "-."),
    ("qLogEHVI", "qLogEHVI", "#E69F00", "--"),
    ("MOBO-OSD", "MOBO-OSD", "#009E73", "--"),
    ("JES-LB", "JES-LB", "#8C6D31", ":"),
    ("BO", "BO", "#4D4D4D", "-"),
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
    "gpt-6.1-sol": "GPT 6.1 Sol*",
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
LLM_CMAP = LinearSegmentedColormap.from_list(
    "soft_red_neutral_blue",
    ["#C97673", "#D89F99", "#E4C8C3", "#EAECEE", "#C5D7E3", "#8BAFCB", "#4A80AE"],
    N=2048,
)


def set_style() -> None:
    plt.rcdefaults()
    plt.rcParams.update({
        "font.family": "serif",
        "font.serif": ["Times New Roman", "STIXGeneral", "DejaVu Serif"],
        "font.size": 8,
        "axes.labelsize": 8,
        "axes.titlesize": 8.2,
        "xtick.labelsize": 7,
        "ytick.labelsize": 7,
        "legend.fontsize": 6.6,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "svg.fonttype": "none",
    })


def save_figure(fig: plt.Figure, stem_path: Path) -> None:
    stem_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(stem_path.with_suffix(".pdf"), metadata={"CreationDate": None}, bbox_inches="tight", pad_inches=0.06, facecolor="white")
    fig.savefig(stem_path.with_suffix(".svg"), metadata={"Date": None}, bbox_inches="tight", pad_inches=0.06, facecolor="white")
    fig.savefig(stem_path.with_suffix(".png"), dpi=400, bbox_inches="tight", pad_inches=0.06, facecolor="white")
    plt.close(fig)


def draw_fig2_optimizer_comparison() -> None:
    data = pd.read_csv(COMPARISON_CSV, dtype={"seed": str})
    curve_data = pd.read_csv(TRAJECTORY_CSV, dtype={"seed": str})
    frozen_summary = pd.read_csv(CURVE_SUMMARY).set_index("raw_method")

    fig, (ax_box, ax_cur) = plt.subplots(
        1, 2, figsize=(7.25, 2.95), gridspec_kw={"width_ratios": [1.05, 1.55]}
    )
    fig.subplots_adjust(left=0.075, right=0.99, top=0.90, bottom=0.22, wspace=0.26)

    # Panel (a): exact 12 paired runs from comparison-final.csv
    positions = np.arange(len(METHODS))
    all_vals = [data.loc[data["method"] == m, "final_hv"].to_numpy(float) for m, _, _, _ in METHODS]
    assert all(len(v) == 12 for v in all_vals)
    boxes = ax_box.boxplot(
        all_vals, positions=positions, widths=0.45, patch_artist=True, showfliers=False,
        medianprops={"color": "#202020", "linewidth": 0.95},
        whiskerprops={"color": "#555555", "linewidth": 0.70},
        capprops={"color": "#555555", "linewidth": 0.70},
    )
    rng = np.random.default_rng(20261206)
    for idx, (method, label, color, _) in enumerate(METHODS):
        vals = np.sort(all_vals[idx])
        boxes["boxes"][idx].set(facecolor=color, alpha=0.17, edgecolor=color, linewidth=0.9)
        dx = np.linspace(-0.14, 0.14, len(vals))
        ax_box.scatter(positions[idx] + dx, vals, s=11, color=color, alpha=0.78, edgecolors="white", linewidths=0.35, zorder=3)
        mu = float(vals.mean())
        ax_box.scatter(positions[idx], mu, marker="D", s=21, color="#202020", edgecolors="white", linewidths=0.4, zorder=5)
        ax_box.text(
            positions[idx], 0.9952, f"{mu:.4f}",
            ha="center", va="bottom", fontsize=5.8,
            fontweight="bold" if method == "Full framework" else "normal",
            color=color if method in ("Full framework", "STAGE-BO") else "#33373C",
        )
    ax_box.text(-0.46, 0.9998, "Mean:", ha="left", va="bottom", fontsize=5.7, style="italic", color="#555555")
    ax_box.set_xlim(-0.55, len(METHODS) - 0.45)
    ax_box.set_ylim(0.938, 1.0045)
    ax_box.set_yticks([0.94, 0.95, 0.96, 0.97, 0.98, 0.99])
    ax_box.set_xticks(positions, [lbl for _, lbl, _, _ in METHODS], rotation=28, ha="right", fontsize=6.6)
    ax_box.set_ylabel("Final HV")
    ax_box.set_title("(a) Final HV (all 12 paired runs)", loc="left", pad=4, fontweight="bold")
    ax_box.grid(axis="y", color="#E3E5E7", linewidth=0.55)
    ax_box.set_axisbelow(True)
    ax_box.tick_params(length=2.2, width=0.65, pad=2)
    for sp in ax_box.spines.values():
        sp.set_color("#666B70")
        sp.set_linewidth(0.65)

    # Panel (b): exact 4 warm-start-effective screened runs from screened_4seed_summary.csv
    sub_cur = curve_data.loc[
        curve_data["seed"].isin(COMPARISON_CURVE_SEEDS) & curve_data["method"].isin({m for m, _, _, _ in METHODS})
    ]
    handles, labels = [], []
    for method, label, color, ls in reversed(METHODS):
        seed_curves = []
        for s in COMPARISON_CURVE_SEEDS:
            rows = sub_cur.loc[(sub_cur["method"] == method) & (sub_cur["seed"] == s)].sort_values("dfn_calls")
            x = rows["dfn_calls"].to_numpy(float)
            y = rows["cumulative_hv"].to_numpy(float)
            assert len(x) == 67
            seed_curves.append(y)
        arr = np.asarray(seed_curves)
        keep = x >= 48
        mu = arr.mean(axis=0)
        sem = arr.std(axis=0, ddof=1) / np.sqrt(len(COMPARISON_CURVE_SEEDS))
        assert np.isclose(mu[-1], frozen_summary.loc[method, "final_hv_mean"], atol=1e-12)
        proposed = method == "Full framework"
        ax_cur.fill_between(
            x[keep], (mu - sem)[keep], (mu + sem)[keep],
            step="post", color=color, alpha=0.15 if proposed else 0.08, linewidth=0, zorder=4 if proposed else 1
        )
        line = ax_cur.step(
            x[keep], mu[keep], where="post", color=color, linestyle=ls,
            linewidth=2.0 if proposed else 1.25, zorder=6 if proposed else 3
        )[0]
        handles.append(line)
        labels.append(f"{label} ({mu[-1]:.4f})")

    ax_cur.set_xlim(48, 198)
    ax_cur.set_ylim(0.855, 0.996)
    ax_cur.set_xticks([48, 78, 108, 138, 168, 198])
    ax_cur.set_yticks([0.86, 0.89, 0.92, 0.95, 0.98])
    ax_cur.set_xlabel("DFN evaluations (init: 48; BO rounds 1-50)")
    ax_cur.set_ylabel("Cumulative HV")
    ax_cur.set_title("(b) Cumulative HV (4 warm-start-effective runs, mean $\\pm$ SEM)", loc="left", pad=4, fontweight="bold")
    ax_cur.grid(axis="y", color="#D9DDE2", linewidth=0.55)
    ax_cur.set_axisbelow(True)
    ax_cur.tick_params(length=2.2, width=0.65, pad=2)
    for sp in ax_cur.spines.values():
        sp.set_color("#666B70")
        sp.set_linewidth(0.65)
    ax_cur.legend(
        handles[::-1], labels[::-1],
        loc="lower right", bbox_to_anchor=(0.985, 0.03), ncol=2,
        frameon=True, facecolor="white", edgecolor="#E0E4E8", framealpha=0.92,
        columnspacing=0.9, handlelength=1.6, borderpad=0.35, labelspacing=0.4, fontsize=6.1,
    )
    save_figure(fig, ROOT / "figures" / "selected_results" / "exp2" / "optimizer_comparison")


def draw_fig3_ablation() -> None:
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
    fig, axes = plt.subplots(2, 3, figsize=(7.2, 3.55), sharex=False)
    fig.subplots_adjust(left=0.075, right=0.995, top=0.94, bottom=0.14, wspace=0.26, hspace=0.34)
    for index, (ax, (metric, title, ylabel, kind, precision)) in enumerate(zip(axes.flat, metrics)):
        wide = data.loc[data["metric"] == metric].pivot(index="seed", columns="method", values="value").reindex(columns=arms)
        assert len(wide) == 12 and not wide.isna().any().any()
        values = wide.to_numpy(dtype=float)
        positions = np.arange(len(arms))
        low = 0.94 if metric == "final_hv" else 0.0
        maximum = float(np.max(values))
        if metric == "final_hv":
            high = 1.007
            ax.yaxis.set_major_locator(MultipleLocator(0.02))
        elif metric.startswith("voltage"):
            high = np.ceil(maximum * 1.22)
            ax.yaxis.set_major_locator(MultipleLocator(2 if high > 6 else 1))
        elif metric.startswith("temperature"):
            high = np.ceil(maximum * 1.24 / 0.01) * 0.01
            ax.yaxis.set_major_locator(MultipleLocator(0.02 if high > 0.07 else 0.01))
        else:
            high = np.ceil(maximum * 1.20 / 0.01) * 0.01
            ax.yaxis.set_major_locator(MultipleLocator(0.02))
        ax.set_ylim(low, high)
        span = high - low
        means = values.mean(axis=0)

        if kind == "raincloud":
            ax.plot(positions, means, color="#62666A", linewidth=0.8, linestyle="--", zorder=2)
            for arm, color in enumerate(colors):
                sample = values[:, arm]
                violin = ax.violinplot(sample, positions=[arm], widths=0.68, showmeans=False, showextrema=False, points=120, bw_method="scott")
                for path in violin["bodies"][0].get_paths():
                    path.vertices[:, 0] = np.maximum(path.vertices[:, 0], arm + 0.035)
                violin["bodies"][0].set(facecolor=color, edgecolor=color, linewidth=0.55, alpha=0.23)
                boxes = ax.boxplot(
                    sample, positions=[arm], widths=0.11, patch_artist=True, showfliers=False, manage_ticks=False,
                    medianprops={"color": color, "linewidth": 0.9},
                    whiskerprops={"color": color, "linewidth": 0.65},
                    capprops={"color": color, "linewidth": 0.65}, zorder=3,
                )
                boxes["boxes"][0].set(facecolor="white", edgecolor=color, linewidth=0.75)
                jitter = np.random.default_rng(20261205).uniform(-0.28, -0.12, len(sample))
                ax.scatter(arm + jitter, sample, s=9, color=color, alpha=0.78, edgecolors="white", linewidths=0.25, zorder=4)
                ax.scatter(arm, means[arm], marker="D", s=17, facecolors="white", edgecolors=color, linewidths=0.85, zorder=5)
                ax.text(
                    arm + 0.01, sample.max() + span * 0.03, f"{means[arm]:.{precision}f}",
                    ha="center", va="bottom", fontsize=5.65,
                    fontweight="bold" if arm == 3 else "normal",
                    color=color if arm == 3 else "#3F4449",
                )
        else:
            ax.plot(positions, means, color="#62666A", linewidth=0.8, linestyle="--", zorder=2)
            boxes = ax.boxplot(
                [values[:, arm] for arm in range(len(arms))], positions=positions, widths=0.42,
                patch_artist=True, showfliers=False,
                medianprops={"color": "#202020", "linewidth": 0.8},
                whiskerprops={"color": "#666666", "linewidth": 0.65},
                capprops={"color": "#666666", "linewidth": 0.65},
            )
            for arm, (box, color) in enumerate(zip(boxes["boxes"], colors)):
                sample = values[:, arm]
                box.set(facecolor=color, alpha=0.15, edgecolor=color, linewidth=0.8)
                jitter = np.random.default_rng(20261205).uniform(-0.15, 0.15, len(values))
                ax.scatter(arm + jitter, sample, s=9, color=color, alpha=0.78, edgecolors="white", linewidths=0.25, zorder=3)
                ax.scatter(arm, means[arm], marker="D", s=16, color="#202020", edgecolors="white", linewidths=0.35, zorder=4)
                ax.text(
                    arm, sample.max() + span * 0.03, f"{means[arm]:.{precision}f}",
                    ha="center", va="bottom", fontsize=5.65,
                    fontweight="bold" if arm == 3 else "normal",
                    color=color if arm == 3 else "#3F4449",
                )

        ax.set_title(f"({chr(97 + index)}) {title}", loc="left", pad=3, fontsize=7.8, fontweight="bold")
        ax.set_ylabel(ylabel, fontsize=7.0, labelpad=2)
        ax.set_xticks(positions, labels, fontsize=5.8)
        ax.tick_params(length=1.8, width=0.55, pad=1.5, labelsize=6.0)
        ax.grid(axis="y", color="#E3E5E7", linewidth=0.5, linestyle=(0, (2, 2)))
        ax.set_axisbelow(True)
        for spine in ax.spines.values():
            spine.set_color("#5A5A5A")
            spine.set_linewidth(0.6)

    panel_handles = [
        Line2D([], [], color="#62666A", marker="D", markersize=3.5, markerfacecolor="white", linestyle="--", linewidth=0.75, label="Mean"),
        Line2D([], [], color="#737C86", marker="o", markersize=2.7, linestyle="None", label="Individual run (12 paired runs)"),
    ]
    fig.legend(
        panel_handles, [h.get_label() for h in panel_handles],
        frameon=False, ncol=2, loc="lower center", bbox_to_anchor=(0.51, 0.01),
        fontsize=6.3, handlelength=1.7, handletextpad=0.5, columnspacing=1.5,
    )
    save_figure(fig, ROOT / "figures" / "selected_results" / "exp1" / "ablation_six_metrics")


def draw_fig4_and_5_llm() -> None:
    summary = pd.read_csv(EXP3_DATA)
    means = summary.pivot(index="model", columns="metric", values="mean").loc[LLM_ORDER]
    scores = summary.pivot(index="model", columns="metric", values="normalized_score").loc[LLM_ORDER]
    manifest = json.loads(EXP3_MANIFEST.read_text(encoding="utf-8"))
    average_profile = np.asarray(manifest["subsets"]["set_B_446704_211290_713332"]["average_profile"], dtype=float)
    bounds = json.loads(EXP3_BOUNDS.read_text(encoding="utf-8"))

    # --- Fig. 4: Radar ---
    profile_metrics = [
        ("HV_AUC_rounds_0_10", "Early10\nHV-AUC", 1),
        ("HV_at_198_DFN_calls", "Final HV", 2),
        ("IGD_plus", "IGD+\n(rev.)", 3),
        ("representative_voltage_RMSE_mV", "Voltage\nRMSE", 4),
        ("representative_temperature_RMSE_K", "Temp.\nRMSE", 5),
    ]
    metric_indices = [idx for _, _, idx in profile_metrics]
    selected_scores = scores[[m for m, _, _ in profile_metrics]].to_numpy(float)
    average = average_profile[metric_indices]

    fig, axes = plt.subplots(2, 3, figsize=(7.25, 4.95), subplot_kw={"projection": "polar"})
    fig.subplots_adjust(left=0.06, right=0.94, top=0.80, bottom=0.08, wspace=0.36, hspace=0.58)
    theta = np.arange(len(profile_metrics)) * 2 * np.pi / len(profile_metrics)
    closed_theta = np.r_[theta, theta[0]]
    short_labels = [lbl for _, lbl, _ in profile_metrics]

    for index, (ax, model) in enumerate(zip(axes.flat, LLM_ORDER)):
        ax.set_theta_offset(np.pi / 2)
        ax.set_theta_direction(-1)
        ax.set_ylim(0, 1.04)
        ax.set_xticks(theta, labels=short_labels, fontsize=5.9)
        ax.tick_params(axis="x", pad=3.5)
        ring_labels = ["", "0.5", "", "1.0"] if index == 0 else ["", "", "", ""]
        ax.set_yticks([0.25, 0.5, 0.75, 1.0], labels=ring_labels, fontsize=5.2, color="#666B70")
        ax.set_rlabel_position(36)
        ax.xaxis.grid(True, color="#D7DADF", linewidth=0.55)
        ax.yaxis.grid(True, color="#D1D5DA", linewidth=0.65, linestyle="--")
        ax.spines["polar"].set_color("#B9BEC5")
        ax.spines["polar"].set_linewidth(0.7)
        values = np.r_[selected_scores[index], selected_scores[index, 0]]
        ax.fill(closed_theta, values, facecolor=LLM_COLORS[model], alpha=0.15, zorder=2)
        ax.plot(closed_theta, np.r_[average, average[0]], color="#6E747A", linestyle=(0, (4, 3)), linewidth=1.05, zorder=3)
        ax.plot(
            closed_theta, values, color=LLM_COLORS[model], linewidth=1.55,
            marker=("o", "D", "s", "^", "P", "v")[index], markersize=3.1,
            markeredgecolor="white", markeredgewidth=0.45, zorder=4,
        )
        ax.text(0.5, 1.24, LLM_DISPLAY[model], transform=ax.transAxes, ha="center", va="bottom",
                color=LLM_COLORS[model], fontsize=7.5, fontweight="bold")

    scale_text = (
        f"8-route axis range [worst (0) to best (1)]:  "
        f"Early10 HV-AUC [{bounds['HV_AUC_rounds_0_10']['min']:.3f}, {bounds['HV_AUC_rounds_0_10']['max']:.3f}],  "
        f"Final HV [{bounds['HV_at_198_DFN_calls']['min']:.3f}, {bounds['HV_at_198_DFN_calls']['max']:.3f}],  "
        f"IGD+ [{bounds['IGD_plus']['max']:.3f}, {bounds['IGD_plus']['min']:.3f}],  "
        f"U RMSE [{bounds['representative_voltage_RMSE_mV']['max']:.2f}, {bounds['representative_voltage_RMSE_mV']['min']:.2f}] mV,  "
        f"T RMSE [{bounds['representative_temperature_RMSE_K']['max']:.3f}, {bounds['representative_temperature_RMSE_K']['min']:.3f}] K"
    )
    fig.text(0.5, 0.985, scale_text, ha="center", va="top", fontsize=5.7, color="#3B4248",
             bbox=dict(boxstyle="round,pad=0.35", facecolor="#F4F6F8", edgecolor="#CBD5E1", lw=0.6))

    handles = [
        Line2D([], [], color="#4D565F", lw=1.55, marker="o", markersize=3.1, label="Route profile (n = 3 runs/model)"),
        Line2D([], [], color="#6E747A", lw=1.05, ls=(0, (4, 3)), label="Original 8-route panel mean"),
    ]
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, 0.005), ncol=2, frameon=False, fontsize=6.8, handlelength=2.2, columnspacing=2.0)
    save_figure(fig, ROOT / "figures" / "selected_results" / "exp3" / "A11_radar")

    # --- Fig. 5: Heatmap (with 5-decimal Temp RMSE!) ---
    hm_metrics = [
        ("HV_at_198_DFN_calls", "Final HV"),
        ("representative_voltage_RMSE_mV", "U RMSE\n(mV)"),
        ("representative_temperature_RMSE_K", "T RMSE\n(K)"),
    ]
    metric_keys = [m for m, _ in hm_metrics]
    score_values = scores[metric_keys].to_numpy(float)
    raw_values = means[metric_keys].to_numpy(float)

    fig, ax = plt.subplots(figsize=(3.55, 2.22))
    fig.subplots_adjust(left=0.39, right=0.90, top=0.90, bottom=0.24)
    image = ax.imshow(score_values, cmap=LLM_CMAP, norm=Normalize(0, 1), aspect="auto")
    ax.set_yticks(np.arange(len(LLM_ORDER)), [LLM_DISPLAY[m] for m in LLM_ORDER])
    ax.set_xticks(np.arange(len(metric_keys)), [lbl for _, lbl in hm_metrics])
    ax.tick_params(axis="both", length=0, pad=2.8, labelsize=6.5)
    for i, _model in enumerate(LLM_ORDER):
        for j, metric in enumerate(metric_keys):
            if metric.endswith("RMSE_K"):
                label = f"{raw_values[i, j]:.5f}"
            elif metric.endswith("RMSE_mV"):
                label = f"{raw_values[i, j]:.3f}"
            else:
                label = f"{raw_values[i, j]:.4f}"
            is_best = (score_values[i, j] == score_values[:, j].max())
            text_color = "white" if score_values[i, j] < 0.18 or score_values[i, j] > 0.82 else "#202020"
            ax.text(j, i, label, ha="center", va="center", color=text_color, fontsize=6.5, fontweight="bold" if is_best else "normal")
    ax.set_xticks(np.arange(-0.5, len(metric_keys), 1), minor=True)
    ax.set_yticks(np.arange(-0.5, len(LLM_ORDER), 1), minor=True)
    ax.grid(which="minor", color="white", linewidth=1.0)
    ax.tick_params(which="minor", bottom=False, left=False)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.set_title("8-route scale (n = 3 runs/model)", loc="left", fontsize=6.8, pad=4, color="#3F4449")
    cb = fig.colorbar(image, ax=ax, fraction=0.046, pad=0.035)
    cb.set_ticks([0, 0.5, 1])
    cb.set_ticklabels(["Worst (0)", "Mid", "Best (1)"])
    cb.ax.tick_params(labelsize=5.7, length=2)
    cb.set_label("Relative score", fontsize=6.0, labelpad=3)
    cb.outline.set_visible(False)
    save_figure(fig, ROOT / "figures" / "selected_results" / "exp3" / "A11_route_comparison_heatmap")


if __name__ == "__main__":
    set_style()
    draw_fig2_optimizer_comparison()
    draw_fig3_ablation()
    draw_fig4_and_5_llm()
    print("Rebuilt Figs 2-5 successfully.")
