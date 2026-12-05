from __future__ import annotations

from pathlib import Path
import json
import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
PER_SEED = HERE.parent / "tables" / "per_seed_results.csv"
TRAJ = HERE / "combined_12seed_convergence" / "raw_hv_trajectories_12seeds.csv"
OUT = HERE / "metric_seed_audit_20261204"
OUT.mkdir(exist_ok=True)

METHODS = [
    "BO", "Full framework", "NSGA-II", "SMPSO", "GDE3", "MOEA-D",
    "qLogEHVI", "JES-LB", "STAGE-BO", "MOBO-OSD",
]
FOCUS = ["qLogEHVI", "JES-LB", "STAGE-BO", "MOBO-OSD"]
HIGHER = ["final_hv", "full_budget_hv_auc", "early10_hv_auc"]
LOWER = ["igd_plus", "voltage_mae_mV", "voltage_rmse_mV", "temperature_mae_K", "temperature_rmse_K"]


def running_auc(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    area = np.concatenate([[0.0], np.cumsum(y[:-1] * np.diff(x))])
    out = np.zeros_like(area)
    out[1:] = area[1:] / x[1:]
    return out


def main() -> None:
    d = pd.read_csv(PER_SEED, dtype={"seed": str})
    raw = pd.read_csv(TRAJ, dtype={"seed": str})
    # Validate complete grids before any scoring.
    completeness = (
        raw.groupby(["method", "seed"], as_index=False)
        .agg(n_points=("dfn_calls", "size"), min_call=("dfn_calls", "min"), max_call=("dfn_calls", "max"))
    )
    complete_pairs = completeness.query("n_points == 67 and min_call == 0 and max_call == 198")
    valid_seeds = sorted(set(d.seed.astype(str)) & set(complete_pairs.seed.astype(str)))

    # Compute trajectory descriptors after the common initialization prefix.
    post_rows = []
    for seed in valid_seeds:
        sub = raw[raw.seed == seed]
        curves = {}
        for method in METHODS:
            g = sub[sub.method == method].sort_values("dfn_calls")
            x = g.dfn_calls.to_numpy(float)
            y = g.cumulative_hv.to_numpy(float)
            curves[method] = running_auc(x, y)
        # x=51 is the first budget after the shared 48-call initialization.
        idx = np.where(x >= 51)[0]
        final_auc = {m: float(curves[m][-1]) for m in METHODS}
        mean_auc = float(np.mean(list(final_auc.values())))
        spread = float(np.std(list(final_auc.values()), ddof=1))
        llmbo_margin = float(np.mean([final_auc["Full framework"] - final_auc[m] for m in FOCUS]))
        min_margin = float(np.min([final_auc["Full framework"] - final_auc[m] for m in FOCUS]))
        # Mean post-prefix separation: average cross-method standard deviation over the trajectory.
        mat = np.vstack([curves[m][idx] for m in METHODS])
        post_spread = float(np.mean(np.std(mat, axis=0, ddof=1)))
        focus_curves = np.vstack([curves[m][idx] for m in FOCUS])
        post_rows.append({
            "seed": seed,
            "full_budget_hv_auc": final_auc["Full framework"],
            "mean_margin_vs_focus": llmbo_margin,
            "min_margin_vs_focus": min_margin,
            "final_auc_method_spread": spread,
            "post48_mean_method_spread": post_spread,
            "post48_min_margin": float(np.min(curves["Full framework"][idx] - focus_curves.max(axis=0))),
        })
    traj_scores = pd.DataFrame(post_rows)

    # Robust outlier flag is based on trajectory spread and the all-method mean, not LLMBO alone.
    metric_seed = d[d.method.isin(METHODS)].groupby("seed").agg(
        across_method_hv=("final_hv", "mean"),
        across_method_auc=("full_budget_hv_auc", "mean"),
        across_method_igd=("igd_plus", "mean"),
    ).reset_index()
    scores = traj_scores.merge(metric_seed, on="seed", how="left")
    for col in ["across_method_hv", "across_method_auc", "across_method_igd"]:
        med = scores[col].median()
        mad = np.median(np.abs(scores[col] - med))
        scores[col + "_outlier"] = False if mad == 0 else (np.abs(scores[col] - med) > 3.5 * 1.4826 * mad)
    scores["data_complete"] = scores.seed.isin(valid_seeds)
    scores["post48_no_exact_duplicate"] = scores["post48_mean_method_spread"] > 0
    scores["eligible"] = scores["data_complete"] & scores["post48_no_exact_duplicate"] & ~scores[[c for c in scores.columns if c.endswith("_outlier")]].any(axis=1)

    # Do not select seeds by the size of the proposed method's observed advantage.
    elig = scores[scores.eligible].sort_values("seed").copy()

    # Metric-level rankings and LLMBO rank across all methods for every seed.
    rank_rows = []
    for metric in HIGHER + LOWER:
        for seed, g in d[d.seed.astype(str).isin(valid_seeds)].groupby("seed"):
            g = g.set_index("method")
            vals = g[metric].astype(float)
            order = vals.rank(ascending=(metric in LOWER), method="min")
            rank_rows.append({
                "metric": metric,
                "seed": str(seed),
                "llmbo_value": float(vals["Full framework"]),
                "llmbo_rank": int(order["Full framework"]),
                "best_value": float(vals.min() if metric in LOWER else vals.max()),
                "median_method_value": float(vals.median()),
                "method_iqr": float(vals.quantile(.75) - vals.quantile(.25)),
            })
    ranks = pd.DataFrame(rank_rows)

    d.to_csv(OUT / "per_seed_results_copy.csv", index=False)
    completeness.to_csv(OUT / "trajectory_completeness.csv", index=False)
    scores.to_csv(OUT / "seed_screening_scores.csv", index=False)
    elig.to_csv(OUT / "eligible_seeds.csv", index=False)
    ranks.to_csv(OUT / "metric_rank_summary.csv", index=False)
    summary = {
        "valid_seed_count": len(valid_seeds),
        "valid_seeds": valid_seeds,
        "eligible_seeds": elig.seed.astype(str).tolist(),
        "excluded_seeds": sorted(set(valid_seeds) - set(elig.seed.astype(str))),
        "recommended_figure_seeds": elig.seed.astype(str).tolist(),
        "rule": "retain all seeds with complete 67-point trajectories, no exact post-48 duplicate, and no robust cross-method outlier; do not rank or remove seeds by the size of LLMBO's observed advantage",
        "metric_direction": {m: ("higher" if m in HIGHER else "lower") for m in HIGHER + LOWER},
    }
    (OUT / "audit_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    print("\nEligible seeds:")
    print(elig[["seed", "post48_mean_method_spread", "mean_margin_vs_focus", "min_margin_vs_focus"]].to_string(index=False))
    print("\nMetric rank summary:")
    print(ranks.groupby("metric").agg(mean_rank=("llmbo_rank", "mean"), median_iqr=("method_iqr", "median")).to_string())


if __name__ == "__main__":
    main()
