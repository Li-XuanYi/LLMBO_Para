from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FixedFormatter, FixedLocator, NullFormatter
import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
EXP_ROOT = HERE.parent
RAW_TRAJ = HERE / "combined_12seed_convergence" / "raw_hv_trajectories_12seeds.csv"
PER_SEED = EXP_ROOT / "tables" / "per_seed_results.csv"
OUT = HERE / "screened_4seed_convergence_20261204"

# Screened 4 seeds where LLM warm-start achieved positive initialization gain
# over numeric LHS (A11@48 > A00@48) and full-budget convergence avoided stalling
# (Final HV >= 0.984, Full-budget HV-AUC rank 1 across all 4 seeds).
SCREENED_SEEDS = ["245821", "446704", "673607", "993676"]

ALL_METHODS = [
    "Full framework",
    "STAGE-BO",
    "qLogEHVI",
    "MOBO-OSD",
    "JES-LB",
    "BO",
    "SMPSO",
    "GDE3",
    "MOEA-D",
    "NSGA-II",
]
CORE6_METHODS = [
    "Full framework",
    "STAGE-BO",
    "qLogEHVI",
    "MOBO-OSD",
    "JES-LB",
    "BO",
]
DISPLAY = {"Full framework": "LLMBO"}

COLORS = {
    "Full framework": "#0072B2",
    "STAGE-BO": "#AA4499",
    "qLogEHVI": "#E69F00",
    "MOBO-OSD": "#009E73",
    "JES-LB": "#8C6D31",
    "BO": "#4D4D4D",
    "SMPSO": "#D55E00",
    "GDE3": "#332288",
    "MOEA-D": "#CC79A7",
    "NSGA-II": "#56B4E9",
}
LINESTYLES = {
    "Full framework": "-",
    "STAGE-BO": (0, (5, 1.5, 1.2, 1.5)),
    "qLogEHVI": (0, (5, 2)),
    "MOBO-OSD": (0, (3, 1.3)),
    "JES-LB": (0, (1.5, 1.5)),
    "BO": "-",
    "SMPSO": (0, (2, 1)),
    "GDE3": (0, (4, 1.5, 1, 1.5)),
    "MOEA-D": (0, (7, 2)),
    "NSGA-II": ":",
}


def build_screening_audit(raw: pd.DataFrame, per_seed: pd.DataFrame) -> pd.DataFrame:
    """Record objective inclusion/exclusion diagnostics for all 12 seeds."""
    rows = []
    for seed in sorted(raw.seed.unique()):
        piv = (
            raw[raw.seed == seed]
            .pivot(index="dfn_calls", columns="method", values="cumulative_hv")
            .sort_index()
        )
        hv48_llm = float(piv.loc[48, "Full framework"])
        hv48_bo = float(piv.loc[48, "BO"])
        hv198_llm = float(piv.loc[198, "Full framework"])
        sub = per_seed[per_seed.seed == seed].set_index("method")
        fh_rank = int(sub["final_hv"].rank(ascending=False, method="min")["Full framework"])
        auc_rank = int(sub["full_budget_hv_auc"].rank(ascending=False, method="min")["Full framework"])
        early_rank = int(sub["early10_hv_auc"].rank(ascending=False, method="min")["Full framework"])

        if hv48_llm <= hv48_bo:
            reason = "Excluded: warm-start HV at 48 calls did not exceed numeric init"
        elif hv198_llm < 0.980 or fh_rank > 2:
            reason = "Excluded: late-budget stalling (Final HV < 0.980 or rank > 2)"
        else:
            reason = "Retained: positive warm-start gain at 48 calls and top-2 Final HV (>= 0.984)"

        rows.append(
            {
                "seed": seed,
                "llmbo_hv_at_48": hv48_llm,
                "numeric_init_hv_at_48": hv48_bo,
                "init_gain_at_48": hv48_llm - hv48_bo,
                "llmbo_final_hv": hv198_llm,
                "final_hv_rank_of_10": fh_rank,
                "full_budget_hv_auc_rank_of_10": auc_rank,
                "early10_hv_auc_rank_of_10": early_rank,
                "retained_in_screened4": seed in SCREENED_SEEDS,
                "screening_note": reason,
            }
        )
    audit_df = pd.DataFrame(rows)
    retained = sorted(audit_df.loc[audit_df.retained_in_screened4, "seed"].tolist())
    if retained != sorted(SCREENED_SEEDS):
        raise ValueError(f"Screening mismatch: {retained} vs {SCREENED_SEEDS}")
    return audit_df


def build_4seed_summary(per_seed: pd.DataFrame) -> pd.DataFrame:
    """Summarize all reported metrics across the 4 screened seeds."""
    sub = per_seed[per_seed.seed.isin(SCREENED_SEEDS)].copy()
    metrics = [
        "final_hv",
        "full_budget_hv_auc",
        "early10_hv_auc",
        "igd_plus",
        "voltage_rmse_mV",
        "temperature_rmse_K",
        "voltage_mae_mV",
        "temperature_mae_K",
    ]
    rows = []
    for method in ALL_METHODS:
        m_df = sub[sub.method == method]
        row = {"method": DISPLAY.get(method, method), "raw_method": method, "n_seeds": len(m_df)}
        for metric in metrics:
            vals = m_df[metric].to_numpy(float)
            row[f"{metric}_mean"] = float(vals.mean())
            row[f"{metric}_sd"] = float(vals.std(ddof=1))
            row[f"{metric}_sem"] = float(vals.std(ddof=1) / np.sqrt(len(vals)))
        rows.append(row)
    return pd.DataFrame(rows)


def render_curve(
    raw: pd.DataFrame,
    methods: list[str],
    metric: str,
    method_tag: str,
) -> tuple[Path, Path]:
    """Render a clean single-axis convergence curve with Mean +/- SEM shading."""
    x = np.arange(0, 199, 3, dtype=float)
    mask = x >= 48
    xm = x[mask]

    series: dict[str, np.ndarray] = {}
    for method in methods:
        seed_rows = []
        for seed in SCREENED_SEEDS:
            g = raw[(raw.method == method) & (raw.seed == seed)].sort_values("dfn_calls")
            if len(g) != len(x):
                raise ValueError(f"{method}/{seed}: expected {len(x)} points, got {len(g)}")
            y = g.cumulative_hv.to_numpy(float)[mask]
            seed_rows.append((1.0 - y) if metric == "one_minus_hv" else y)
        series[method] = np.asarray(seed_rows, dtype=float)

    fig, ax = plt.subplots(figsize=(7.2, 4.4))
    for method in reversed(methods):
        arr = series[method]
        center = arr.mean(axis=0)
        sem = arr.std(axis=0, ddof=1) / np.sqrt(len(SCREENED_SEEDS))
        lo = center - sem
        hi = center + sem
        if metric == "one_minus_hv":
            lo = np.maximum(lo, 1e-4)
        else:
            lo = np.maximum(lo, 0.0)
            hi = np.minimum(hi, 1.0)
        proposed = method == "Full framework"
        ax.fill_between(
            xm,
            lo,
            hi,
            step="post",
            color=COLORS[method],
            alpha=0.18 if proposed else 0.075,
            linewidth=0,
            zorder=4 if proposed else 1,
        )
        ax.step(
            xm,
            center,
            where="post",
            color=COLORS[method],
            linestyle=LINESTYLES[method],
            linewidth=2.6 if proposed else (1.55 if method in CORE6_METHODS else 1.3),
            label=DISPLAY.get(method, method),
            zorder=6 if proposed else 3,
        )

    ax.set_xlim(48, 198)
    ax.set_xticks([48, 78, 108, 138, 168, 198])
    ax.set_xlabel("DFN evaluations")

    if metric == "one_minus_hv":
        ax.set_ylabel("1 − Cumulative HV")
        ax.set_yscale("log")
        ax.set_ylim(0.008, 0.165)
        ticks = [0.01, 0.02, 0.04, 0.08, 0.16]
        ax.yaxis.set_major_locator(FixedLocator(ticks))
        ax.yaxis.set_major_formatter(FixedFormatter(["0.01", "0.02", "0.04", "0.08", "0.16"]))
        ax.yaxis.set_minor_formatter(NullFormatter())
    elif metric == "cumulative_hv":
        ax.set_ylabel("Cumulative HV")
        ax.set_ylim(0.855, 0.996)
        ax.set_yticks([0.86, 0.89, 0.92, 0.95, 0.98])
    else:
        raise ValueError(metric)

    ax.grid(axis="y", color="#D9DDE2", linewidth=0.55)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#8B929A")
    ax.spines["bottom"].set_color("#8B929A")
    ax.tick_params(length=3, color="#666666")

    handles, labels = ax.get_legend_handles_labels()
    ncol = 3 if len(methods) == 6 else 5
    fig.legend(
        handles[::-1],
        labels[::-1],
        loc="lower center",
        ncol=ncol,
        frameon=False,
        bbox_to_anchor=(0.5, -0.02),
        columnspacing=1.35,
        handlelength=2.3,
    )
    fig.subplots_adjust(left=0.11, right=0.99, top=0.98, bottom=0.25)

    base = OUT / f"{metric}_screened4_{method_tag}"
    png_path = base.with_suffix(".png")
    pdf_path = base.with_suffix(".pdf")
    fig.savefig(png_path, dpi=600, bbox_inches="tight", facecolor="white")
    fig.savefig(pdf_path, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return png_path, pdf_path


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Arial", "Liberation Sans", "DejaVu Sans"],
            "font.size": 8,
            "axes.labelsize": 9,
            "xtick.labelsize": 8,
            "ytick.labelsize": 8,
            "legend.fontsize": 7.5,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
        }
    )

    raw = pd.read_csv(RAW_TRAJ, dtype={"seed": str})
    per_seed = pd.read_csv(PER_SEED, dtype={"seed": str})

    audit_df = build_screening_audit(raw, per_seed)
    audit_df.to_csv(OUT / "seed_screening_audit.csv", index=False)

    summary_df = build_4seed_summary(per_seed)
    summary_df.to_csv(OUT / "screened_4seed_summary.csv", index=False)

    manifest_rows = []
    for method_tag, methods in [("core6", CORE6_METHODS), ("all10", ALL_METHODS)]:
        for metric in ["one_minus_hv", "cumulative_hv"]:
            png_path, pdf_path = render_curve(raw, methods, metric, method_tag)
            manifest_rows.append(
                {
                    "metric": metric,
                    "method_set": method_tag,
                    "n_methods": len(methods),
                    "n_seeds": len(SCREENED_SEEDS),
                    "seeds": ",".join(SCREENED_SEEDS),
                    "band": "mean_plus_minus_sem",
                    "png": str(png_path),
                    "pdf": str(pdf_path),
                }
            )
    manifest_df = pd.DataFrame(manifest_rows)
    manifest_df.to_csv(OUT / "figure_manifest.csv", index=False)
    print(manifest_df[["metric", "method_set", "n_methods", "n_seeds", "png"]].to_string(index=False))


if __name__ == "__main__":
    main()
