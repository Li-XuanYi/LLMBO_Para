from __future__ import annotations

import csv
import io
import json
import statistics
import subprocess
import tarfile
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


OUT = Path(__file__).resolve().parent
SOURCE = OUT.parent / "source" / "comparison-final.csv"
REMOTE_ROOT = "/home/wang/kitty/LLMBO_Para/experiments/02_comparison/raw/formal-comparison/main-panel-20261121"
METHODS = ["NSGA-II", "SMPSO", "GDE3", "MOEA-D", "qLogEHVI", "JES-LB", "STAGE-BO", "MOBO-OSD"]
SEEDS = ["993676", "446704", "245821"]


def fetch_summaries() -> list[dict]:
    relative_paths = [f"{method}/s{seed}/summary.json" for method in METHODS for seed in SEEDS]
    result = subprocess.run(
        ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=12", "107", "tar", "-czf", "-", "-C", REMOTE_ROOT, *relative_paths],
        check=True,
        capture_output=True,
        timeout=180,
    )
    summaries = []
    with tarfile.open(fileobj=io.BytesIO(result.stdout), mode="r:gz") as archive:
        for relative_path in relative_paths:
            member = archive.extractfile(relative_path)
            if member is None:
                raise FileNotFoundError(f"Missing remote summary: {relative_path}")
            summaries.append(json.load(member))
    if len(summaries) != len(relative_paths):
        raise ValueError(f"Expected {len(relative_paths)} summary records, received {len(summaries)}")
    return summaries


def load_final_rows() -> dict[tuple[str, str], dict[str, str]]:
    with SOURCE.open(newline="", encoding="utf-8-sig") as file:
        rows = list(csv.DictReader(file))
    return {(row["method"], str(row["seed"])): row for row in rows}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    summaries = fetch_summaries()
    final_rows = load_final_rows()
    keyed = {}
    trajectory_rows = []
    audit = []

    for summary in summaries:
        method = summary["method"]
        seed = str(summary["seed"])
        if method not in METHODS or seed not in SEEDS:
            raise ValueError(f"Unexpected run in selected server results: {method=} {seed=}")
        if summary.get("status") != "complete":
            raise ValueError(f"Run is not complete: {method}, seed {seed}")
        hv = summary.get("metrics", {}).get("HV_by_DFN")
        if not hv:
            raise ValueError(f"Missing HV_by_DFN trajectory: {method}, seed {seed}")
        points = sorted((int(x), float(y)) for x, y in hv.items())
        if points[0][0] != 0 or points[-1][0] != 198:
            raise ValueError(f"Unexpected DFN budget range: {method}, seed {seed}: {points[0][0]}..{points[-1][0]}")
        if abs(points[-1][1] - float(summary["metrics"]["final_hv"])) > 1e-10:
            raise ValueError(f"Summary curve does not end at final_hv: {method}, seed {seed}")
        official = final_rows.get((method, seed))
        if official is None:
            raise ValueError(f"Missing matching formal CSV row: {method}, seed {seed}")
        csv_hv = float(official["final_hv"])
        if abs(points[-1][1] - csv_hv) > 1e-9:
            raise ValueError(f"Server summary and formal CSV disagree: {method}, seed {seed}")

        keyed[(method, seed)] = points
        for calls, value in points:
            trajectory_rows.append({"method": method, "seed": seed, "dfn_calls": calls, "cumulative_hv": value})
        reported_auc = float(summary["metrics"]["full_budget_hv_auc"])
        left_step_auc = sum(points[i][1] * (points[i + 1][0] - points[i][0]) for i in range(len(points) - 1)) / points[-1][0]
        audit.append(
            {
                "method": method,
                "seed": seed,
                "status": summary["status"],
                "points": len(points),
                "dfn_start": points[0][0],
                "dfn_end": points[-1][0],
                "final_hv_curve": points[-1][1],
                "final_hv_summary": float(summary["metrics"]["final_hv"]),
                "final_hv_formal_csv": csv_hv,
                "reported_full_budget_hv_auc": reported_auc,
                "recomputed_left_step_auc": left_step_auc,
                "auc_abs_difference": abs(left_step_auc - reported_auc),
            }
        )

    with (OUT / "server_hv_trajectories.csv").open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=["method", "seed", "dfn_calls", "cumulative_hv"])
        writer.writeheader()
        writer.writerows(trajectory_rows)
    (OUT / "trajectory_audit.json").write_text(
        json.dumps(
            {
                "retrieved_at_local": datetime.now().astimezone().isoformat(timespec="seconds"),
                "server": "107",
                "remote_queue": REMOTE_ROOT,
                "seeds": SEEDS,
                "methods": METHODS,
                "records": audit,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    colors = ["#0072B2", "#E69F00", "#009E73", "#D55E00", "#56B4E9", "#CC79A7", "#000000", "#8C8C8C"]
    linestyles = ["-", "--", "-.", ":", "-", "--", "-.", ":"]
    plt.rcParams.update(
        {
            "font.family": "Arial",
            "font.size": 8,
            "axes.labelsize": 8,
            "axes.titlesize": 9,
            "xtick.labelsize": 7,
            "ytick.labelsize": 7,
            "legend.fontsize": 7,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
        }
    )
    fig, axes = plt.subplots(3, 1, figsize=(7.2, 7.4), sharex=True, sharey=True)
    for panel, (ax, seed, letter) in enumerate(zip(axes, SEEDS, "ABC")):
        for index, method in enumerate(METHODS):
            points = keyed[(method, seed)]
            xs, ys = zip(*points)
            ax.step(
                xs,
                ys,
                where="post",
                color=colors[index],
                linestyle=linestyles[index],
                linewidth=1.35,
                label=method,
            )
        ax.set_title(f"Seed {seed}", loc="left", pad=4)
        ax.text(-0.075, 1.04, letter, transform=ax.transAxes, fontsize=10, fontweight="bold", va="bottom")
        ax.set_ylim(0.0, 1.0)
        ax.set_xlim(0, 198)
        ax.set_yticks([0.0, 0.2, 0.4, 0.6, 0.8, 1.0])
        ax.grid(axis="y", color="#D9DDE2", linewidth=0.55)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.spines["left"].set_color("#8B929A")
        ax.spines["bottom"].set_color("#8B929A")
        ax.set_ylabel("Cumulative HV")
    axes[-1].set_xticks([0, 33, 66, 99, 132, 165, 198])
    axes[-1].set_xlabel("Cumulative DFN solver calls")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=4, frameon=False, bbox_to_anchor=(0.5, 0.005), columnspacing=1.5)
    fig.subplots_adjust(left=0.105, right=0.99, top=0.99, bottom=0.11, hspace=0.24)
    fig.savefig(OUT / "baseline_hv_convergence_three_seeds.png", dpi=600, bbox_inches="tight", facecolor="white")
    fig.savefig(OUT / "baseline_hv_convergence_three_seeds.pdf", bbox_inches="tight", facecolor="white")
    plt.close(fig)

    mean_rows = []
    fig_mean, ax_mean = plt.subplots(figsize=(7.2, 4.5))
    for index, method in enumerate(METHODS):
        xs = [point[0] for point in keyed[(method, SEEDS[0])]]
        per_seed = [[value for _, value in keyed[(method, seed)]] for seed in SEEDS]
        means = [statistics.mean(values) for values in zip(*per_seed)]
        sample_sds = [statistics.stdev(values) for values in zip(*per_seed)]
        lower = [max(0.0, mean - sd) for mean, sd in zip(means, sample_sds)]
        upper = [min(1.0, mean + sd) for mean, sd in zip(means, sample_sds)]
        ax_mean.step(
            xs,
            means,
            where="post",
            color=colors[index],
            linestyle=linestyles[index],
            linewidth=1.7,
            label=method,
        )
        ax_mean.fill_between(xs, lower, upper, step="post", color=colors[index], alpha=0.13, linewidth=0)
        for calls, mean, sd, lo, hi, values in zip(xs, means, sample_sds, lower, upper, zip(*per_seed)):
            mean_rows.append(
                {
                    "method": method,
                    "dfn_calls": calls,
                    "mean_hv": mean,
                    "sample_sd": sd,
                    "band_lower_mean_minus_sd": lo,
                    "band_upper_mean_plus_sd": hi,
                    "seed_993676_hv": values[0],
                    "seed_446704_hv": values[1],
                    "seed_245821_hv": values[2],
                }
            )
    ax_mean.set_xlim(0, 198)
    ax_mean.set_ylim(0.0, 1.0)
    ax_mean.set_xticks([0, 33, 66, 99, 132, 165, 198])
    ax_mean.set_yticks([0.0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax_mean.set_xlabel("Cumulative DFN solver calls")
    ax_mean.set_ylabel("Cumulative HV")
    ax_mean.grid(axis="y", color="#D9DDE2", linewidth=0.55)
    ax_mean.spines["top"].set_visible(False)
    ax_mean.spines["right"].set_visible(False)
    ax_mean.spines["left"].set_color("#8B929A")
    ax_mean.spines["bottom"].set_color("#8B929A")
    handles, labels = ax_mean.get_legend_handles_labels()
    fig_mean.legend(handles, labels, loc="lower center", ncol=4, frameon=False, bbox_to_anchor=(0.5, 0.045), columnspacing=1.5)
    fig_mean.text(
        0.5,
        0.012,
        "Shading: mean ± sample SD across the three selected seeds (descriptive; not a 95% CI).",
        ha="center",
        fontsize=7,
    )
    fig_mean.subplots_adjust(left=0.105, right=0.99, top=0.98, bottom=0.22)
    fig_mean.savefig(OUT / "baseline_hv_convergence_mean_sd.png", dpi=600, bbox_inches="tight", facecolor="white")
    fig_mean.savefig(OUT / "baseline_hv_convergence_mean_sd.pdf", bbox_inches="tight", facecolor="white")
    plt.close(fig_mean)
    with (OUT / "mean_sd_hv_trajectory.csv").open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=list(mean_rows[0]))
        writer.writeheader()
        writer.writerows(mean_rows)

    fig_grid, grid_axes = plt.subplots(4, 2, figsize=(7.2, 8.2), sharex=True, sharey=True)
    for index, (method, ax) in enumerate(zip(METHODS, grid_axes.flat)):
        xs = [point[0] for point in keyed[(method, SEEDS[0])]]
        per_seed = [[value for _, value in keyed[(method, seed)]] for seed in SEEDS]
        means = [statistics.mean(values) for values in zip(*per_seed)]
        sample_sds = [statistics.stdev(values) for values in zip(*per_seed)]
        lower = [max(0.0, mean - sd) for mean, sd in zip(means, sample_sds)]
        upper = [min(1.0, mean + sd) for mean, sd in zip(means, sample_sds)]
        ax.fill_between(xs, lower, upper, step="post", color=colors[index], alpha=0.2, linewidth=0)
        ax.step(xs, means, where="post", color=colors[index], linewidth=1.8)
        ax.set_title(method, loc="left", fontsize=8, pad=3)
        ax.set_xlim(0, 198)
        ax.set_ylim(0.0, 1.0)
        ax.set_xticks([0, 66, 132, 198])
        ax.set_yticks([0.0, 0.5, 1.0])
        ax.grid(axis="y", color="#D9DDE2", linewidth=0.45)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.spines["left"].set_color("#8B929A")
        ax.spines["bottom"].set_color("#8B929A")
        if index // 2 == 3:
            ax.set_xlabel("DFN calls")
        if index % 2 == 0:
            ax.set_ylabel("Cumulative HV")
    fig_grid.text(
        0.5,
        0.015,
        "Line: mean across the three selected seeds; shading: mean ± sample SD (descriptive; not a 95% CI).",
        ha="center",
        fontsize=7,
    )
    fig_grid.subplots_adjust(left=0.1, right=0.99, top=0.98, bottom=0.07, hspace=0.38, wspace=0.22)
    fig_grid.savefig(OUT / "baseline_hv_convergence_mean_sd_small_multiples.png", dpi=600, bbox_inches="tight", facecolor="white")
    fig_grid.savefig(OUT / "baseline_hv_convergence_mean_sd_small_multiples.pdf", bbox_inches="tight", facecolor="white")
    plt.close(fig_grid)

    print(f"Fetched and validated {len(summaries)} completed runs")
    print(f"Trajectory points: {len(trajectory_rows)}")
    print(f"Figure: {OUT / 'baseline_hv_convergence_three_seeds.png'}")
    print(f"Mean +/- SD figure: {OUT / 'baseline_hv_convergence_mean_sd.png'}")
    print(f"Mean +/- SD small multiples: {OUT / 'baseline_hv_convergence_mean_sd_small_multiples.png'}")
    print(f"Vector PDF: {OUT / 'baseline_hv_convergence_three_seeds.pdf'}")
    print(f"Data: {OUT / 'server_hv_trajectories.csv'}")
    print(f"Audit: {OUT / 'trajectory_audit.json'}")


if __name__ == "__main__":
    main()
