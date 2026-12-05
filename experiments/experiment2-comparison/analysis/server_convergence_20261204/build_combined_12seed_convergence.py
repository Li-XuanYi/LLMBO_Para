from __future__ import annotations

import csv
import io
import json
import subprocess
import tarfile
from pathlib import Path

import matplotlib
import numpy as np
from matplotlib.ticker import FormatStrFormatter

matplotlib.use("Agg")
import matplotlib.pyplot as plt


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = HERE / "combined_12seed_convergence"
SEED_CONFIG = ROOT / "outputs" / "experiment2_comparison_20261122" / "source" / "selected_12_seeds.json"
FINAL_CSV = ROOT / "outputs" / "experiment2_comparison_20261122" / "source" / "comparison-final.csv"
ABLATION_CSV = (
    ROOT
    / "server_setup_20261118"
    / "formal_30seed_results_20261120"
    / "analysis-final-20261121"
    / "candidate_trajectories.csv"
)
REMOTE_ROOT = "/home/wang/kitty/LLMBO_Para/experiments/02_comparison/raw/formal-comparison/main-panel-20261121"
BASELINE_METHODS = ["NSGA-II", "SMPSO", "GDE3", "MOEA-D", "qLogEHVI", "JES-LB", "STAGE-BO", "MOBO-OSD"]
METHODS = ["BO", "Full framework", *BASELINE_METHODS]
PLOT_LABELS = {"Full framework": "LLMBO (full framework)"}
ARMS = {"BO": "A00", "Full framework": "A11"}
N_BOOTSTRAP = 20_000
BOOTSTRAP_SEED = 20261204


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def fetch_external_summaries(seeds: list[str]) -> list[dict]:
    relative_paths = [f"{method}/s{seed}/summary.json" for method in BASELINE_METHODS for seed in seeds]
    result = subprocess.run(
        [
            "ssh",
            "-o",
            "BatchMode=yes",
            "-o",
            "ConnectTimeout=12",
            "107",
            "tar",
            "-czf",
            "-",
            "-C",
            REMOTE_ROOT,
            *relative_paths,
        ],
        check=True,
        capture_output=True,
        timeout=300,
    )
    summaries = []
    with tarfile.open(fileobj=io.BytesIO(result.stdout), mode="r:gz") as archive:
        for relative_path in relative_paths:
            member = archive.extractfile(relative_path)
            if member is None:
                raise FileNotFoundError(f"Missing remote summary: {relative_path}")
            summaries.append(json.load(member))
    if len(summaries) != len(relative_paths):
        raise ValueError(f"Expected {len(relative_paths)} summaries, received {len(summaries)}")
    return summaries


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    seed_config = json.loads(SEED_CONFIG.read_text(encoding="utf-8"))
    seeds = [str(seed) for seed in seed_config["order"]]
    if len(seeds) != 12 or len(set(seeds)) != 12:
        raise ValueError(f"Expected 12 unique preselected seeds, got {seeds}")

    final_rows = read_csv(FINAL_CSV)
    final_index = {(str(row["seed"]), row["method"]): row for row in final_rows}
    expected_final_keys = {(seed, method) for seed in seeds for method in METHODS}
    if len(final_index) != len(final_rows):
        raise ValueError("Duplicate (seed, method) rows in comparison-final.csv")
    if not expected_final_keys.issubset(final_index):
        missing = sorted(expected_final_keys - final_index.keys())
        raise ValueError(f"Missing final-table rows: {missing}")

    curves: dict[tuple[str, str], tuple[list[int], list[float]]] = {}
    source_rows = read_csv(ABLATION_CSV)
    grouped: dict[tuple[str, str], list[dict[str, str]]] = {}
    for row in source_rows:
        seed = str(row["seed"])
        if seed in seeds and row["arm"] in ARMS.values():
            method = next(name for name, arm in ARMS.items() if arm == row["arm"])
            grouped.setdefault((method, seed), []).append(row)

    for method, arm in ARMS.items():
        for seed in seeds:
            rows = grouped.get((method, seed), [])
            rows.sort(key=lambda row: int(row["evaluation_ordinal"]))
            if len(rows) != 66:
                raise ValueError(f"{method}, seed {seed}: expected 66 evaluations, got {len(rows)}")
            xs = [0] + [int(row["cumulative_DFN"]) for row in rows]
            ys = [0.0] + [float(row["HV"]) for row in rows]
            if xs != list(range(0, 199, 3)):
                raise ValueError(f"Unexpected budget grid for {method}, seed {seed}: {xs}")
            if any(right + 1e-12 < left for left, right in zip(ys, ys[1:])):
                raise ValueError(f"Non-monotonic cumulative HV for {method}, seed {seed}")
            official = float(final_index[(seed, method)]["final_hv"])
            if abs(ys[-1] - official) > 1e-9:
                raise ValueError(f"Ablation endpoint mismatch for {method}, seed {seed}: {ys[-1]} vs {official}")
            curves[(method, seed)] = (xs, ys)

    cache_path = OUT / "raw_hv_trajectories_12seeds.csv"
    prior_audit_path = OUT / "convergence_audit_12seeds.json"
    prior_audit = json.loads(prior_audit_path.read_text(encoding="utf-8")) if prior_audit_path.exists() else {}
    summary_audit = prior_audit.get("external_summary_checks", [])
    remote_summary_count = int(prior_audit.get("external_summary_count", 0))
    remote_trajectory_source = "previously fetched and validated remote summaries"
    seen = set()
    summaries = []
    if cache_path.exists():
        cached_rows = read_csv(cache_path)
        cached_external: dict[tuple[str, str], list[dict[str, str]]] = {}
        for row in cached_rows:
            method, seed = row["method"], str(row["seed"])
            if method in BASELINE_METHODS and seed in seeds:
                cached_external.setdefault((method, seed), []).append(row)
        for method in BASELINE_METHODS:
            for seed in seeds:
                rows = sorted(cached_external.get((method, seed), []), key=lambda row: int(row["dfn_calls"]))
                if len(rows) != 67:
                    raise ValueError(f"Cached baseline curve {method}, seed {seed}: expected 67 points, got {len(rows)}")
                xs = [int(row["dfn_calls"]) for row in rows]
                ys = [float(row["cumulative_hv"]) for row in rows]
                if xs != list(range(0, 199, 3)):
                    raise ValueError(f"Unexpected cached budget grid for {method}, seed {seed}: {xs}")
                official = float(final_index[(seed, method)]["final_hv"])
                if abs(ys[-1] - official) > 1e-9:
                    raise ValueError(f"Cached endpoint mismatch for {method}, seed {seed}: {ys[-1]} vs {official}")
                curves[(method, seed)] = (xs, ys)
                seen.add((method, seed))
        if not summary_audit or remote_summary_count != len(BASELINE_METHODS) * len(seeds):
            raise ValueError("Cached remote curves lack the prior 96-summary validation audit")
        remote_trajectory_source = "local trajectory cache from 96 previously fetched, validated remote summaries"
    else:
        summaries = fetch_external_summaries(seeds)
        if len(summaries) != len(BASELINE_METHODS) * len(seeds):
            raise ValueError("Wrong number of external baseline summaries")
        for summary in summaries:
            method = summary.get("method")
            seed = str(summary.get("seed"))
            key = (method, seed)
            if method not in BASELINE_METHODS or seed not in seeds or key in seen:
                raise ValueError(f"Unexpected or duplicate remote summary: {key}")
            seen.add(key)
            if summary.get("status") != "complete":
                raise ValueError(f"Run not complete: {method}, seed {seed}")
            hv_map = summary.get("metrics", {}).get("HV_by_DFN")
            if not hv_map:
                raise ValueError(f"Missing HV_by_DFN: {method}, seed {seed}")
            points = sorted((int(x), float(y)) for x, y in hv_map.items())
            xs, ys = [x for x, _ in points], [y for _, y in points]
            if xs != list(range(0, 199, 3)):
                raise ValueError(f"Unexpected budget grid for {method}, seed {seed}: {xs}")
            if any(right + 1e-12 < left for left, right in zip(ys, ys[1:])):
                raise ValueError(f"Non-monotonic cumulative HV for {method}, seed {seed}")
            endpoint = float(summary["metrics"]["final_hv"])
            official = float(final_index[(seed, method)]["final_hv"])
            if abs(ys[-1] - endpoint) > 1e-10 or abs(endpoint - official) > 1e-9:
                raise ValueError(f"Endpoint mismatch for {method}, seed {seed}: curve={ys[-1]}, summary={endpoint}, table={official}")
            curves[(method, seed)] = (xs, ys)
            summary_audit.append({"method": method, "seed": seed, "points": len(xs), "final_hv": endpoint})
        remote_summary_count = len(summaries)
        remote_trajectory_source = "fetched from server and validated against summary plus final table"

    if seen != {(method, seed) for method in BASELINE_METHODS for seed in seeds}:
        raise ValueError("The fetched external baseline set is incomplete")
    canonical_xs = list(range(0, 199, 3))
    raw_rows = []
    for method in METHODS:
        for seed in seeds:
            xs, _ = curves[(method, seed)]
            if xs != canonical_xs:
                raise ValueError(f"Budget grid mismatch for {method}, seed {seed}")
            for x, hv in zip(xs, curves[(method, seed)][1]):
                raw_rows.append({"method": method, "seed": seed, "dfn_calls": x, "cumulative_hv": hv})

    rng = np.random.default_rng(BOOTSTRAP_SEED)
    resample_idx = rng.integers(0, len(seeds), size=(N_BOOTSTRAP, len(seeds)))
    mean_rows = []
    series_audit = []
    bands = {}
    for method in METHODS:
        values = np.asarray([curves[(method, seed)][1] for seed in seeds], dtype=float)
        means = values.mean(axis=0)
        boot_means = values[resample_idx].mean(axis=1)
        lower, upper = np.quantile(boot_means, [0.025, 0.975], axis=0)
        lower = np.clip(lower, 0.0, 1.0)
        upper = np.clip(upper, 0.0, 1.0)
        bands[method] = (means, lower, upper)
        end_values = values[:, -1]
        series_audit.append(
            {
                "method": method,
                "n_seeds": len(seeds),
                "final_hv_mean": float(end_values.mean()),
                "final_hv_sd": float(end_values.std(ddof=1)),
                "final_hv_min": float(end_values.min()),
                "final_hv_max": float(end_values.max()),
                "unique_final_hv_values": int(np.unique(end_values).size),
            }
        )
        for i, x in enumerate(canonical_xs):
            row = {
                "method": method,
                "dfn_calls": x,
                "mean_hv": means[i],
                "ci95_pointwise_lower": lower[i],
                "ci95_pointwise_upper": upper[i],
                "sample_sd": values[:, i].std(ddof=1),
            }
            row.update({f"seed_{seed}_hv": values[j, i] for j, seed in enumerate(seeds)})
            mean_rows.append(row)

    with (OUT / "mean_hv_trajectories_12seeds.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(mean_rows[0]))
        writer.writeheader()
        writer.writerows(mean_rows)
    with (OUT / "final_hv_by_seed_12seeds.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=["method", "seed", "final_hv"])
        writer.writeheader()
        for method in METHODS:
            for seed in seeds:
                writer.writerow({"method": method, "seed": seed, "final_hv": curves[(method, seed)][1][-1]})
    with (OUT / "raw_hv_trajectories_12seeds.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=["method", "seed", "dfn_calls", "cumulative_hv"])
        writer.writeheader()
        writer.writerows(raw_rows)

    colors = ["#0072B2", "#D55E00", "#E69F00", "#009E73", "#56B4E9", "#CC79A7", "#000000", "#A67C00", "#332288", "#AA4499"]
    linestyles = ["-", "-", "--", "-.", ":", "-", "--", "-.", ":", "--"]
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Arial", "Liberation Sans", "DejaVu Sans"],
            "font.size": 8,
            "axes.labelsize": 9,
            "axes.titlesize": 9,
            "xtick.labelsize": 8,
            "ytick.labelsize": 8,
            "legend.fontsize": 7,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )
    fig, (ax_full, ax_zoom) = plt.subplots(
        2,
        1,
        figsize=(9.2, 6.8),
        sharex=False,
        gridspec_kw={"height_ratios": [1, 1.1]},
    )
    for index, method in enumerate(METHODS):
        means, lower, upper = bands[method]
        line_width = 2.35 if method == "Full framework" else (1.8 if method == "BO" else 1.35)
        zorder = 5 if method == "Full framework" else (4 if method == "BO" else 2)
        for ax in (ax_full, ax_zoom):
            ax.fill_between(
                canonical_xs,
                lower,
                upper,
                step="post",
                color=colors[index],
                alpha=0.055 if method != "Full framework" else 0.11,
                linewidth=0,
                zorder=1,
            )
            ax.step(
                canonical_xs,
                means,
                where="post",
                color=colors[index],
                linestyle=linestyles[index],
                linewidth=line_width,
                label=PLOT_LABELS.get(method, method),
                zorder=zorder,
            )
    for ax in (ax_full, ax_zoom):
        ax.axvline(48, color="#555555", linestyle=":", linewidth=0.9, zorder=1)
        ax.grid(axis="y", color="#D9DDE2", linewidth=0.55)
        ax.spines["left"].set_color("#8B929A")
        ax.spines["bottom"].set_color("#8B929A")
        ax.tick_params(length=3, color="#666666")
    ax_full.set_xlim(0, 198)
    ax_full.set_ylim(0, 1.0)
    ax_full.set_xticks([0, 48, 78, 108, 138, 168, 198])
    ax_full.set_yticks(np.arange(0, 1.01, 0.2))
    ax_full.set_ylabel("Cumulative HV")
    ax_full.set_title("Full budget", loc="left", pad=4)

    zoom_mask = np.asarray(canonical_xs) >= 48
    zoom_low = min(float(bands[method][1][zoom_mask].min()) for method in METHODS)
    zoom_high = max(float(bands[method][2][zoom_mask].max()) for method in METHODS)
    zoom_pad = max(0.006, (zoom_high - zoom_low) * 0.06)
    zoom_bottom = max(0.0, zoom_low - zoom_pad)
    zoom_top = min(1.0, zoom_high + zoom_pad)
    ax_zoom.set_xlim(48, 198)
    ax_zoom.set_ylim(zoom_bottom, zoom_top)
    ax_zoom.set_xticks([48, 78, 108, 138, 168, 198])
    ax_zoom.set_yticks(np.linspace(zoom_bottom, zoom_top, 5))
    ax_zoom.yaxis.set_major_formatter(FormatStrFormatter("%.3f"))
    ax_zoom.set_ylabel("Cumulative HV (expanded)")
    ax_zoom.set_xlabel("Cumulative DFN solver calls")
    ax_zoom.set_title("Expanded view after the 48-call initialization budget", loc="left", pad=4)
    ax_full.text(49, 0.035, "48-call point", fontsize=7, color="#555555", va="bottom")
    handles, labels = ax_full.get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=5, frameon=False, bbox_to_anchor=(0.5, 0.055), columnspacing=1.25, handlelength=2.0)
    fig.text(
        0.5,
        0.018,
        "Lines: mean over 12 paired seeds; shaded bands: pointwise 95% percentile-bootstrap CI (20,000 resamples).",
        ha="center",
        fontsize=7,
    )
    fig.subplots_adjust(left=0.09, right=0.99, top=0.97, bottom=0.17, hspace=0.33)
    fig.savefig(OUT / "hv_convergence_all_methods_12seeds.png", dpi=600, bbox_inches="tight", facecolor="white")
    fig.savefig(OUT / "hv_convergence_all_methods_12seeds.pdf", bbox_inches="tight", facecolor="white")
    plt.close(fig)

    baseline_shared_prefix = {}
    for seed in seeds:
        baseline_curves = [curves[(method, seed)][1] for method in BASELINE_METHODS]
        prefix = [curve[:17] for curve in baseline_curves]
        shared_budget_points = sum(len({round(curve[i], 12) for curve in prefix}) == 1 for i in range(17))
        bo_prefix = curves[("BO", seed)][1][:17]
        matched_bo = [
            method
            for method in BASELINE_METHODS
            if np.allclose(curves[(method, seed)][1][:17], bo_prefix, rtol=0, atol=1e-12)
        ]
        first_divergence = next(
            (
                canonical_xs[i]
                for i in range(17, len(canonical_xs))
                if len({round(curve[i], 12) for curve in baseline_curves}) > 1
            ),
            None,
        )
        baseline_shared_prefix[seed] = {
            "all_eight_baselines_same_hv_points_through_48_calls": shared_budget_points,
            "total_points_including_zero": 17,
            "identical_whole_prefix": shared_budget_points == 17,
            "baseline_prefixes_matching_archived_BO_A00": matched_bo,
            "first_baseline_divergence_call_after_48": first_divergence,
        }

    audit = {
        "retrieved_at_local": __import__("datetime").datetime.now().astimezone().isoformat(timespec="seconds"),
        "server": "107",
        "remote_queue": REMOTE_ROOT,
        "seeds": seeds,
        "methods": METHODS,
        "external_summary_count": remote_summary_count,
        "remote_trajectory_source": remote_trajectory_source,
        "ablation_source": str(ABLATION_CSV),
        "formal_final_table": str(FINAL_CSV),
        "budget_grid": canonical_xs,
        "points_per_curve": len(canonical_xs),
        "curve_count": len(curves),
        "raw_trajectory_rows": len(raw_rows),
        "final_endpoints_match_formal_table": True,
        "all_curves_monotone": True,
        "bootstrap": {
            "type": "pointwise percentile bootstrap of the across-seed mean",
            "confidence_level": 0.95,
            "resamples": N_BOOTSTRAP,
            "rng_seed": BOOTSTRAP_SEED,
            "independent_unit": "seed",
        },
        "external_baseline_shared_prefix_through_48_calls": baseline_shared_prefix,
        "final_hv_spread_by_method": series_audit,
        "external_summary_checks": summary_audit,
        "caveat": "The comparison combines the preselected 12-seed main-panel baselines with the paired BO and full-framework trajectories from the archived four-arm experiment; endpoints and fixed task settings were checked against the formal comparison table. Bands are pointwise, not simultaneous, and do not replace paired tests.",
    }
    (OUT / "convergence_audit_12seeds.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Validated {len(curves)} method-seed curves on {len(canonical_xs)} common budgets")
    print(f"Fetched external summaries: {len(summaries)}")
    print(f"Figure: {OUT / 'hv_convergence_all_methods_12seeds.png'}")
    print(f"Audit: {OUT / 'convergence_audit_12seeds.json'}")


if __name__ == "__main__":
    main()
