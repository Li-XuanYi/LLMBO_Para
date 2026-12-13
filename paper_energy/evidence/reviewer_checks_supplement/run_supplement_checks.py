"""Supplemental statistical, archive, and PyBaMM DFN verification for paper_energy revision.

Never modifies any source archive files; reads verified archives under
paper_energy/evidence and LLMBO_Para/paper_energy/data, runs deterministic PyBaMM 25.10.2
DFN diagnostics, and exports machine-readable CSV/JSON tables under
paper_energy/evidence/reviewer_checks_supplement/.
"""
from __future__ import annotations

import os
import sys
import json
import math
from pathlib import Path
from itertools import product

# Ensure Windows CasADi/IDAKLU shared libraries resolve inside non-interactive shells
VENV_SCRIPTS = Path(r"D:\A科研相关\参数识别\reproduction_20261114\.venv-pybamm312\Scripts")
CASADI_DIR = Path(r"D:\A科研相关\参数识别\reproduction_20261114\.venv-pybamm312\Lib\site-packages\casadi")
os.environ["PATH"] = f"{VENV_SCRIPTS};{CASADI_DIR};" + os.environ.get("PATH", "")
if hasattr(os, "add_dll_directory"):
    for _d in (VENV_SCRIPTS, CASADI_DIR):
        if _d.is_dir():
            os.add_dll_directory(str(_d))

import numpy as np
import pandas as pd
from scipy import stats
import pybamm

assert pybamm.__version__ == "25.10.2", f"Expected PyBaMM 25.10.2, got {pybamm.__version__}"

WORKSPACE = Path(r"D:\A科研相关\参数识别")
PE_ROOT = WORKSPACE / "paper_energy"
LP_ROOT = WORKSPACE / "LLMBO_Para" / "paper_energy"
OUT_DIR = PE_ROOT / "evidence" / "reviewer_checks_supplement"
OUT_DIR.mkdir(parents=True, exist_ok=True)

PARAMS = ["eps_s_n", "eps_s_p", "D_s_n_ref", "D_s_p_ref", "C_th", "G_th"]
BOUNDS = {
    "eps_s_n": (0.3, 0.7, "linear"),
    "eps_s_p": (0.3, 0.65, "linear"),
    "D_s_n_ref": (1e-15, 1e-12, "log10"),
    "D_s_p_ref": (1e-15, 1e-12, "log10"),
    "C_th": (20.0, 80.0, "log10"),
    "G_th": (0.02, 0.3, "log10"),
}
REF_PARAMS = {
    "eps_s_n": 0.5,
    "eps_s_p": 0.5,
    "D_s_n_ref": 1e-13,
    "D_s_p_ref": 2e-13,
    "C_th": 40.0,
    "G_th": 0.1,
}
METHODS_6 = ["BO", "LLMBO-MO", "STAGE-BO", "qLogEHVI", "MOBO-OSD", "JES-LB"]
METHODS_10 = [
    "LLMBO-MO", "BO", "STAGE-BO", "qLogEHVI", "MOBO-OSD", "JES-LB",
    "SMPSO", "NSGA-II", "MOEA-D", "GDE3",
]


def exact_sign_flip_p(diffs: np.ndarray) -> float:
    """Two-sided exact randomization (sign-flip) p-value for n<=12 paired diffs."""
    d = np.asarray(diffs, dtype=float)
    n = len(d)
    obs = abs(d.mean())
    if obs == 0.0:
        return 1.0
    signs = np.array(list(product([-1.0, 1.0], repeat=n)), dtype=float)
    means = np.abs((signs * d[None, :]).mean(axis=1))
    return float(np.mean(means >= obs - 1e-15))


def wilcoxon_p(diffs: np.ndarray) -> float:
    d = np.asarray(diffs, dtype=float)
    nz = d[np.abs(d) > 1e-15]
    if len(nz) == 0:
        return 1.0
    res = stats.wilcoxon(nz, alternative="two-sided", zero_method="wilcox")
    return float(res.pvalue)


def bootstrap_ci(diffs: np.ndarray, seed: int = 20261121, n_boot: int = 20000) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(diffs), size=(n_boot, len(diffs)))
    boot_means = diffs[idx].mean(axis=1)
    lo, hi = np.percentile(boot_means, [2.5, 97.5])
    return float(lo), float(hi)


def pareto_front_2d(xy: np.ndarray) -> np.ndarray:
    """Non-dominated front minimizing both columns, sorted by col 0 ascending."""
    pts = np.asarray(xy, dtype=float)
    pts = pts[np.lexsort((pts[:, 1], pts[:, 0]))]
    keep = [True]
    min_y = pts[0, 1]
    for y in pts[1:, 1]:
        if y < min_y - 1e-15:
            keep.append(True)
            min_y = y
        else:
            keep.append(False)
    return pts[np.asarray(keep)]


def build_base_params(params: dict[str, float], t0: float = 300.15, tamb: float = 298.15, rate_val: float = 1.0, t_end: float = 600.0):
    base = pybamm.ParameterValues("Chen2020").copy()
    R_gas = float(pybamm.constants.R.value)
    C_th = float(params["C_th"])
    G_th = float(params["G_th"])
    vol = 2e-5
    area = 0.005
    t_arr = np.array([0.0, t_end], dtype=float)
    current = 5.0 * float(rate_val)
    d_n = float(params["D_s_n_ref"])
    d_p = float(params["D_s_p_ref"])
    base.update(
        {
            "Negative electrode active material volume fraction": float(params["eps_s_n"]),
            "Positive electrode active material volume fraction": float(params["eps_s_p"]),
            "Negative electrode conductivity [S.m-1]": 215.0,
            "Positive electrode conductivity [S.m-1]": 0.18,
            "Negative electrode porosity": 0.25,
            "Positive electrode porosity": 0.335,
            "Cell volume [m3]": vol,
            "Cell cooling surface area [m2]": area,
            "Total heat transfer coefficient [W.m-2.K-1]": G_th / area,
            "Initial temperature [K]": float(t0),
            "Lower voltage cut-off [V]": 2.5,
            "Current function [A]": pybamm.Interpolant(t_arr, np.array([current, current]), pybamm.t, extrapolate=False),
            "Ambient temperature [K]": pybamm.Interpolant(t_arr, np.array([tamb, tamb]), pybamm.t, extrapolate=False),
            "Negative particle diffusivity [m2.s-1]": lambda sto, T, dn=d_n: dn * pybamm.exp(22000.0 / R_gas * (1.0 / 298.15 - 1.0 / T)),
            "Positive particle diffusivity [m2.s-1]": lambda sto, T, dp=d_p: dp * pybamm.exp(29000.0 / R_gas * (1.0 / 298.15 - 1.0 / T)),
        },
        check_already_exists=True,
    )
    base.update({"Cell heat capacity [J.K-1.m-3]": C_th / vol}, check_already_exists=False)
    return base


_MODEL_CACHE = {}
def run_pybamm_rate(params: dict[str, float], rate_val: float, *, t_end: float = 600.0, dt_out: float = 1.0,
                    t0: float = 300.15, tamb: float = 298.15, npts: int = 8, tol: float = 1e-6) -> dict:
    key = (npts, tol)
    if key not in _MODEL_CACHE:
        model = pybamm.lithium_ion.DFN(
            options={"thermal": "lumped", "use lumped thermal capacity": "true", "surface temperature": "ambient"}
        )
        solver = pybamm.IDAKLUSolver(rtol=tol, atol=tol, options={"num_threads": 1, "num_solvers": 1, "dt_max": 60.0})
        var_pts = {getattr(pybamm.standard_spatial_vars, k): npts for k in ("x_n", "x_s", "x_p", "r_n", "r_p")}
        _MODEL_CACHE[key] = (model, solver, var_pts)
    model, solver, var_pts = _MODEL_CACHE[key]
    base = build_base_params(params, t0=t0, tamb=tamb, rate_val=rate_val, t_end=t_end)
    sim = pybamm.Simulation(model, parameter_values=base, solver=solver, var_pts=var_pts)
    t_grid = np.arange(0.0, t_end + 0.5 * dt_out, dt_out)
    try:
        sol = sim.solve(t_eval=[0.0, t_end], t_interp=t_grid)
        t_out = np.asarray(sol["Time [s]"].entries, dtype=float)
        v_out = np.asarray(sol["Terminal voltage [V]"].entries, dtype=float)
        temp_out = np.asarray(sol["Volume-averaged cell temperature [K]"].entries, dtype=float)
        term = str(getattr(sol, "termination", ""))
        completed = (len(t_out) == len(t_grid)) and (abs(t_out[-1] - t_end) < 1e-6) and ("final time" in term.lower())
        return {
            "ok": True,
            "completed": bool(completed),
            "termination": term,
            "final_time_s": float(t_out[-1]),
            "time_s": t_out,
            "voltage_V": v_out,
            "temperature_K": temp_out,
        }
    except Exception as exc:
        return {
            "ok": False,
            "completed": False,
            "termination": f"{type(exc).__name__}: {exc}",
            "final_time_s": float("nan"),
            "time_s": np.array([]),
            "voltage_V": np.array([]),
            "temperature_K": np.array([]),
        }


def z_to_params(z: np.ndarray) -> dict[str, float]:
    out = {}
    for i, name in enumerate(PARAMS):
        lo, hi, tfm = BOUNDS[name]
        if tfm == "linear":
            out[name] = float(lo + z[i] * (hi - lo))
        else:
            out[name] = float(10.0 ** (math.log10(lo) + z[i] * (math.log10(hi) - math.log10(lo))))
    return out


def params_to_z(params: dict[str, float]) -> np.ndarray:
    z = np.zeros(len(PARAMS), dtype=float)
    for i, name in enumerate(PARAMS):
        lo, hi, tfm = BOUNDS[name]
        v = float(params[name])
        if tfm == "linear":
            z[i] = (v - lo) / (hi - lo)
        else:
            z[i] = (math.log10(v) - math.log10(lo)) / (math.log10(hi) - math.log10(lo))
    return z


def section_1_benchmark_and_stats():
    comp = pd.read_csv(PE_ROOT / "evidence/exp2/comparison-final.csv", dtype={"seed": str})
    comp["method_std"] = comp["method"].replace({"Full framework": "LLMBO-MO"})
    metrics = [
        ("early10_hv_auc", True),
        ("full_budget_hv_auc", True),
        ("final_hv", True),
        ("igd_plus", False),
        ("voltage_rmse_mV", False),
        ("temperature_rmse_K", False),
    ]
    summary_rows = []
    for m in METHODS_10:
        sub = comp[comp["method_std"] == m].sort_values("seed")
        row = {"method": m, "n": len(sub)}
        for col, _ in metrics:
            row[f"{col}_mean"] = float(sub[col].mean())
            row[f"{col}_sd"] = float(sub[col].std(ddof=1))
        summary_rows.append(row)
    pd.DataFrame(summary_rows).to_csv(OUT_DIR / "benchmark_10methods_12seeds.csv", index=False)

    # Paired tests: LLMBO-MO vs each of 9 other methods
    llm = comp[comp["method_std"] == "LLMBO-MO"].set_index("seed").sort_index()
    paired_rows = []
    for base_m in [m for m in METHODS_10 if m != "LLMBO-MO"]:
        base = comp[comp["method_std"] == base_m].set_index("seed").sort_index()
        assert llm.index.equals(base.index)
        for col, higher_better in metrics:
            diffs = (llm[col] - base[col]).to_numpy(float) if higher_better else (base[col] - llm[col]).to_numpy(float)
            lo, hi = bootstrap_ci(diffs)
            wins = int(np.sum(diffs > 1e-12))
            ties = int(np.sum(np.abs(diffs) <= 1e-12))
            losses = int(np.sum(diffs < -1e-12))
            paired_rows.append(
                {
                    "baseline": base_m,
                    "metric": col,
                    "mean_advantage": float(diffs.mean()),
                    "ci95_low": lo,
                    "ci95_high": hi,
                    "wins": wins,
                    "ties": ties,
                    "losses": losses,
                    "exact_sign_flip_p": exact_sign_flip_p(diffs),
                    "wilcoxon_p": wilcoxon_p(diffs),
                }
            )
    pd.DataFrame(paired_rows).to_csv(OUT_DIR / "benchmark_paired_tests.csv", index=False)

    # Ablation Word 12-seed stats + p-values
    w1 = pd.read_csv(PE_ROOT / "evidence/exp1/source_values.csv")
    w1["method_std"] = w1["method"].replace({"Full framework": "LLMBO-MO"})
    ab_metrics = [
        ("final_hv", True),
        ("full_budget_hv_auc", True),
        ("early10_hv_auc", True),
        ("igd_plus", False),
        ("voltage_rmse_mV", False),
        ("temperature_rmse_K", False),
        ("voltage_mae_mV", False),
        ("temperature_mae_K", False),
    ]
    ab_rows = []
    for col, higher_better in ab_metrics:
        piv = w1[w1["metric"] == col].pivot(index="seed", columns="method_std", values="value")
        for base_m in ["BO", "WarmStart + BO", "BO + Region"]:
            diffs = (piv["LLMBO-MO"] - piv[base_m]).to_numpy(float) if higher_better else (piv[base_m] - piv["LLMBO-MO"]).to_numpy(float)
            lo, hi = bootstrap_ci(diffs)
            ab_rows.append(
                {
                    "baseline": base_m,
                    "metric": col,
                    "llm_mean": float(piv["LLMBO-MO"].mean()),
                    "llm_sd": float(piv["LLMBO-MO"].std(ddof=1)),
                    "base_mean": float(piv[base_m].mean()),
                    "base_sd": float(piv[base_m].std(ddof=1)),
                    "mean_advantage": float(diffs.mean()),
                    "ci95_low": lo,
                    "ci95_high": hi,
                    "wins": int(np.sum(diffs > 1e-12)),
                    "ties": int(np.sum(np.abs(diffs) <= 1e-12)),
                    "losses": int(np.sum(diffs < -1e-12)),
                    "exact_sign_flip_p": exact_sign_flip_p(diffs),
                    "wilcoxon_p": wilcoxon_p(diffs),
                }
            )
    pd.DataFrame(ab_rows).to_csv(OUT_DIR / "ablation_paired_tests.csv", index=False)

    # Exp3 8-model min/max bounds & wall-clock summary
    p3 = WORKSPACE / "experiments/03_llm_comparison/analysis/formal-v1-final-20261122/per_seed_metrics.csv"
    df3 = pd.read_csv(p3)
    sub3 = df3[(df3["arm"] == "A11") & (df3["seed"].isin([446704, 211290, 713332]))]
    m3 = sub3.groupby("model")[
        [
            "initial_HV",
            "HV_AUC_rounds_0_10",
            "HV_at_198_DFN_calls",
            "IGD_plus",
            "representative_voltage_RMSE_mV",
            "representative_temperature_RMSE_K",
        ]
    ].mean()
    bounds_8 = {
        col: {
            "min": float(m3[col].min()),
            "min_model": str(m3[col].idxmin()),
            "max": float(m3[col].max()),
            "max_model": str(m3[col].idxmax()),
        }
        for col in m3.columns
    }
    cost_df = pd.read_csv(PE_ROOT / "evidence/exp3/selected_cost_summary.csv")
    cost_rows = pd.read_csv(PE_ROOT / "evidence/exp3/source_rows_A11.csv")
    cost_df["wall_clock_total_mean_s"] = (
        cost_rows.groupby("model")["wall_clock_compute_attributed_s"].mean().loc[cost_df["model"]].to_numpy()
    )
    cost_df.to_csv(OUT_DIR / "exp3_cost_summary.csv", index=False)
    (OUT_DIR / "exp3_8model_bounds.json").write_text(json.dumps(bounds_8, indent=2), encoding="utf-8")


def section_2_recovery_and_extrapolation():
    # Parameter recovery for all 6 optimizers
    pr = pd.read_csv(PE_ROOT / "evidence/reviewer_checks_20261206/parameter_recovery_per_run.csv")
    rec_rows = []
    for m in METHODS_6:
        for p in PARAMS:
            sub = pr[(pr["method"] == m) & (pr["parameter"] == p)].sort_values("seed")
            rec_rows.append(
                {
                    "method": m,
                    "parameter": p,
                    "n": len(sub),
                    "rel_err_pct_mean": float(sub["absolute_relative_error_pct"].mean()),
                    "rel_err_pct_sd": float(sub["absolute_relative_error_pct"].std(ddof=1)),
                    "log10_err_mean": float(sub["absolute_log10_error"].mean()),
                    "log10_err_sd": float(sub["absolute_log10_error"].std(ddof=1)),
                    "estimate_mean": float(sub["estimate"].mean()),
                    "estimate_sd": float(sub["estimate"].std(ddof=1)),
                }
            )
    pd.DataFrame(rec_rows).to_csv(OUT_DIR / "recovery_6methods_summary.csv", index=False)

    # Paired recovery p-values: LLMBO-MO vs each baseline
    rec_p = []
    for base_m in [m for m in METHODS_6 if m != "LLMBO-MO"]:
        for p in PARAMS:
            col = "absolute_log10_error" if p.startswith("D_s") else "absolute_relative_error_pct"
            a = pr[(pr["method"] == "LLMBO-MO") & (pr["parameter"] == p)].set_index("seed")[col].sort_index()
            b = pr[(pr["method"] == base_m) & (pr["parameter"] == p)].set_index("seed")[col].sort_index()
            diffs = (b - a).to_numpy(float)  # positive favors LLMBO-MO
            rec_p.append(
                {
                    "baseline": base_m,
                    "parameter": p,
                    "metric": col,
                    "llm_mean": float(a.mean()),
                    "base_mean": float(b.mean()),
                    "mean_reduction": float(diffs.mean()),
                    "wins": int(np.sum(diffs > 1e-12)),
                    "wilcoxon_p": wilcoxon_p(diffs),
                    "exact_sign_flip_p": exact_sign_flip_p(diffs),
                }
            )
    pd.DataFrame(rec_p).to_csv(OUT_DIR / "recovery_paired_tests.csv", index=False)

    # Out-of-sample extrapolation summary for all 6 optimizers
    bs = pd.read_csv(LP_ROOT / "data/by_seed.csv")
    ext_rows = []
    for scope in ["fit_0_60", "rate_0_60", "time_60_600", "rate_and_time_60_600", "rate_0_600"]:
        for m in METHODS_6:
            sub = bs[(bs["scope"] == scope) & (bs["method"] == m)]
            comp = sub[sub["complete"]]
            ext_rows.append(
                {
                    "scope": scope,
                    "method": m,
                    "n_total": len(sub),
                    "n_complete": int(sub["complete"].sum()),
                    "all12_rmse_mV_mean": float(sub["rmse_mV"].mean()),
                    "all12_rmse_mV_sd": float(sub["rmse_mV"].std(ddof=1)),
                    "all12_rmse_K_mean": float(sub["rmse_K"].mean()),
                    "all12_rmse_K_sd": float(sub["rmse_K"].std(ddof=1)),
                    "complete_rmse_mV_mean": float(comp["rmse_mV"].mean()) if len(comp) else float("nan"),
                    "complete_rmse_K_mean": float(comp["rmse_K"].mean()) if len(comp) else float("nan"),
                }
            )
    pd.DataFrame(ext_rows).to_csv(OUT_DIR / "extrapolation_6methods_summary.csv", index=False)


def section_3_pareto_fronts():
    # 1. Extract 4-arm Pareto fronts from ablation candidate_trajectories.csv (pooled across 12 paired runs)
    cand = pd.read_csv(LP_ROOT / "data/candidate_trajectories.csv")
    cand = cand[cand["valid"]].copy()
    cand["mV"] = cand["candidate_U_RMSE_V"] * 1000.0
    arm_map = {"A00": "BO", "A10": "WarmStart + BO", "A01": "BO + Region", "A11": "LLMBO-MO"}
    front_rows = []
    for arm, label in arm_map.items():
        pts = cand[cand["arm"] == arm][["mV", "candidate_T_RMSE_K"]].to_numpy(float)
        fr = pareto_front_2d(pts)
        for u, t in fr:
            front_rows.append({"group": "ablation_pooled_front", "method": label, "u_rmse_mV": float(u), "t_rmse_K": float(t)})

    # 2. Extract 6-optimizer pooled Pareto fronts from snapshot archives if available
    snapshot = WORKSPACE / "github_upload_20261205/experiment2-comparison-publish/experiments/experiment2-comparison/process/server-snapshot"
    preflight = json.loads((snapshot / "analysis/formal-preflight.json").read_text(encoding="utf-8-sig"))
    pools = {int(p["seed"]): p["records"] for p in preflight["initialization"]}
    seeds_12 = json.loads((WORKSPACE / "outputs/experiment2_comparison_20261122/source/selected_12_seeds.json").read_text(encoding="utf-8-sig"))["order"]

    # BO & LLMBO-MO pooled Pareto front on the exact 12 comparison seeds from analysis-final candidate_trajectories
    cand2 = pd.read_csv(WORKSPACE / "server_setup_20261118/formal_30seed_results_20261120/analysis-final-20261121/candidate_trajectories.csv")
    cand2 = cand2[cand2["seed"].isin(seeds_12) & cand2["valid"]].copy()
    cand2["mV"] = cand2["candidate_U_RMSE_V"] * 1000.0
    for arm, mname in [("A00", "BO"), ("A11", "LLMBO-MO")]:
        pts = cand2[cand2["arm"] == arm][["mV", "candidate_T_RMSE_K"]].to_numpy(float)
        fr = pareto_front_2d(pts)
        for u, t in fr:
            front_rows.append({"group": "optimizer_pooled_front", "method": mname, "u_rmse_mV": float(u), "t_rmse_K": float(t)})

    for mname in ["qLogEHVI", "JES-LB", "STAGE-BO", "MOBO-OSD"]:
        pts_list = []
        for s in seeds_12:
            for rec in pools[int(s)]:
                if rec.get("objectives") is not None:
                    pts_list.append([rec["objectives"][0] * 1000.0, rec["objectives"][1]])
            run_dir = snapshot / f"raw/formal-comparison/main-panel-20261121/{mname}/s{s}"
            for p_file in sorted(run_dir.glob("eval-*.json")):
                rec = json.loads(p_file.read_text(encoding="utf-8-sig"))
                if rec.get("objectives") is not None:
                    pts_list.append([rec["objectives"][0] * 1000.0, rec["objectives"][1]])
        fr = pareto_front_2d(np.asarray(pts_list, dtype=float))
        for u, t in fr:
            front_rows.append({"group": "optimizer_pooled_front", "method": mname, "u_rmse_mV": float(u), "t_rmse_K": float(t)})

    # Also save the 72 representative objective points (12 seeds x 6 methods)
    sel = pd.read_csv(PE_ROOT / "evidence/reviewer_checks_20261206/selected_parameter_vectors.csv")
    for _, r in sel.iterrows():
        front_rows.append({"group": "representative_points", "method": r["method"], "u_rmse_mV": float(r["voltage_rmse_mV"]), "t_rmse_K": float(r["temperature_rmse_K"])})

    pd.DataFrame(front_rows).to_csv(OUT_DIR / "pareto_fronts_and_reps.csv", index=False)


def section_4_pybamm_diagnostics():
    # A. Thermal sensitivity: T0 = 300.15 K (offset) vs T0 = 298.15 K (isothermal, T_amb=298.15 K)
    sens_rows = []
    for regime, (t0, tamb) in [("offset_300p15", (300.15, 298.15)), ("isothermal_298p15", (298.15, 298.15))]:
        for rate_val in (0.5, 1.0, 2.0):
            for param in ("C_th", "G_th"):
                p_lo = dict(REF_PARAMS); p_lo[param] *= 0.99
                p_hi = dict(REF_PARAMS); p_hi[param] *= 1.01
                r_lo = run_pybamm_rate(p_lo, rate_val, t_end=600.0, dt_out=1.0, t0=t0, tamb=tamb)
                r_hi = run_pybamm_rate(p_hi, rate_val, t_end=600.0, dt_out=1.0, t0=t0, tamb=tamb)
                assert r_lo["completed"] and r_hi["completed"]
                t = r_lo["time_s"]
                diff = (r_hi["temperature_K"] - r_lo["temperature_K"]) / 0.02
                grid_10s = (np.arange(len(t)) % 10 == 0)
                rms_60_10s = float(np.sqrt(np.mean(diff[(t <= 60.0) & grid_10s] ** 2)))
                rms_60_1s = float(np.sqrt(np.mean(diff[t <= 60.0] ** 2)))
                rms_600_10s = float(np.sqrt(np.mean(diff[grid_10s] ** 2)))
                rms_600_post = float(np.sqrt(np.mean(diff[(t > 60.0) & grid_10s] ** 2)))
                sens_rows.append(
                    {
                        "regime": regime,
                        "rate": rate_val,
                        "parameter": param,
                        "sens_0_60_10s_K": rms_60_10s,
                        "sens_0_60_1s_K": rms_60_1s,
                        "sens_0_600_10s_K": rms_600_10s,
                        "sens_60_600_10s_K": rms_600_post,
                        "deltaT_0_60_K": float(r_hi["temperature_K"][60] - r_hi["temperature_K"][0] + r_lo["temperature_K"][60] - r_lo["temperature_K"][0]) / 2.0,
                        "deltaT_0_600_K": float(r_hi["temperature_K"][600] - r_hi["temperature_K"][0] + r_lo["temperature_K"][600] - r_lo["temperature_K"][0]) / 2.0,
                    }
                )
    pd.DataFrame(sens_rows).to_csv(OUT_DIR / "thermal_sensitivity_isothermal_vs_offset.csv", index=False)

    # B. Mesh-mismatch & sensor noise evaluation using PyBaMM 25.10.2
    cal_rates = (0.5, 1.0, 2.0)
    ref_n8 = {r: run_pybamm_rate(REF_PARAMS, r, t_end=600.0, dt_out=1.0, npts=8, tol=1e-6) for r in (0.5, 1.0, 1.5, 2.0)}
    ref_n32 = {r: run_pybamm_rate(REF_PARAMS, r, t_end=600.0, dt_out=1.0, npts=32, tol=1e-8) for r in (0.5, 1.0, 1.5, 2.0)}

    # Discretization discrepancy N=8 vs N=32
    mesh_diff = {}
    for w_end, label in [(60, "0_60"), (600, "0_600")]:
        idx = np.arange(0, w_end + 1, 10)
        u_diffs, t_diffs = [], []
        for r in cal_rates:
            u_diffs.append(float(np.sqrt(np.mean((ref_n8[r]["voltage_V"][idx] - ref_n32[r]["voltage_V"][idx]) ** 2)) * 1000.0))
            t_diffs.append(float(np.sqrt(np.mean((ref_n8[r]["temperature_K"][idx] - ref_n32[r]["temperature_K"][idx]) ** 2))))
        u_15 = float(np.sqrt(np.mean((ref_n8[1.5]["voltage_V"][idx] - ref_n32[1.5]["voltage_V"][idx]) ** 2)) * 1000.0)
        t_15 = float(np.sqrt(np.mean((ref_n8[1.5]["temperature_K"][idx] - ref_n32[1.5]["temperature_K"][idx]) ** 2)))
        mesh_diff[label] = {
            "cal_mean_u_rmse_mV": float(np.mean(u_diffs)),
            "cal_mean_t_rmse_K": float(np.mean(t_diffs)),
            "rate15_u_rmse_mV": u_15,
            "rate15_t_rmse_K": t_15,
        }
    (OUT_DIR / "mesh_discrepancy_N8_vs_N32.json").write_text(json.dumps(mesh_diff, indent=2), encoding="utf-8")

    # Re-evaluate all 12 BO & 12 LLMBO-MO runs against N=8, N=32 (fine mesh), and noisy obs
    sel = pd.read_csv(PE_ROOT / "evidence/reviewer_checks_20261206/selected_parameter_vectors.csv")
    rng = np.random.default_rng(20261213)
    idx_60 = np.arange(0, 61, 10)
    n_mc = 500
    noise_u_2mV = rng.normal(0.0, 0.002, size=(n_mc, 3, len(idx_60)))
    noise_t_005 = rng.normal(0.0, 0.05, size=(n_mc, 3, len(idx_60)))
    noise_t_010 = rng.normal(0.0, 0.10, size=(n_mc, 3, len(idx_60)))

    robust_rows = []
    for method in ("BO", "LLMBO-MO"):
        sub = sel[sel["method"] == method].sort_values("seed")
        for _, row in sub.iterrows():
            p = {k: float(row[k]) for k in PARAMS}
            sims = {r: run_pybamm_rate(p, r, t_end=60.0, dt_out=10.0, npts=8, tol=1e-6) for r in cal_rates}
            sim15 = run_pybamm_rate(p, 1.5, t_end=600.0, dt_out=10.0, npts=8, tol=1e-6)
            assert all(s["completed"] for s in sims.values()) and sim15["completed"]

            pred_u = np.array([sims[r]["voltage_V"] for r in cal_rates])  # (3, 7)
            pred_t = np.array([sims[r]["temperature_K"] for r in cal_rates])
            obs8_u = np.array([ref_n8[r]["voltage_V"][idx_60] for r in cal_rates])
            obs8_t = np.array([ref_n8[r]["temperature_K"][idx_60] for r in cal_rates])
            obs32_u = np.array([ref_n32[r]["voltage_V"][idx_60] for r in cal_rates])
            obs32_t = np.array([ref_n32[r]["temperature_K"][idx_60] for r in cal_rates])

            u8 = float(np.mean(np.sqrt(np.mean((pred_u - obs8_u) ** 2, axis=1))) * 1000.0)
            t8 = float(np.mean(np.sqrt(np.mean((pred_t - obs8_t) ** 2, axis=1))))
            u32 = float(np.mean(np.sqrt(np.mean((pred_u - obs32_u) ** 2, axis=1))) * 1000.0)
            t32 = float(np.mean(np.sqrt(np.mean((pred_t - obs32_t) ** 2, axis=1))))

            # Evaluate N=8 identified vector directly against fine-mesh truth (N=32) at 1.5C
            idx_15_60 = np.arange(0, 7)
            idx_15_post = np.arange(7, 61)
            u15_fine_60 = float(np.sqrt(np.mean((sim15["voltage_V"][idx_15_60] - ref_n32[1.5]["voltage_V"][idx_60]) ** 2)) * 1000.0)
            t15_fine_60 = float(np.sqrt(np.mean((sim15["temperature_K"][idx_15_60] - ref_n32[1.5]["temperature_K"][idx_60]) ** 2)))
            u15_fine_post = float(np.sqrt(np.mean((sim15["voltage_V"][idx_15_post] - ref_n32[1.5]["voltage_V"][np.arange(70, 601, 10)]) ** 2)) * 1000.0)
            t15_fine_post = float(np.sqrt(np.mean((sim15["temperature_K"][idx_15_post] - ref_n32[1.5]["temperature_K"][np.arange(70, 601, 10)]) ** 2)))

            # Monte Carlo noisy observations (same noisy targets across BO and LLMBO-MO)
            res_u_mc = pred_u[None, :, :] - (obs8_u[None, :, :] + noise_u_2mV)
            u_mc_mean = float(np.mean(np.sqrt(np.mean(res_u_mc ** 2, axis=2)).mean(axis=1)) * 1000.0)
            res_t_005 = pred_t[None, :, :] - (obs8_t[None, :, :] + noise_t_005)
            t_005_mean = float(np.mean(np.sqrt(np.mean(res_t_005 ** 2, axis=2)).mean(axis=1)))
            res_t_010 = pred_t[None, :, :] - (obs8_t[None, :, :] + noise_t_010)
            t_010_mean = float(np.mean(np.sqrt(np.mean(res_t_010 ** 2, axis=2)).mean(axis=1)))

            robust_rows.append(
                {
                    "method": method,
                    "seed": int(row["seed"]),
                    "u_rmse_N8_mV": u8,
                    "t_rmse_N8_K": t8,
                    "u_rmse_N32_mV": u32,
                    "t_rmse_N32_K": t32,
                    "rate15_u_vs_N32_0_60_mV": u15_fine_60,
                    "rate15_t_vs_N32_0_60_K": t15_fine_60,
                    "rate15_u_vs_N32_60_600_mV": u15_fine_post,
                    "rate15_t_vs_N32_60_600_K": t15_fine_post,
                    "u_rmse_noise2mV_mV": u_mc_mean,
                    "t_rmse_noise005K_K": t_005_mean,
                    "t_rmse_noise010K_K": t_010_mean,
                }
            )
    rob_df = pd.DataFrame(robust_rows)
    rob_df.to_csv(OUT_DIR / "fine_mesh_and_noise_per_seed.csv", index=False)

    # C. Local Fisher / Jacobian identifiability conditioning at z_ref in [0,1]^6
    z_ref = params_to_z(REF_PARAMS)
    h_fd = 1e-3
    jac_60, jac_600 = [], []
    idx60 = np.arange(0, 61, 10)
    idx600 = np.arange(0, 601, 10)
    for j in range(6):
        zp = z_ref.copy(); zp[j] += h_fd
        zm = z_ref.copy(); zm[j] -= h_fd
        pp, pm = z_to_params(zp), z_to_params(zm)
        col60, col600 = [], []
        for r in cal_rates:
            sp = run_pybamm_rate(pp, r, t_end=600.0, dt_out=10.0)
            sm = run_pybamm_rate(pm, r, t_end=600.0, dt_out=10.0)
            assert sp["completed"] and sm["completed"]
            du = (sp["voltage_V"] - sm["voltage_V"]) / (2.0 * h_fd) / 0.1
            dt = (sp["temperature_K"] - sm["temperature_K"]) / (2.0 * h_fd) / 1.0
            # 10s grid indices: row 0..6 is 0..60s, 0..60 is 0..600s
            col60.extend(du[:7]); col60.extend(dt[:7])
            col600.extend(du); col600.extend(dt)
        jac_60.append(col60)
        jac_600.append(col600)
    J60 = np.column_stack(jac_60)
    J600 = np.column_stack(jac_600)
    _, s60, _ = np.linalg.svd(J60, full_matrices=False)
    _, s600, _ = np.linalg.svd(J600, full_matrices=False)
    # Physical noise Jacobian rows scaled by sigma_u=0.002 V, sigma_T=0.05 K
    w60, w600 = [], []
    for r in cal_rates:
        w60.extend([1.0 / 0.002] * 7); w60.extend([1.0 / 0.05] * 7)
        w600.extend([1.0 / 0.002] * 61); w600.extend([1.0 / 0.05] * 61)
    # Unscale back from 0.1V / 1.0K to raw V / K, then weight by 1/sigma
    unscale60 = np.tile(np.r_[np.full(7, 0.1), np.full(7, 1.0)], 3)
    unscale600 = np.tile(np.r_[np.full(61, 0.1), np.full(61, 1.0)], 3)
    J60_n = (J60 * unscale60[:, None]) * np.asarray(w60)[:, None]
    J600_n = (J600 * unscale600[:, None]) * np.asarray(w600)[:, None]
    cov60 = np.linalg.inv(J60_n.T @ J60_n)
    cov600 = np.linalg.inv(J600_n.T @ J600_n)
    fisher_summary = {
        "singular_values_0_60": [float(x) for x in s60],
        "singular_values_0_600": [float(x) for x in s600],
        "condition_number_0_60": float(s60[0] / s60[-1]),
        "condition_number_0_600": float(s600[0] / s600[-1]),
        "crlb_sd_z_0_60_noise_2mV_50mK": {PARAMS[i]: float(math.sqrt(cov60[i, i])) for i in range(6)},
        "crlb_sd_z_0_600_noise_2mV_50mK": {PARAMS[i]: float(math.sqrt(cov600[i, i])) for i in range(6)},
        "col_norms_0_60": {PARAMS[i]: float(np.linalg.norm(J60[:, i])) for i in range(6)},
        "col_norms_0_600": {PARAMS[i]: float(np.linalg.norm(J600[:, i])) for i in range(6)},
    }
    (OUT_DIR / "fisher_identifiability.json").write_text(json.dumps(fisher_summary, indent=2), encoding="utf-8")

    # D. Select neutral paired seed (same rule as thermal_records.py) + 1 failure case (e.g., MOBO-OSD/JES-LB cutoff)
    bs = pd.read_csv(LP_ROOT / "data/by_seed.csv")
    long_T = bs[(bs["scope"] == "time_60_600") & (bs["method"].isin(["BO", "LLMBO-MO"]))].pivot(
        index="seed", columns="method", values="rmse_K"
    )
    rep_seed = int(long_T.sub(long_T.mean()).pow(2).sum(axis=1).idxmin())
    fail_seeds = bs[(bs["scope"] == "time_60_600") & (~bs["complete"])][["method", "seed", "rmse_mV", "rmse_K"]]
    fail_seeds.to_csv(OUT_DIR / "early_cutoff_seeds_detail.csv", index=False)

    # Generate 1s trajectories for Truth + all 6 methods on rep_seed AND on the seed with common failure (pick first shared incomplete seed across baselines if any)
    traj_rows = []
    # Check which seed failed in both MOBO-OSD and JES-LB
    incomplete_counts = fail_seeds.groupby("seed")["method"].count().sort_values(ascending=False)
    illust_fail_seed = int(incomplete_counts.index[0]) if len(incomplete_counts) else rep_seed
    chosen_seeds = sorted({rep_seed, illust_fail_seed})

    for r in (0.5, 1.0, 1.5, 2.0):
        sim_ref = run_pybamm_rate(REF_PARAMS, r, t_end=600.0, dt_out=1.0)
        for t_s, u_v, temp_k in zip(sim_ref["time_s"], sim_ref["voltage_V"], sim_ref["temperature_K"]):
            traj_rows.append(
                {
                    "seed": 0,
                    "method": "Reference",
                    "rate": r,
                    "time_s": float(t_s),
                    "voltage_V": float(u_v),
                    "temperature_K": float(temp_k),
                    "completed": True,
                    "termination": sim_ref["termination"],
                }
            )
    for seed_val in chosen_seeds:
        for m in METHODS_6:
            row = sel[(sel["method"] == m) & (sel["seed"] == seed_val)].iloc[0]
            p = {k: float(row[k]) for k in PARAMS}
            for r in (0.5, 1.0, 1.5, 2.0):
                sim_m = run_pybamm_rate(p, r, t_end=600.0, dt_out=1.0)
                if sim_m["ok"]:
                    for t_s, u_v, temp_k in zip(sim_m["time_s"], sim_m["voltage_V"], sim_m["temperature_K"]):
                        traj_rows.append(
                            {
                                "seed": seed_val,
                                "method": m,
                                "rate": r,
                                "time_s": float(t_s),
                                "voltage_V": float(u_v),
                                "temperature_K": float(temp_k),
                                "completed": sim_m["completed"],
                                "termination": sim_m["termination"],
                            }
                        )
    pd.DataFrame(traj_rows).to_csv(OUT_DIR / "representative_trajectories_1s.csv", index=False)

    meta = {
        "rep_seed_nearest_to_mean": rep_seed,
        "illust_fail_seed": illust_fail_seed,
        "chosen_seeds": chosen_seeds,
    }
    (OUT_DIR / "diagnostic_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")


if __name__ == "__main__":
    print("1/4 Computing benchmark & ablation statistics...")
    section_1_benchmark_and_stats()
    print("2/4 Computing 6-optimizer recovery & extrapolation tables...")
    section_2_recovery_and_extrapolation()
    print("3/4 Extracting pooled Pareto fronts & representative points...")
    section_3_pareto_fronts()
    print("4/4 Running real PyBaMM 25.10.2 DFN forward & Fisher diagnostics...")
    section_4_pybamm_diagnostics()
    print("DONE! Outputs written to:", OUT_DIR)
