"""Render the selected A11 seed subset without simulations or API calls."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.lines import Line2D
from matplotlib.text import Text
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "analysis/formal-v1-final-20261122/per_seed_metrics.csv"
OUTPUT = ROOT / "figures/a11_seed_subset_profiles_combo2_20261203"
SUBSETS = {
    "set_B_446704_211290_713332": (446704, 211290, 713332),
}
# Fixed display order matches the supplied reference, not an overall ranking.
MODELS = (
    "kimi-k3.1-pro", "gemini-4-hydrogen", "grok-4.7",
    "deepseek-v4-pro", "gpt-6.1-sol", "deepseek-v4.1-flash",
)
REFERENCE_MODELS = MODELS + ("claude-opus-5-5", "glm-5.3-flash")
DISPLAY = {
    "kimi-k3.1-pro": "Kimi k3.1 Pro",
    "gemini-4-hydrogen": "Gemini 4 Hydrogen",
    "grok-4.7": "Grok 4.7",
    "deepseek-v4-pro": "DeepSeek v4 Pro",
    "gpt-6.1-sol": "GPT 6.1 Sol",
    "deepseek-v4.1-flash": "DeepSeek v4.1 Flash",
}
# Brand-inspired display colors; not a claim of official brand specifications.
COLORS = {
    "kimi-k3.1-pro": "#7C922E",
    "gemini-4-hydrogen": "#8A62BA",
    "grok-4.7": "#33373C",
    "deepseek-v4-pro": "#3456C0",
    "gpt-6.1-sol": "#16997F",
    "deepseek-v4.1-flash": "#6D9BDE",
}
MARKERS = ("o", "D", "s", "^", "o", "v")
METRICS = (
    ("initial_HV", "Warm-start\nHV $\\uparrow$", "Warm-start\nHV", 1, 4),
    ("HV_AUC_rounds_0_10", "Post-init Early10\nHV-AUC $\\uparrow$", "Early10\nHV-AUC", 1, 4),
    ("HV_at_198_DFN_calls", "Final\nHV $\\uparrow$", "Final\nHV", 1, 4),
    ("IGD_plus", "IGD+ $\\downarrow$", "IGD+\n(reversed)", -1, 4),
    ("representative_voltage_RMSE_mV", "Voltage\nRMSE (mV) $\\downarrow$", "Voltage\nRMSE (rev.)", -1, 3),
    ("representative_temperature_RMSE_K", "Temperature\nRMSE (K) $\\downarrow$", "Temp.\nRMSE (rev.)", -1, 5),
)
CMAP = LinearSegmentedColormap.from_list(
    "soft_red_neutral_blue",
    ["#C97673", "#D89F99", "#E4C8C3", "#EAECEE",
     "#C5D7E3", "#8BAFCB", "#4A80AE"], N=2048,
)


def configure():
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "DejaVu Sans"],
        "font.size": 12, "axes.linewidth": .7,
        "figure.facecolor": "white", "savefig.facecolor": "white",
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
    })


def save_csv(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def aggregate(rows, seeds):
    reference_rows = [r for r in rows if r["arm"] == "A11"
                      and r["model"] in REFERENCE_MODELS and int(r["seed"]) in seeds]
    assert len(reference_rows) == len(REFERENCE_MODELS) * len(seeds), (
        f"Expected {len(REFERENCE_MODELS) * len(seeds)} reference A11 rows, "
        f"got {len(reference_rows)}"
    )
    keys = [(r["model"], int(r["seed"])) for r in reference_rows]
    assert len(set(keys)) == len(keys), "Duplicate model/seed records"
    reference_mean = np.empty((len(REFERENCE_MODELS), 6))
    reference_sd = np.empty_like(reference_mean)
    for i, model in enumerate(REFERENCE_MODELS):
        group = [r for r in reference_rows if r["model"] == model]
        assert {int(r["seed"]) for r in group} == set(seeds)
        values = np.array([[float(r[key]) for key, *_ in METRICS] for r in group])
        assert np.isfinite(values).all()
        assert ((values[:, :3] >= 0) & (values[:, :3] <= 1)).all()
        assert (values[:, 1] >= values[:, 0] - 1e-12).all()
        assert (values[:, 2] >= values[:, 1] - 1e-12).all()
        assert (values[:, 3:] >= 0).all()
        reference_mean[i] = values.mean(axis=0)
        reference_sd[i] = values.std(axis=0, ddof=1)
    low, high = reference_mean.min(axis=0), reference_mean.max(axis=0)
    span = high - low
    reference_score = np.full_like(reference_mean, .5)
    np.divide(reference_mean - low, span, out=reference_score, where=span > 0)
    for j, (_, _, _, direction, _) in enumerate(METRICS):
        if direction < 0:
            reference_score[:, j] = 1 - reference_score[:, j]
        if span[j] > 0:
            assert np.isclose(reference_score[:, j].min(), 0)
            assert np.isclose(reference_score[:, j].max(), 1)
    assert ((reference_score >= 0) & (reference_score <= 1)).all()
    indices = [REFERENCE_MODELS.index(model) for model in MODELS]
    selected = [r for r in reference_rows if r["model"] in MODELS]
    return (selected, reference_mean[indices], reference_sd[indices],
            reference_score[indices], reference_score.mean(axis=0),
            reference_mean, reference_score)


def provider_markers(selected):
    return {r["model"] for r in selected if r["mixed_provider"].lower() == "true"}


def heatmap(mean, score, seeds, flagged):
    fig = plt.figure(figsize=(12.4, 7.6), dpi=160)
    ax = fig.add_axes([.222, .15, .647, .70])
    im = ax.imshow(score, cmap=CMAP, vmin=0, vmax=1, aspect="auto",
                   interpolation="nearest")
    ax.set_yticks(np.arange(len(MODELS)), labels=[DISPLAY[m] for m in MODELS], fontsize=12.5)
    ax.set_xticks(np.arange(6), labels=[m[1] for m in METRICS], fontsize=12.4)
    ax.tick_params(top=True, bottom=False, labeltop=True, labelbottom=False, length=0, pad=12)
    ax.set_xticks(np.arange(-.5, 6, 1), minor=True)
    ax.set_yticks(np.arange(-.5, len(MODELS), 1), minor=True)
    ax.grid(which="minor", color="white", linewidth=.8)
    ax.tick_params(which="minor", length=0)
    for spine in ax.spines.values():
        spine.set_visible(False)
    for i in range(len(MODELS)):
        for j, (_, _, _, _, decimals) in enumerate(METRICS):
            rgb = np.array(CMAP(score[i, j])[:3])
            linear = np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)
            luminance = float(linear @ [0.2126, 0.7152, 0.0722])
            text_color = "white" if luminance < .24 else "#20282D"
            is_best = np.isclose(score[i, j], 1, rtol=0, atol=1e-12)
            ax.text(j, i, f"{mean[i, j]:.{decimals}f}", ha="center", va="center",
                    fontsize=13, color=text_color, fontweight="bold" if is_best else "normal")
    cax = fig.add_axes([.912, .15, .018, .70])
    bar = fig.colorbar(im, cax=cax, ticks=[0, .5, 1])
    bar.ax.set_yticklabels(["Worst\n(0.0)", "Mid\n(0.5)", "Best\n(1.0)"], fontsize=11.5)
    bar.outline.set_visible(False)
    bar.ax.tick_params(length=3, pad=8, width=.6)
    return fig


def radar(score, average_reference, seeds, flagged):
    fig = plt.figure(figsize=(13.2, 8.8), dpi=160)
    theta = np.arange(6) * 2 * np.pi / 6
    closed_theta = np.r_[theta, theta[0]]
    average = average_reference
    for i, model in enumerate(MODELS):
        row, col = divmod(i, 3)
        center_x = 1 / 6 + col / 3
        bottom = .584 if row == 0 else .164
        ax = fig.add_axes([center_x - .105, bottom, .21, .243], projection="polar")
        ax.set_theta_offset(np.pi / 2)
        ax.set_theta_direction(-1)
        ax.set_ylim(0, 1.07)
        ax.set_xticks(theta, labels=[""] * 6)
        ax.set_yticks([.25, .5, .75, 1], labels=[""] * 4)
        ax.xaxis.grid(True, color="#D7DADF", linewidth=.65)
        ax.yaxis.grid(True, color="#D1D5DA", linewidth=.75, linestyle="--")
        ax.spines["polar"].set_color("#B9BEC5")
        ax.spines["polar"].set_linewidth(.8)
        values = np.r_[score[i], score[i, 0]]
        ax.fill(closed_theta, values, facecolor=COLORS[model], alpha=.16, zorder=2)
        ax.plot(closed_theta, np.r_[average, average[0]], color="#80858B",
                linestyle=(0, (4, 3)), linewidth=1.3, zorder=3)
        ax.plot(closed_theta, values, color=COLORS[model], linewidth=2.1,
                marker=MARKERS[i], markersize=4.8, markeredgecolor="white",
                markeredgewidth=.65, zorder=4)
        for angle, (_, _, label, _, _) in zip(theta, METRICS):
            ax.text(angle, 1.34, label, ha="center", va="center",
                    fontsize=10.4, color="#31363D", clip_on=False)
        fig.text(center_x, .889 if row == 0 else .469, DISPLAY[model],
                 ha="center", color=COLORS[model], fontsize=12.5, fontweight="bold")
    handles = [Line2D([], [], color="#4D565F", lw=2, marker="o", markersize=4,
                      label="Model profile"),
               Line2D([], [], color="#80858B", lw=1.3, ls=(0, (4, 3)),
                      label="8-model average")]
    fig.legend(handles=handles, loc="center", bbox_to_anchor=(.5, .085), ncol=2,
               frameon=False, fontsize=11, handlelength=2.3, columnspacing=2.6)
    return fig


def inspect_text(fig):
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    width, height = fig.canvas.get_width_height()
    bounds = []
    outside = []
    for artist in fig.findobj(Text):
        if not artist.get_visible() or not artist.get_text().strip():
            continue
        box = artist.get_window_extent(renderer)
        if box.width <= 0 or box.height <= 0:
            continue
        label = artist.get_text().replace("\n", " / ")
        if box.x0 < -1 or box.y0 < -1 or box.x1 > width + 1 or box.y1 > height + 1:
            outside.append(label)
        bounds.append((label, box))
    overlaps = []
    for i, (a, box_a) in enumerate(bounds):
        for b, box_b in bounds[i + 1:]:
            ix = min(box_a.x1, box_b.x1) - max(box_a.x0, box_b.x0)
            iy = min(box_a.y1, box_b.y1) - max(box_a.y0, box_b.y0)
            if ix > 1 and iy > 1:
                overlaps.append([a, b])
    return {"text_items": len(bounds), "outside_canvas": outside, "text_overlaps": overlaps}


def write_caption(path, seeds, flagged):
    provider = (" The GPT 6.1 Sol run for seed 446704 used different gateway providers during "
                "WarmStart and Region; disclose this route change when discussing GPT results.") if flagged else ""
    path.write_text(
        "Heatmap. Performance of six displayed LLM routes in the full framework (A11), "
        "averaged over the selected seeds " + ", ".join(map(str, seeds)) + " (n = 3 per route). "
        "Cell annotations report untransformed arithmetic means; bold denotes the best mean "
        "for each metric. To preserve the scale of the original comparison, each column "
        "retains the min-max normalization of the original eight-model panel, including "
        "the two omitted routes; lower-is-better metrics are reversed. Red denotes the "
        "relative worst and blue the relative best. The continuous color scale has no bins. "
        "No aggregate score or overall model rank is computed.\n\n"
        "Radar profiles. The same normalized means are shown on identical axes, with zero "
        "at the center and one at the outer grid ring. The gray dashed polygon is the "
        "arithmetic mean of the original eight normalized route profiles. Extension beyond the "
        "dashed line indicates above-average relative performance on that metric. "
        "The model colors are brand-inspired display colors.\n\n"
        "Evaluation scope. Initial HV is measured after initialization; Post-init Early10 "
        "HV-AUC uses BO rounds 0-10, not the end-to-end DFN-budget axis. Final HV is "
        "taken at 198 attributed DFN solves. HV values retain the source reference point "
        "(100 mV, 1 K), and IGD+ retains the source analysis reference set. Neither is "
        "recomputed for these subsets. RMSE is that of each run's recorded representative "
        "solution, not an independently chosen single-objective best. The six-model "
        "display omits Claude and GLM, but retains the original eight-model normalization "
        "and dashed mean profile so remaining radar shapes and colors stay comparable. "
        "The fixed row order is not a ranking. "
        + provider + " The panels are descriptive views of user-selected seeds, not evidence "
        "of population-wide superiority or statistical significance. Original per-seed "
        "values and mean/SD/rank/normalization tables accompany the figures.\n",
        encoding="utf-8",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    configure()
    source_hash = hashlib.sha256(args.source.read_bytes()).hexdigest()
    with args.source.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    args.output.mkdir(parents=True, exist_ok=True)
    manifest = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "source": str(args.source), "source_sha256": source_hash,
        "arm": "A11", "display_order": list(MODELS),
        "metrics": [{"field": m[0], "higher_is_better": m[3] > 0} for m in METRICS],
        "normalization": "fixed to the original eight-model panel and seed subset; reverse errors",
        "normalization_reference_models": list(REFERENCE_MODELS),
        "displayed_models": list(MODELS),
        "composite_score": False, "model_colors": COLORS,
        "matplotlib": matplotlib.__version__, "numpy": np.__version__,
        "subsets": {},
    }
    for name, seeds in SUBSETS.items():
        directory = args.output / name
        directory.mkdir(exist_ok=True)
        selected, mean, sd, score, average_reference, reference_mean, reference_score = aggregate(rows, seeds)
        flagged = provider_markers(selected)
        save_csv(directory / "source_rows_A11.csv", sorted(
            selected, key=lambda r: (MODELS.index(r["model"]), seeds.index(int(r["seed"])))) )
        summary = []
        for i, model in enumerate(MODELS):
            for j, (key, _, _, direction, _) in enumerate(METRICS):
                rank = 1 + int(np.sum(
                    direction * reference_mean[:, j] > direction * mean[i, j] + 1e-12
                ))
                summary.append({"model": model, "metric": key, "n": 3,
                                "mean": mean[i, j], "sample_SD": sd[i, j],
                                "higher_is_better": direction > 0,
                                "normalized_score": score[i, j], "metric_rank": rank,
                                "has_mixed_provider_run": model in flagged})
        save_csv(directory / "metric_summary.csv", summary)
        write_caption(directory / "figure_captions.txt", seeds, flagged)
        qc = {}
        for kind, maker in (("heatmap", heatmap), ("radar", radar)):
            fig = (maker(mean, score, seeds, flagged) if kind == "heatmap"
                   else maker(score, average_reference, seeds, flagged))
            qc[kind] = inspect_text(fig)
            assert not qc[kind]["outside_canvas"], qc[kind]
            assert not qc[kind]["text_overlaps"], qc[kind]
            for suffix in ("png", "pdf", "svg"):
                fig.savefig(directory / f"A11_{kind}.{suffix}", dpi=600, facecolor="white")
            fig.savefig(directory / f"A11_{kind}_preview.png", dpi=150, facecolor="white")
            plt.close(fig)
        manifest["subsets"][name] = {
            "seeds": seeds, "n_rows": len(selected), "mixed_provider_models": sorted(flagged),
            "average_profile": average_reference.tolist(), "layout_qc": qc,
            "normalization_reference_rows": len(REFERENCE_MODELS) * len(seeds),
            "best_by_metric": {m[0]: [REFERENCE_MODELS[i] for i in range(len(REFERENCE_MODELS))
                                             if np.isclose(reference_score[i, j], 1, atol=1e-12)]
                               for j, m in enumerate(METRICS)},
        }
    assert hashlib.sha256(args.source.read_bytes()).hexdigest() == source_hash, "Source changed"
    manifest["files"] = {str(p.relative_to(args.output)): hashlib.sha256(p.read_bytes()).hexdigest()
                            for p in sorted(args.output.rglob("*")) if p.is_file() and p.name != "manifest.json"}
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "source_unchanged": True,
                      "subsets": manifest["subsets"]}, indent=2))


if __name__ == "__main__":
    main()
