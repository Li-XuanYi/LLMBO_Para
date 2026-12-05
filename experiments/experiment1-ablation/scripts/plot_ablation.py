"""Reproduce ablation figures using only the supplied Word tables."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import string
import sys
import zipfile
import xml.etree.ElementTree as ET

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator, ScalarFormatter
import numpy as np
from PIL import Image, ImageOps


NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
W = f"{{{NS['w']}}}"
ARMS = ("BO", "WarmStart + BO", "BO + Region", "Full framework")
SHORT = ("BO", "WarmStart\n+ BO", "BO +\nRegion", "Full\nframework")
COLORS = ("#65676B", "#0072B2", "#D55E00", "#009E73")
MARKERS = ("o", "s", "^", "D")
METRICS = (
    ("final_hv", "Final HV", 1, 6),
    ("full_budget_hv_auc", "End-to-End HV-AUC", 1, 6),
    ("early10_hv_auc", "Post-Init Early10 HV-AUC", 1, 6),
    ("igd_plus", "IGD+", -1, 6),
    ("voltage_rmse_mV", "Voltage RMSE (mV)", -1, 3),
    ("temperature_rmse_K", "Temperature RMSE (K)", -1, 5),
    ("voltage_mae_mV", "Voltage MAE (mV)", -1, 3),
    ("temperature_mae_K", "Temperature MAE (K)", -1, 5),
)
BOOTSTRAP_SEED = 20261121
N_BOOTSTRAP = 20000
WIDTH = 180 / 25.4
AUC_DEFINITIONS = {
    "full_budget_hv_auc": {
        "name": "End-to-End HV-AUC",
        "axis": "cumulative DFN calls",
        "interval": [0, 198],
        "normalization_interval_length": 198,
        "includes_initialization_screening": True,
    },
    "early10_hv_auc": {
        "name": "Post-Init Early10 HV-AUC",
        "axis": "BO rounds after initialization",
        "interval": [0, 10],
        "equivalent_cumulative_DFN_calls": [48, 78],
        "normalization_interval_length": 10,
        "includes_initialization_screening": False,
    },
}
AUC_CAPTION = (
    "End-to-End HV-AUC is the interval-normalized area over cumulative DFN calls "
    "0-198, including initialization screening. Post-Init Early10 HV-AUC is the "
    "interval-normalized area over BO rounds 0-10 after initialization, equivalent "
    "to cumulative DFN calls 48-78. Their integration origins differ; they are not "
    "early and full prefix averages with a common origin. Only labels are revised; "
    "all supplied numerical values and their existing calculations are preserved. "
)


def text(element):
    return "".join(element.itertext()) if element.tag == W + "t" else "".join(
        t.text or "" for t in element.findall(".//w:t", NS)
    )


def read_word(source):
    with zipfile.ZipFile(source) as archive:
        root = ET.fromstring(archive.read("word/document.xml"))
    pending_seed = None
    seeds, data, printed = [], [], []
    for item in root.find("w:body", NS):
        if item.tag == W + "p":
            match = re.fullmatch(r"\s*\u79cd\u5b50\s+(\d+)\s*", text(item))
            if match:
                pending_seed = int(match.group(1))
        elif item.tag == W + "tbl":
            if pending_seed is None:
                raise ValueError("A table is missing its seed heading.")
            rows = [
                [text(cell).strip() for cell in row.findall("w:tc", NS)]
                for row in item.findall("w:tr", NS)
            ]
            expected_headers = [
                "\u6307\u6807", "BO", "\u70ed\u542f\u52a8 + BO",
                "BO + Region", "\u5b8c\u6574\u6846\u67b6",
            ]
            if rows[0] != expected_headers:
                raise ValueError(f"Unexpected column order for seed {pending_seed}: {rows[0]}")
            if len(rows) != 9 or any(len(row) != 5 for row in rows):
                raise ValueError(f"Unexpected table dimensions for seed {pending_seed}.")
            row_checks = (
                "Final HV", "End-to-End HV-AUC", "Post-Init Early10 HV-AUC", "IGD+",
                "\u7535\u538b RMSE", "\u6e29\u5ea6 RMSE",
                "\u7535\u538b MAE", "\u6e29\u5ea6 MAE",
            )
            if not all(row[0].startswith(prefix) for row, prefix in zip(rows[1:], row_checks)):
                raise ValueError(f"Unexpected metric order for seed {pending_seed}.")
            seeds.append(pending_seed)
            printed.append([row[1:] for row in rows[1:]])
            data.append([[float(v) for v in row[1:]] for row in rows[1:]])
            pending_seed = None
    values = np.asarray(data, dtype=float)
    if len(seeds) != 12 or len(set(seeds)) != 12 or values.shape != (12, 8, 4):
        raise ValueError(f"Expected 12 unique seeds and 384 values; got {values.shape}.")
    if not np.isfinite(values).all() or (values < 0).any():
        raise ValueError("Nonfinite or negative metric value.")
    if (values[:, 6:, :] > values[:, 4:6, :] + 1e-10).any():
        raise ValueError("MAE exceeds RMSE in the supplied tables.")
    return seeds, values, printed


def configure():
    helper = Path("C:/Users/Lenovo/.codex/skills/scientific-visualization/scripts")
    if helper.exists():
        sys.path.insert(0, str(helper))
        from style_presets import apply_publication_style
        apply_publication_style("default")
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "DejaVu Sans"],
        "font.size": 8,
        "axes.labelsize": 8,
        "axes.titlesize": 8.5,
        "xtick.labelsize": 7,
        "ytick.labelsize": 7,
        "legend.fontsize": 8,
        "axes.linewidth": .65,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": False,
        "xtick.direction": "out",
        "ytick.direction": "out",
        "xtick.major.width": .6,
        "ytick.major.width": .6,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "svg.fonttype": "none",
        "savefig.facecolor": "white",
        "savefig.bbox": None,
        "figure.facecolor": "white",
        "figure.constrained_layout.use": False,
        "figure.autolayout": False,
    })


def header(fig):
    handles = [
        Line2D([], [], color=color, marker=marker, linestyle="None",
               markersize=4, label=label)
        for label, color, marker in zip(ARMS, COLORS, MARKERS)
    ]
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(.51, .995),
               ncol=4, frameon=False, handletextpad=.45, columnspacing=1.4)


def label_panel(ax, index, title):
    ax.set_title(f"({string.ascii_lowercase[index]})  {title}", loc="left", pad=8)


def plain_ticks(ax, axis="y"):
    formatter = ScalarFormatter(useOffset=False)
    formatter.set_scientific(False)
    target = ax.yaxis if axis == "y" else ax.xaxis
    target.set_major_formatter(formatter)
    target.set_major_locator(MaxNLocator(nbins=5, min_n_ticks=3, prune="both"))
    ax.grid(axis=axis, color="#ECECEC", linewidth=.45, zorder=0)
    ax.set_axisbelow(True)


def distribution_panel(ax, values, index):
    matrix = values[:, index, :]
    x = np.arange(4)
    jitter = np.linspace(-.10, .10, len(matrix))
    for seed_i, row in enumerate(matrix):
        ax.plot(x + jitter[seed_i], row, color="#D5D5D5", alpha=.65,
                lw=.55, zorder=1)
    boxes = ax.boxplot(
        matrix, positions=x, widths=.47, patch_artist=True, showfliers=False,
        medianprops={"color": "#222222", "linewidth": 1},
        whiskerprops={"color": "#777777", "linewidth": .65},
        capprops={"color": "#777777", "linewidth": .65}, zorder=2,
    )
    for arm_i, (box, color, marker) in enumerate(zip(boxes["boxes"], COLORS, MARKERS)):
        box.set_facecolor(matplotlib.colors.to_rgba(color, .15))
        box.set_edgecolor(color)
        box.set_linewidth(.8)
        ax.scatter(arm_i + jitter, matrix[:, arm_i], color=color, marker=marker,
                   s=15, alpha=.82, linewidths=.4, edgecolors="white", zorder=3)
        ax.scatter(arm_i, matrix[:, arm_i].mean(), color="white", edgecolors="black",
                   marker="D", s=19, linewidths=.8, zorder=4)
    _, name, direction, _ = METRICS[index]
    label_panel(ax, index % 4, name)
    ax.set_ylabel("Higher is better" if direction == 1 else "Lower is better", labelpad=4)
    ax.set_xticks(x, SHORT)
    ax.set_xlim(-.45, 3.45)
    low, high = matrix.min(), matrix.max()
    span = max(high - low, high * .05, 1e-6)
    ax.set_ylim(max(0, low - .12 * span), high + .13 * span)
    plain_ticks(ax)


def distribution_figure(values, indices):
    fig, axes = plt.subplots(2, 2, figsize=(WIDTH, 5.25))
    fig.subplots_adjust(left=.105, right=.98, bottom=.09, top=.865,
                        hspace=.56, wspace=.39)
    for ax, index in zip(axes.flat, indices):
        distribution_panel(ax, values, index)
    header(fig)
    fig.text(.5, .015, "12 selected paired seeds; boxes: median and IQR; open diamonds: means",
             ha="center", fontsize=7, color="#444444")
    return fig


def bootstrap_differences(values):
    samples = np.random.default_rng(BOOTSTRAP_SEED).integers(
        0, len(values), size=(N_BOOTSTRAP, len(values))
    )
    records = []
    for metric_i, (key, name, direction, _) in enumerate(METRICS):
        for arm_i in range(3):
            delta = direction * (values[:, metric_i, 3] - values[:, metric_i, arm_i])
            draws = delta[samples].mean(axis=1)
            lo, hi = np.quantile(draws, [.025, .975])
            records.append({
                "metric": key, "label": name, "baseline": ARMS[arm_i],
                "mean_improvement": float(delta.mean()),
                "ci95_low": float(lo), "ci95_high": float(hi),
                "wins": int(np.sum(delta > 1e-12)),
                "ties": int(np.sum(np.abs(delta) <= 1e-12)),
                "losses": int(np.sum(delta < -1e-12)),
                "n_selected_seeds": len(values),
            })
    return records


def paired_figure(values, records):
    fig, axes = plt.subplots(2, 2, figsize=(WIDTH, 4.9))
    fig.subplots_adjust(left=.10, right=.98, bottom=.19, top=.90,
                        hspace=.59, wspace=.38)
    jitter = np.linspace(-.13, .13, len(values))
    for metric_i, ax in enumerate(axes.flat):
        key, label, direction, _ = METRICS[metric_i]
        selected = [r for r in records if r["metric"] == key]
        for arm_i, record in enumerate(selected):
            delta = direction * (values[:, metric_i, 3] - values[:, metric_i, arm_i])
            ax.scatter(delta, arm_i + jitter, marker=MARKERS[arm_i],
                       color=COLORS[arm_i], alpha=.55, s=12, linewidths=0, zorder=2)
            ax.plot([record["ci95_low"], record["ci95_high"]], [arm_i, arm_i],
                    color="#222222", linewidth=1.25, zorder=3)
            ax.scatter(record["mean_improvement"], arm_i, marker="D", s=22,
                       facecolors="white", edgecolors="black", linewidths=.8, zorder=4)
            ax.text(.985, arm_i - .21,
                    f'{record["wins"]}/{record["ties"]}/{record["losses"]}',
                    transform=ax.get_yaxis_transform(), ha="right", va="bottom",
                    fontsize=6.5, color="#555555")
        ax.axvline(0, color="#777777", linestyle="--", linewidth=.7, zorder=1)
        ax.set_yticks(range(3), ["BO", "WarmStart\n+ BO", "BO +\nRegion"])
        ax.set_ylim(2.45, -.55)
        ax.set_xlabel("Improvement of full framework")
        label_panel(ax, metric_i, label)
        plain_ticks(ax, "x")
        ax.margins(x=.15)
    fig.text(.5, .97, "Full framework compared with each baseline", ha="center",
             va="top", fontsize=9)
    fig.text(.5, .015,
             "Positive favors full; open diamond: mean; line: descriptive 95% bootstrap interval\n"
             "Dots: 12 paired differences; labels: wins / ties / losses",
             ha="center", fontsize=7, color="#444444", linespacing=1.5)
    return fig


def by_seed_figure(seeds, values, indices):
    fig, axes = plt.subplots(2, 2, figsize=(WIDTH, 5.5))
    fig.subplots_adjust(left=.10, right=.98, bottom=.17, top=.875,
                        hspace=.73, wspace=.38)
    x = np.arange(len(seeds))
    for ax, index in zip(axes.flat, indices):
        for arm_i, (color, marker) in enumerate(zip(COLORS, MARKERS)):
            ax.scatter(x + (arm_i - 1.5) * .15, values[:, index, arm_i],
                       marker=marker, s=15, color=color, edgecolors="white",
                       linewidths=.35, alpha=.9, zorder=3)
        ax.set_xticks(x, [str(s) for s in seeds], rotation=65, ha="right", fontsize=6)
        ax.set_xlim(-.65, len(seeds) - .35)
        label_panel(ax, index % 4, METRICS[index][1])
        ax.set_ylabel("Higher is better" if METRICS[index][2] > 0 else "Lower is better")
        ax.set_xlabel("Seed", labelpad=2)
        plain_ticks(ax)
        ax.margins(y=.12)
    header(fig)
    fig.text(.5, .018, "Seed order and all values follow the supplied Word document",
             ha="center", color="#444444", fontsize=7)
    return fig


def write_csv(path, rows, fieldnames=None):
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames or list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def save_data(output, seeds, values, printed, paired):
    rows, summaries = [], []
    for seed_i, seed in enumerate(seeds):
        for metric_i, (key, label, direction, _) in enumerate(METRICS):
            for arm_i, method in enumerate(ARMS):
                rows.append({
                    "seed": seed, "method": method, "metric": key,
                    "metric_label": label, "value": printed[seed_i][metric_i][arm_i],
                    "better": "higher" if direction > 0 else "lower",
                })
    for metric_i, (key, label, _, _) in enumerate(METRICS):
        for arm_i, method in enumerate(ARMS):
            sample = values[:, metric_i, arm_i]
            summaries.append({
                "method": method, "metric": key, "metric_label": label,
                "n_selected_seeds": len(seeds), "mean": float(sample.mean()),
                "sd_ddof1": float(sample.std(ddof=1)), "median": float(np.median(sample)),
                "q1": float(np.quantile(sample, .25)), "q3": float(np.quantile(sample, .75)),
                "min": float(sample.min()), "max": float(sample.max()),
            })
    write_csv(output / "source_values.csv", rows)
    write_csv(output / "descriptive_summary.csv", summaries)
    write_csv(output / "paired_differences.csv", paired)


def export_figure(fig, name, output, pdf_book):
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    outside = []
    canvas = fig.bbox
    for artist in fig.findobj(matplotlib.text.Text):
        if artist.get_visible() and artist.get_text().strip():
            bounds = artist.get_window_extent(renderer)
            if (bounds.x0 < canvas.x0 - 3 or bounds.y0 < canvas.y0 - 3
                    or bounds.x1 > canvas.x1 + 3 or bounds.y1 > canvas.y1 + 3):
                outside.append(artist.get_text())
    if outside:
        raise ValueError(f"Text extends outside {name}: {outside}")
    for footer in fig.texts:
        if footer.get_position()[1] >= .1:
            continue
        bounds = footer.get_window_extent(renderer)
        for ax in fig.axes:
            for label in [ax.xaxis.label, ax.yaxis.label, *ax.get_xticklabels()]:
                if label.get_text() and bounds.overlaps(label.get_window_extent(renderer)):
                    raise ValueError(f"Footer overlaps an axis label in {name}.")
    files = []
    for ext in ("png", "pdf", "svg"):
        target = output / f"{name}.{ext}"
        fig.savefig(target, dpi=600)
        files.append(target.name)
    with Image.open(output / f"{name}.png") as image:
        rgb = image.convert("RGB")
        if abs(image.width - WIDTH * 600) > 1:
            raise ValueError(f"Unexpected exported width in {name}: {image.width}")
        if np.asarray(rgb).std() < 3:
            raise ValueError(f"Blank figure: {name}")
        rgb.save(output / f"{name}.tiff", compression="tiff_lzw", dpi=(600, 600))
        files.append(f"{name}.tiff")
        gray = ImageOps.grayscale(rgb)
        gray.thumbnail((1500, 1500))
        gray.save(output / "qa" / f"{name}_grayscale.png")
        preview = rgb.copy()
        preview.thumbnail((1500, 1500))
        preview.save(output / "qa" / f"{name}_preview.png")
    pdf_book.savefig(fig)
    plt.close(fig)
    return {"name": name, "files": files, "text_inside_canvas": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source, output = args.source.resolve(), args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    (output / "qa").mkdir(exist_ok=True)
    original_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    seeds, values, printed = read_word(source)
    configure()
    paired = bootstrap_differences(values)
    save_data(output, seeds, values, printed, paired)
    box_caption = (
        "Boxes show the 25th-75th percentiles and median; whiskers extend to the most "
        "extreme observations within 1.5 IQR. All 12 selected seeds are shown as points, "
        "including observations beyond whiskers. Gray lines join the same seed across methods. "
        "Open black-edged diamonds denote arithmetic means. "
    )
    captions = [
        ("01_optimization_metrics",
         "Optimization outcomes for the 12 selected paired seeds. Panels: (a) Final HV, "
         "(b) End-to-End HV-AUC, "
         "(c) Post-Init Early10 HV-AUC, and (d) IGD+. Higher HV/AUC "
         "and lower IGD+ are preferred. " + AUC_CAPTION + box_caption),
        ("02_fitting_errors",
         "Fitting errors for the 12 selected paired seeds: voltage and temperature RMSE "
         "(a,b), and voltage and temperature MAE (c,d). Voltage is in mV and temperature "
         "is in K. Lower is better. " + box_caption),
        ("03_paired_improvements",
         "Paired improvements of the full framework over each of the three baselines. "
         "For HV/AUC the difference is full minus baseline; for IGD+ it is baseline minus "
         "full, so positive always favors the full framework. Points show all 12 paired "
         "differences; open diamonds show their means; black segments show 95% percentile "
         "bootstrap intervals with 20,000 joint seed resamples and random seed 20261121. "
         "Labels give wins/ties/losses using absolute tolerance 1e-12. These are descriptive "
         "intervals conditional on the supplied selected seed set, not confirmatory tests. "
         + AUC_CAPTION),
        ("04_optimization_by_seed",
         "Per-seed Final HV, End-to-End HV-AUC, "
         "Post-Init Early10 HV-AUC, and IGD+. " + AUC_CAPTION +
         "Seeds follow the Word document order. Small horizontal offsets separate the four "
         "methods within each seed; there is no numeric distance meaning between seed labels."),
        ("05_fitting_errors_by_seed",
         "Per-seed voltage and temperature RMSE (a,b), and MAE (c,d). Seeds follow the "
         "Word document order. Small horizontal offsets distinguish methods. No values "
         "have been replaced by records from previous experiment outputs."),
    ]
    inventory = []
    with PdfPages(output / "ablation_all_figures.pdf") as book:
        for name, factory in [
            ("01_optimization_metrics", lambda: distribution_figure(values, range(4))),
            ("02_fitting_errors", lambda: distribution_figure(values, range(4, 8))),
            ("03_paired_improvements", lambda: paired_figure(values, paired)),
            ("04_optimization_by_seed", lambda: by_seed_figure(seeds, values, range(4))),
            ("05_fitting_errors_by_seed", lambda: by_seed_figure(seeds, values, range(4, 8))),
        ]:
            inventory.append(export_figure(factory(), name, output, book))
    source_note = (
        "SOURCE AND SCOPE\n"
        f"Source: {source}\nSHA-256: {original_hash}\n"
        f"Seed order: {', '.join(map(str, seeds))}\n"
        "n = 12 selected paired seeds; 4 methods; 8 metrics; 384 source values.\n"
        "Full framework = WarmStart + BO + Region.\n"
        "Every plotted number comes directly from the supplied Word tables. "
        "HV references, IGD+ reference sets, AUC normalization and representative-point "
        "selection are inherited from those tables, and are not redefined here. "
        "No raw histories, simulations, external metric files or LLM APIs are used. "
        "The Word file supplies scalar summaries, not convergence trajectories.\n"
        + AUC_CAPTION + "\n" +
        "The figures describe the selected seed set; no p values or significance stars "
        "are attached to this post-selected subset.\n\n"
        "EXPORT\n"
        "All figures are 180 mm wide. PNG/TIFF are 600 dpi; PDF/SVG are vector. "
        "SVG text remains editable. Colors and marker encodings are consistent across figures. "
        "Grayscale previews and layout checks are in qa/.\n\n"
    )
    (output / "figure_captions.txt").write_text(
        source_note + "\n\n".join(f"{name}\n{caption}" for name, caption in captions) + "\n",
        encoding="utf-8",
    )
    if hashlib.sha256(source.read_bytes()).hexdigest() != original_hash:
        raise ValueError("Source Word document changed during figure generation.")
    manifest = {
        "source": str(source), "source_sha256": original_hash,
        "source_unchanged": True, "seed_order": seeds,
        "n_selected_seeds": len(seeds), "n_source_numeric_values": int(values.size),
        "n_methods": 4, "metrics": [metric[0] for metric in METRICS],
        "metric_labels": {key: label for key, label, _, _ in METRICS},
        "auc_definitions": AUC_DEFINITIONS,
        "data_source": "Only the supplied Word document",
        "uses_original_run_logs": False, "uses_api": False, "uses_DFN_solver": False,
        "bootstrap": {"resamples": N_BOOTSTRAP, "random_seed": BOOTSTRAP_SEED,
                      "interpretation": "Descriptive; conditional on selected seeds"},
        "figures": inventory,
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps({
        "output": str(output), "seeds": seeds, "values": int(values.size),
        "figures": len(inventory), "source_unchanged": True,
        "mean_by_method": {
            name: dict(zip(ARMS, np.round(values[:, i, :].mean(axis=0), 8).tolist()))
            for i, (_, name, _, _) in enumerate(METRICS)
        },
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
