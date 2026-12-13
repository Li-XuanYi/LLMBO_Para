"""Draw the six ablation metrics and check the means and sample SDs against Tables 5 and 6."""
from plot_style import ROOT, FIGURES, PREVIEW

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MultipleLocator
import numpy as np

from paired_records import ARMS, ablations


COLUMNS = {
    "final_hv": "HV_at_198_DFN_calls",
    "voltage_rmse_mV": "representative_voltage_RMSE_mV",
    "temperature_rmse_K": "representative_temperature_RMSE_K",
    "igd_plus": "IGD_plus",
    "voltage_mae_mV": "representative_voltage_MAE_mV",
    "temperature_mae_K": "representative_temperature_MAE_K",
}


def source_values(records, metric, precision):
    """Return the twelve matched observations in the manuscript arm order."""
    wide = records[COLUMNS[metric]].unstack("arm").loc[:, list(ARMS)]
    if wide.shape != (12, 4) or not np.isfinite(wide.values).all():
        raise ValueError(f"Unexpected coverage for {metric}")
    tbl = "ablation_summary" if metric in ("final_hv", "igd_plus") else "ablation_additional_summary"
    lines = (ROOT / "sections" / "generated" / f"{tbl}.tex").read_text(encoding="utf-8-sig").splitlines()
    for key, name in ARMS.items():
        row = next(line for line in lines if line.startswith(name + " &"))
        for statistic in (wide[key].mean(), wide[key].std(ddof=1)):
            if f"{statistic:.{precision}f}" not in row:
                raise ValueError(f"Table mismatch for {key}, {metric}")
    return wide.to_numpy(dtype=float)


def set_style():
    plt.rcdefaults()
    plt.rcParams.update({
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
        "svg.hashsalt": "llmbo-ablation",
    })


def save_figure(fig):
    FIGURES.mkdir(exist_ok=True)
    PREVIEW.mkdir(parents=True, exist_ok=True)
    stem = "ablation_six_metrics"
    opts = dict(bbox_inches="tight", facecolor="white")
    fig.savefig(FIGURES / f"{stem}.pdf", metadata={"CreationDate": None}, **opts)
    fig.savefig(FIGURES / f"{stem}.svg", metadata={"Date": None}, **opts)
    fig.savefig(PREVIEW / f"{stem}.png", dpi=180, **opts)
    plt.close(fig)


def main():
    set_style()
    data, _ = ablations()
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
        values = source_values(data, metric, precision)
        positions = np.arange(len(ARMS))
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
                [values[:, arm] for arm in range(len(ARMS))], positions=positions,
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
    save_figure(fig)


if __name__ == "__main__":
    main()
