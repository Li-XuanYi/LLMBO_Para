"""Publication figures from saved analysis JSON; no solver or API imports."""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np

from common import ARMS, MAIN_BUDGET, RATES, SEEDS, read, write
from metrics import step_value

COLORS = {"A00": "#65676B", "A10": "#0072B2", "A01": "#D55E00", "A11": "#009E73"}
STYLES = {"A00": "-", "A10": "--", "A01": "-.", "A11": ":"}
MARKERS = {"A00": "o", "A10": "s", "A01": "^", "A11": "D"}
SHORT = ["BO", "Warm + BO", "BO + Region", "Full"]
FULL = ["BO", "WarmStart + BO", "BO + Region", "WarmStart + BO + Region"]


def style():
    helper = Path("C:/Users/Lenovo/.codex/skills/scientific-visualization/scripts")
    if helper.exists():
        sys.path.insert(0, str(helper))
        from style_presets import apply_publication_style
        apply_publication_style("default")
    plt.rcParams.update({
        "font.family": "sans-serif", "font.sans-serif": ["Arial", "DejaVu Sans"],
        "font.size": 8, "axes.labelsize": 9, "axes.titlesize": 9,
        "xtick.labelsize": 7, "ytick.labelsize": 7, "legend.fontsize": 7,
        "axes.spines.top": False, "axes.spines.right": False,
        "figure.constrained_layout.use": True, "pdf.fonttype": 42, "ps.fonttype": 42,
    })


def bootstrap_means(values):
    values = np.asarray(values, dtype=float)
    if values.ndim == 1:
        values = values[:, None]
    rng = np.random.default_rng(20261120)
    weights = rng.multinomial(len(values), np.full(len(values), 1 / len(values)), size=20000) / len(values)
    means = weights @ values
    return values.mean(axis=0), np.quantile(means, [.025, .975], axis=0)


def panel_labels(axes):
    for i, ax in enumerate(np.asarray(axes).flat):
        ax.text(-.15, 1.04, chr(65 + i), transform=ax.transAxes, fontweight="bold", fontsize=10)


def legend(fig, *, y=1.05):
    handles = [Line2D([], [], color=COLORS[a], ls=STYLES[a], marker=MARKERS[a],
                      markersize=3, label=name) for a, name in zip(ARMS, FULL)]
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(.5, y),
               ncol=2, frameon=False, fontsize=7)


def distribution(ax, rows, metric, ylabel):
    data = [[r[metric] for r in rows if r["arm"] == a] for a in ARMS]
    by = {(r["seed"], r["arm"]): r[metric] for r in rows}
    seeds = sorted({r["seed"] for r in rows})
    for seed in seeds:
        ax.plot(range(1, 5), [by[seed, a] for a in ARMS], color=".82", lw=.5, alpha=.6, zorder=1)
    boxes = ax.boxplot(data, widths=.42, patch_artist=True, showfliers=False,
                       medianprops={"color": "black"}, zorder=2)
    for patch, arm in zip(boxes["boxes"], ARMS):
        patch.set_facecolor(COLORS[arm])
        patch.set_alpha(.18)
    jitter = np.random.default_rng(71).uniform(-.14, .14, len(seeds))
    for x, arm, values in zip(range(1, 5), ARMS, data):
        ax.scatter(x + jitter, values, s=9, color=COLORS[arm], marker=MARKERS[arm], zorder=3, alpha=.8)
    ax.set_xticks(range(1, 5), SHORT, rotation=20, ha="right")
    ax.set_ylabel(ylabel)
    ax.set_xlim(.5, 4.5)


def figures(summary, output):
    style()
    output.mkdir(parents=True, exist_ok=True)
    rows = summary["per_seed"]
    n = summary["n_complete_four_arm_seeds"]
    inventory, captions = [], []

    def save(fig, name, caption):
        if summary["status"] != "complete":
            fig.text(.99, -.02, f"Interim descriptive results: {n}/30 paired seeds",
                     ha="right", va="top", fontsize=7, color=".35")
        fig.canvas.draw()
        files = []
        for extension in ("pdf", "png"):
            target = output / f"{name}.{extension}"
            fig.savefig(target, dpi=300, bbox_inches="tight", facecolor="white")
            files.append(target.name)
        # Standard luminance conversion verifies redundant line/marker encoding in print.
        from PIL import Image
        png = output / f"{name}.png"
        with Image.open(png) as image:
            gray = image.convert("L")
            if np.asarray(gray).std() < 3:
                raise ValueError("Figure is blank")
            gray_name = f"{name}-grayscale.png"
            gray.save(output / gray_name)
            files.append(gray_name)
        inventory.append({"name": name, "files": files, "n_paired_seeds": n})
        captions.append(f"## {name}\n\n{caption} n = {n} paired optimization seeds. "
                        "All observations are from one fixed synthetic DFN dataset.\n")
        plt.close(fig)

    budgets = np.arange(MAIN_BUDGET + 1)
    hstar = summary["empirical_reference"]["HV"]
    fig, axes = plt.subplots(1, 2, figsize=(7.1, 3.0))
    for arm in ARMS:
        traces = [t for t in summary["trajectories"] if t["arm"] == arm]
        quality = np.asarray([[step_value(t["xs"], t["HV"], b) for b in budgets] for t in traces])
        for ax, values in zip(axes, (quality, np.log10(np.maximum(hstar - quality, 1e-12)))):
            mean, ci = bootstrap_means(values)
            ax.step(budgets, mean, where="post", color=COLORS[arm], ls=STYLES[arm], lw=1.4)
            ax.fill_between(budgets, ci[0], ci[1], step="post", color=COLORS[arm], alpha=.1, lw=0)
            ax.set_xlabel("Cumulative DFN calls")
            ax.set_xlim(0, MAIN_BUDGET)
    axes[0].set_ylabel("Normalized hypervolume")
    axes[0].set_ylim(0, 1.01)
    axes[1].set_ylabel("Log10 hypervolume gap")
    panel_labels(axes)
    legend(fig, y=1.14)
    save(fig, "01_convergence",
         "Mean quality versus all accounted DFN calls, including initialization screening. "
         "Shading denotes pointwise 95% seed-bootstrap intervals (20,000 resamples). "
         "Log HV gap uses the final pooled empirical reference HV and a 1e-12 floor; smaller is better.")

    fig, axes = plt.subplots(1, 2, figsize=(7.1, 3.1))
    for ax, key, label in zip(axes, ("HV_at_198_DFN_calls", "HV_AUC_0_198_DFN_calls"),
                              ("HV at 198 DFN calls", "HV-AUC (0-198 DFN calls)")):
        distribution(ax, rows, key, label)
    panel_labels(axes)
    save(fig, "02_primary_metrics",
         "Paired seed outcomes at the prespecified common budget. Gray lines connect the same "
         "seed across four methods. Boxes show median and interquartile range; every seed is plotted.")

    if summary["paired"]:
        main = [r for r in summary["paired"] if r["primary"]]
        fig, axes = plt.subplots(1, 2, figsize=(7.1, 2.7))
        for ax, key in zip(axes, ("HV_at_198_DFN_calls", "HV_AUC_0_198_DFN_calls")):
            items = [r for r in main if r["metric"] == key]
            for y, row in enumerate(items):
                mean, bounds = row["mean_difference_left_minus_right"], row["paired_CI95"]
                ax.plot(bounds, [y, y], color=COLORS["A11"], lw=1.5)
                ax.scatter([mean], [y], color=COLORS["A11"], marker="D", s=25)
                ax.text(.98, y, f'W/T/L {row["wins"]}/{row["ties"]}/{row["losses"]}',
                        transform=ax.get_yaxis_transform(), ha="right", va="bottom", fontsize=6)
            ax.axvline(0, color=".5", lw=.7, ls="--")
            ax.set_yticks(range(3), ["Full - BO", "Full - Warm + BO", "Full - BO + Region"])
            ax.invert_yaxis()
            ax.set_xlabel("Paired mean difference")
            ax.set_title("Final HV" if key.startswith("HV_at") else "HV-AUC")
        panel_labels(axes)
        save(fig, "03_paired_effects",
             "Full framework minus each baseline, with paired 95% percentile-bootstrap intervals. "
             "Positive differences favor the full framework. Win/tie/loss counts use tolerance 1e-12. "
             "Two-sided paired permutation p values with Holm correction over six primary tests "
             "are provided in paired_comparisons.csv.")

    fig, axes = plt.subplots(1, 2, figsize=(7.1, 3.1))
    distribution(axes[0], rows, "IGD", "IGD")
    distribution(axes[1], rows, "IGD_plus", "IGD+")
    panel_labels(axes)
    save(fig, "04_reference_distances",
         "Distances to the nondominated union of all evaluated valid solutions from all methods "
         "and completed seeds. Fixed distance scales are 0.1 V and 1 K. Smaller is better. "
         "This finite empirical reference includes each method's own contributions.")

    fig, axes = plt.subplots(2, 2, figsize=(7.1, 5.3))
    for ax, metric, label in zip(axes.flat, (
            "representative_voltage_RMSE_mV", "representative_temperature_RMSE_K",
            "representative_voltage_MAE_mV", "representative_temperature_MAE_K"), (
            "Voltage RMSE (mV)", "Temperature RMSE (K)", "Voltage MAE (mV)", "Temperature MAE (K)")):
        distribution(ax, rows, metric, label)
    panel_labels(axes)
    save(fig, "05_representative_errors",
         "Accuracy of the same prespecified balanced representative at 198 calls. "
         "RMSE and MAE are independently recomputed from residuals and averaged equally over "
         "the three fitted C-rates. Lower values indicate better fitting.")

    fig, axes = plt.subplots(2, 2, figsize=(7.1, 5.0))
    selected_targets = [("HV", .97, None), ("HV", .98, None),
                        ("joint_RMSE_mV_K", 3., .03), ("joint_RMSE_mV_K", 2., .02)]
    for ax, (kind, u, t) in zip(axes.flat, selected_targets):
        for arm in ARMS:
            calls = [r["calls_among_hits"] for r in summary["target_runs"]
                     if (r["arm"], r["target_kind"], r["threshold_U_or_HV"], r["threshold_T"]) == (arm, kind, u, t)]
            matrix = np.asarray([[hit is not None and hit <= b for b in budgets] for hit in calls], dtype=float)
            mean, ci = bootstrap_means(matrix)
            ax.step(budgets, mean, where="post", color=COLORS[arm], ls=STYLES[arm])
            ax.fill_between(budgets, ci[0], ci[1], step="post", color=COLORS[arm], alpha=.08)
        ax.set_title(f"HV >= {u:g}" if kind == "HV" else f"U <= {u:g} mV, T <= {t:g} K")
        ax.set_xlabel("Cumulative DFN calls")
        ax.set_ylabel("Hit rate")
        ax.set_xlim(0, MAIN_BUDGET)
        ax.set_ylim(0, 1.02)
    panel_labels(axes)
    legend(fig, y=1.09)
    save(fig, "06_target_hit_rates",
         "Prespecified target attainment, with unreached targets retained as misses. Joint "
         "thresholds must be met by the same physical candidate. Shading is the pointwise "
         "95% seed-bootstrap interval. Other frozen thresholds are retained in target_summary.csv.")

    fig, ax = plt.subplots(figsize=(4.6, 3.2))
    bottom = np.zeros(4)
    for key, label, color, hatch in [
        ("invalid_candidates", "Invalid evaluation", "#999999", "//"),
        ("valid_noncompetitive", "Valid; no HV improvement", "#56B4E9", ""),
        ("competitive_candidates", "Positive HV improvement", "#009E73", ".."),
    ]:
        values = []
        for arm in ARMS:
            group = [r for r in rows if r["arm"] == arm]
            proportions = [((r["valid_candidates"] - r["competitive_candidates"]) if key == "valid_noncompetitive"
                            else r[key]) / (r["valid_candidates"] + r["invalid_candidates"]) for r in group]
            values.append(np.mean(proportions) * 100)
        ax.bar(range(4), values, bottom=bottom, label=label, color=color, hatch=hatch,
               edgecolor="white", linewidth=.4, width=.65)
        bottom += values
    ax.set_xticks(range(4), SHORT, rotation=20, ha="right")
    ax.set_ylim(0, 100)
    ax.set_ylabel("Evaluated candidates (%)")
    ax.legend(loc="lower center", bbox_to_anchor=(.5, 1.02), fontsize=7)
    save(fig, "07_budget_conversion",
         "Mean candidate proportions including initialization screening. Competitive denotes "
         "a strict increase (>1e-12) in HV relative to information available immediately before "
         "that candidate. The three classes partition every attempted candidate.")

    fig, axes = plt.subplots(3, 3, figsize=(7.1, 7.1))
    for ax, metric, label in zip(axes.flat, (
            "DFN_simulation_s", "GP_fit_s", "LLM_request_s",
            "wall_clock_compute_attributed_s", "API_attributed", "DFN_attributed",
            "prompt_tokens_attributed", "completion_tokens_attributed", "total_tokens_attributed"), (
            "DFN simulation time (s)", "GP fitting time (s)", "LLM request time (s)",
            "Attributed compute wall time (s)", "Attributed API requests", "Attributed DFN calls",
            "Attributed prompt tokens", "Attributed completion tokens", "Attributed total tokens")):
        if any(r[metric] is None for r in rows):
            ax.text(.5, .5, "Supplier usage incomplete\nSee request ledger", transform=ax.transAxes,
                    ha="center", va="center", fontsize=8)
            ax.set_ylabel(label)
            ax.set_xticks([])
        else:
            distribution(ax, rows, metric, label)
            ax.set_ylim(bottom=0)
        ax.tick_params(axis="x", labelsize=6)
    panel_labels(axes)
    save(fig, "08_compute_costs",
         "Full-system per-method costs, with the whole associated initialization pool charged "
         "to every method using it. Initialization is physically executed once and shared. "
         "Actual campaign totals are separately deduplicated in summary.json. DFN timing "
         "includes preparation, solution and output extraction. Currency fees are unavailable; "
         "all supplier token fields are retained in LLM_requests.csv. Token totals are shown "
         "only when every attributed request reports that field; missing usage is not zero.")

    fig, axes = plt.subplots(1, 2, figsize=(5.8, 2.8))
    for ax, metric, label in zip(axes, ("region_valid_actions", "region_selection_changes"),
                                 ("Valid Region actions (%)", "Rounds changing EI selection (%)")):
        for x, arm in enumerate(("A01", "A11")):
            values = np.asarray([r[metric] / r["region_requests"] * 100 for r in rows if r["arm"] == arm])
            mean, ci = bootstrap_means(values)
            ax.bar(x, mean[0], color=COLORS[arm], alpha=.25, width=.5)
            ax.plot([x, x], ci[:, 0], color=COLORS[arm], lw=1.5)
            ax.scatter(x + np.random.default_rng(6).uniform(-.12, .12, len(values)), values,
                       s=9, color=COLORS[arm], marker=MARKERS[arm])
        ax.set_xticks([0, 1], ["BO + Region", "Full"])
        ax.set_ylabel(label)
        ax.set_ylim(0, 103)
    panel_labels(axes)
    save(fig, "09_region_diagnostics",
         "Original lgbo_v2 behavior across 50 requests per Region arm. Points are individual "
         "seeds, bars are means, and intervals are 95% seed-bootstrap intervals. A valid "
         "suggestion that leaves EI selection unchanged is not an API failure.")

    first_seed = SEEDS[0]
    representatives = {r["arm"]: r["record"] for r in summary["representatives"] if r["seed"] == first_seed}
    if len(representatives) == 4:
        fig, axes = plt.subplots(3, 2, figsize=(7.1, 6.6))
        for i, rate in enumerate(RATES):
            for j, channel in enumerate(("voltage", "cell_temperature")):
                ax, observation = axes[i, j], None
                for arm in ARMS:
                    row = next(r for r in representatives[arm]["rates"] if r["rate"] == rate)[channel]
                    shift = row["observed"][0] if j else 0.
                    current = (row["time_s"], row["observed"])
                    if observation is not None and current != observation:
                        raise ValueError("Methods do not use the same observed signals")
                    observation = current
                    ax.plot(row["time_s"], np.asarray(row["predicted"]) - shift,
                            color=COLORS[arm], ls=STYLES[arm], marker=MARKERS[arm], markersize=2.5)
                ax.scatter(observation[0], np.asarray(observation[1]) - shift, facecolor="white",
                           edgecolor="black", s=14, marker="o", zorder=5)
                ax.set_title(rate)
                ax.set_xlabel("Time (s)")
                ax.set_ylabel("Voltage (V)" if j == 0 else "Temperature rise (K)")
        panel_labels(axes)
        legend(fig, y=1.075)
        save(fig, "10_prespecified_seed_fits",
             f"Balanced representative fits for the prespecified first seed {first_seed}. "
             "Open black circles show synthetic observations, and colored curves show fitted "
             "responses. The same representative parameter vector supplies all three rates.")

    columns = 5
    groups = sorted({r["seed"] for r in summary["fronts"]}, key=lambda s: list(SEEDS).index(s))
    height = max(2.8, math.ceil(len(groups) / columns) * 1.9)
    fig, axes = plt.subplots(math.ceil(len(groups) / columns), columns,
                             figsize=(10.3, height), squeeze=False)
    for ax, seed in zip(axes.flat, groups):
        for item in summary["fronts"]:
            if item["seed"] != seed:
                continue
            points, arm = np.asarray(item["points_V_K"]), item["arm"]
            ax.plot(points[:, 0] * 1000, points[:, 1], color=COLORS[arm],
                    ls=STYLES[arm], marker=MARKERS[arm], markersize=2, lw=.8)
        ref = np.asarray(summary["empirical_reference"]["points_V_K"])
        ax.plot(ref[:, 0] * 1000, ref[:, 1], color=".6", lw=.6, alpha=.5)
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_title(f"Seed {seed}", fontsize=7)
        ax.set_xlabel("U RMSE (mV)", fontsize=7)
        ax.set_ylabel("T RMSE (K)", fontsize=7)
        ax.tick_params(labelsize=6)
    for ax in list(axes.flat)[len(groups):]:
        ax.set_visible(False)
    legend(fig, y=1.055)
    save(fig, "11_per_seed_fronts",
         "Complete attained nondominated sets at the common 198-call budget. Gray curves "
         "show the pooled empirical reference; both axes are logarithmic. Per-seed panels "
         "are retained irrespective of which method performs best.")

    fig, axes = plt.subplots(2, 3, figsize=(7.1, 5.0))
    for ax, name in zip(axes.flat, ("eps_s_n", "eps_s_p", "D_s_n_ref", "D_s_p_ref", "C_th", "G_th")):
        distribution(ax, rows, "absolute_relative_error_percent_" + name, "Absolute relative error (%)")
        ax.set_title(name)
        ax.tick_params(axis="x", labelsize=6)
    panel_labels(axes)
    save(fig, "12_parameter_recovery",
         "Six-parameter recovery errors for balanced representatives relative to the recorded "
         "synthetic generating vector. Accurate response fitting does not by itself prove "
         "unique parameter recovery in the short observation window.")

    write(output / "figure_inventory.json", inventory)
    (output / "captions.md").write_text("# Figure captions\n\n" + "\n".join(captions), encoding="utf8")
    from PIL import Image, ImageDraw, ImageOps
    width, height, columns = 480, 400, 3
    sheet = Image.new("RGB", (width * columns, height * math.ceil(len(inventory) / columns)), "white")
    draw = ImageDraw.Draw(sheet)
    for index, item in enumerate(inventory):
        left, top = (index % columns) * width, (index // columns) * height
        draw.text((left + 8, top + 8), item["name"], fill="black")
        with Image.open(output / f'{item["name"]}.png') as image:
            tile = ImageOps.contain(image.convert("RGB"), (width - 12, height - 30))
            sheet.paste(tile, (left + (width - tile.width) // 2, top + 26))
    sheet.save(output / "contact_sheet.png")
    print(json.dumps({"figures": len(inventory), "n": n, "output": str(output)}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("summary", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    figures(read(args.summary), args.output)
