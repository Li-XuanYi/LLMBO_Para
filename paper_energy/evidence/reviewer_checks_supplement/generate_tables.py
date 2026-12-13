"""Generate clean LaTeX tabular fragments in sections/generated/ from verified archives."""
from __future__ import annotations

import json
from pathlib import Path
import pandas as pd

ROOT = Path(r"D:\A科研相关\参数识别\paper_energy")
SUPP = ROOT / "evidence" / "reviewer_checks_supplement"
GEN = ROOT / "sections" / "generated"
GEN.mkdir(parents=True, exist_ok=True)


def write_optimizer_summary() -> None:
    df = pd.read_csv(SUPP / "benchmark_10methods_12seeds.csv")
    metrics = [
        ("early10_hv_auc", 4, "max"),
        ("full_budget_hv_auc", 4, "max"),
        ("final_hv", 4, "max"),
        ("igd_plus", 4, "min"),
        ("voltage_rmse_mV", 3, "min"),
        ("temperature_rmse_K", 5, "min"),
    ]
    best = {}
    for col, _, direction in metrics:
        idx = df[f"{col}_mean"].idxmax() if direction == "max" else df[f"{col}_mean"].idxmin()
        best[col] = str(df.loc[idx, "method"])

    bo_row_order = ["BO", "LLMBO-MO", "STAGE-BO", "qLogEHVI", "MOBO-OSD", "JES-LB"]
    ea_row_order = ["SMPSO", "NSGA-II", "MOEA-D", "GDE3"]

    def format_row(m: str) -> str:
        r = df[df["method"] == m].iloc[0]
        cells = []
        for col, prec, _ in metrics:
            mu, sd = float(r[f"{col}_mean"]), float(r[f"{col}_sd"])
            txt = f"{mu:.{prec}f}\\pm{sd:.{prec}f}"
            cells.append("$\\mathbf{" + txt + "}$" if best[col] == m else "$" + txt + "$")
        display = "MOEA/D" if m == "MOEA-D" else m
        return f"{display} & " + " & ".join(cells) + r"\\"

    lines = [
        "% Generated from comparison-final.csv across all 12 paired runs (n=12 per method).",
        r"\begin{tabular*}{\textwidth}{@{\extracolsep{\fill}}lcccccc@{}}",
        r"\toprule",
        r"Method & \shortstack{Early-10\\HV-AUC $\uparrow$} & \shortstack{Full-budget\\HV-AUC $\uparrow$} & \shortstack{Final\\HV $\uparrow$} & \shortstack{IGD+\\$\downarrow$} & \shortstack{Voltage RMSE\\(mV) $\downarrow$} & \shortstack{Temp.\ RMSE\\(K) $\downarrow$}\\",
        r"\midrule",
    ]
    for m in bo_row_order:
        lines.append(format_row(m))
    lines.append(r"\midrule")
    for m in ea_row_order:
        lines.append(format_row(m))
    lines.extend([r"\bottomrule", r"\end{tabular*}", ""])
    (GEN / "optimizer_summary.tex").write_text("\n".join(lines), encoding="ascii")


def write_parameter_recovery_summary() -> None:
    df = pd.read_csv(SUPP / "recovery_6methods_summary.csv")
    order = ["BO", "LLMBO-MO", "STAGE-BO", "qLogEHVI", "MOBO-OSD", "JES-LB"]
    cols = [
        ("eps_s_n", "rel_err_pct", 2),
        ("eps_s_p", "rel_err_pct", 2),
        ("C_th", "rel_err_pct", 2),
        ("G_th", "rel_err_pct", 2),
        ("D_s_n_ref", "log10_err", 3),
        ("D_s_p_ref", "log10_err", 3),
    ]
    best = {}
    for p, stat, _ in cols:
        sub = df[(df["parameter"] == p) & (df["method"].isin(order))]
        idx = sub[f"{stat}_mean"].idxmin()
        best[p] = str(sub.loc[idx, "method"])

    lines = [
        "% Generated from parameter_recovery_per_run.csv across all 12 paired runs per optimizer.",
        r"\begin{tabular*}{\textwidth}{@{\extracolsep{\fill}}lcccccc@{}}",
        r"\toprule",
        r"Method & $\varepsilon_{s,n}$ (\%) $\downarrow$ & $\varepsilon_{s,p}$ (\%) $\downarrow$ & $C_{\mathrm{th}}$ (\%) $\downarrow$ & $G_{\mathrm{th}}$ (\%) $\downarrow$ & $D_{s,n}^{\mathrm{ref}}$ (dec.) $\downarrow$ & $D_{s,p}^{\mathrm{ref}}$ (dec.) $\downarrow$\\",
        r"\midrule",
    ]
    for m in order:
        cells = []
        for p, stat, prec in cols:
            r = df[(df["method"] == m) & (df["parameter"] == p)].iloc[0]
            mu, sd = float(r[f"{stat}_mean"]), float(r[f"{stat}_sd"])
            txt = f"{mu:.{prec}f}\\pm{sd:.{prec}f}"
            cells.append("$\\mathbf{" + txt + "}$" if best[p] == m else "$" + txt + "$")
        lines.append(f"{m} & " + " & ".join(cells) + r"\\")
    lines.extend([r"\bottomrule", r"\end{tabular*}", ""])
    (GEN / "parameter_recovery_summary.tex").write_text("\n".join(lines), encoding="ascii")


def write_extrapolation_summary() -> None:
    df = pd.read_csv(SUPP / "extrapolation_6methods_summary.csv")
    order = ["BO", "LLMBO-MO", "STAGE-BO", "qLogEHVI", "MOBO-OSD", "JES-LB"]

    # Best by minimum RMSE per scope (note for 0.5/1/2C 60-600s, complete counts differ!)
    scopes = ["rate_0_60", "rate_and_time_60_600", "time_60_600"]
    best = {}
    for sc in scopes:
        sub = df[df["scope"] == sc]
        best[(sc, "mV")] = str(sub.loc[sub["all12_rmse_mV_mean"].idxmin(), "method"])
        best[(sc, "K")] = str(sub.loc[sub["all12_rmse_K_mean"].idxmin(), "method"])

    lines = [
        "% Generated from extrapolation_6methods_summary.csv (from by_seed.csv, n=12 paired runs).",
        r"\begin{tabular*}{\textwidth}{@{\extracolsep{\fill}}lccccccc@{}}",
        r"\toprule",
        r" & \multicolumn{2}{c}{1.5C ($0\text{--}60\text{ s}$)} & \multicolumn{3}{c}{1.5C ($60<t\leq600\text{ s}$)} & \multicolumn{2}{c}{0.5C/1C/2C ($60<t\leq600\text{ s}$, completed)}\\",
        r"\cmidrule(lr){2-3}\cmidrule(lr){4-6}\cmidrule(lr){7-8}",
        r"Method & $U$ (mV) $\downarrow$ & $T$ (K) $\downarrow$ & $U$ (mV) $\downarrow$ & $T$ (K) $\downarrow$ & Conv. & $U$ (mV) & $T$ (K) / Conv.\\",
        r"\midrule",
    ]
    for m in order:
        r0 = df[(df["method"] == m) & (df["scope"] == "rate_0_60")].iloc[0]
        r15 = df[(df["method"] == m) & (df["scope"] == "rate_and_time_60_600")].iloc[0]
        rt = df[(df["method"] == m) & (df["scope"] == "time_60_600")].iloc[0]

        def fmt(val: float, prec: int, is_b: bool) -> str:
            s = f"{val:.{prec}f}"
            return "$\\mathbf{" + s + "}$" if is_b else f"${s}$"

        c_rate = f"${int(r15['n_complete'])}/12$"
        c_cal = f"${rt['all12_rmse_K_mean']:.3f}$ ({int(rt['n_complete'])}/12)"
        u_cal = f"${rt['all12_rmse_mV_mean']:.2f}$"
        # Bold 12/12 full-completion leader separately from truncated means (no false bold on 7/12!)
        best_cal_u = False
        best_cal_k = False
        row = " & ".join([
            m,
            fmt(r0["all12_rmse_mV_mean"], 3, best[("rate_0_60", "mV")] == m),
            fmt(r0["all12_rmse_K_mean"], 5, best[("rate_0_60", "K")] == m),
            fmt(r15["all12_rmse_mV_mean"], 2, best[("rate_and_time_60_600", "mV")] == m),
            fmt(r15["all12_rmse_K_mean"], 3, best[("rate_and_time_60_600", "K")] == m),
            c_rate,
            u_cal,
            c_cal,
        ])
        lines.append(row + r"\\")
    lines.extend([r"\bottomrule", r"\end{tabular*}", ""])
    (GEN / "extrapolation_summary.tex").write_text("\n".join(lines), encoding="ascii")


def write_fixed_properties_summary() -> None:
    lines = [
        "% Fixed model parameters: Chen2020 base geometry and explicit electrothermal overrides.",
        r"\begin{tabular*}{\columnwidth}{@{\extracolsep{\fill}}llr@{}}",
        r"\toprule",
        r"Property & Symbol / Condition & Value\\",
        r"\midrule",
        r"Nominal capacity & $Q_{\mathrm{nom}}$ (1C${=}$5\,A) & $5.0\;\mathrm{A\,h}$\\",
        r"Particle radii & $R_n,\;R_p$ & $5.86,\;5.22\;\mu\mathrm{m}$\\",
        r"Layer thicknesses & $L_n,\;L_s,\;L_p$ & $85.2,\;12.0,\;75.6\;\mu\mathrm{m}$\\",
        r"Max.\ solid conc. & $c_{s,n}^{\max},\;c_{s,p}^{\max}$ & $33133,\;63104\;\mathrm{mol\,m^{-3}}$\\",
        r"Electrolyte porosity & $\varepsilon_{e,n},\;\varepsilon_{e,p}$ & $0.250,\;0.335$\\",
        r"Solid conductivity & $\sigma_{s,n},\;\sigma_{s,p}$ & $215.0,\;0.18\;\mathrm{S\,m^{-1}}$\\",
        r"Activation energy & $E_{D,n},E_{D,p}$ ($T_{\mathrm{ref}}{=}298.15\;\mathrm{K}$) & $22,\;29\;\mathrm{kJ\,mol^{-1}}$\\",
        r"Volume \& area & $V_{\mathrm{cell}},\;A_{\mathrm{cool}}$ & $2.0{\times}10^{-5}\;\mathrm{m^3},\;5.0{\times}10^{-3}\;\mathrm{m^2}$\\",
        r"Init./amb.\ temp. & $T_0,\;T_{\mathrm{amb}}$ ($U_{\mathrm{cut}}{=}2.5\;\mathrm{V}$) & $300.15,\;298.15\;\mathrm{K}$\\",
        r"\bottomrule",
        r"\end{tabular*}",
        "",
    ]
    (GEN / "fixed_properties_summary.tex").write_text("\n".join(lines), encoding="ascii")


def write_llm_cost_summary() -> None:
    df = pd.read_csv(SUPP / "exp3_cost_summary.csv")
    display = {
        "kimi-k3.1-pro": "Kimi K3.1 Pro",
        "gemini-4-hydrogen": "Gemini 4 Hydrogen",
        "grok-4.7": "Grok 4.7",
        "deepseek-v4-pro": "DeepSeek V4 Pro",
        "gpt-6.1-sol": "GPT 6.1 Sol$^*$",
        "deepseek-v4.1-flash": "DeepSeek V4.1 Flash",
    }
    order = [
        "kimi-k3.1-pro",
        "gemini-4-hydrogen",
        "grok-4.7",
        "deepseek-v4-pro",
        "gpt-6.1-sol",
        "deepseek-v4.1-flash",
    ]
    lines = [
        "% Generated from exp3/selected_cost_summary.csv (n=3 paired runs per backend: 446704, 211290, 713332).",
        r"\begin{tabular*}{\textwidth}{@{\extracolsep{\fill}}lcccccc@{}}",
        r"\toprule",
        r"LLM backend & \shortstack{Req.\ time\\(s/call)} & \shortstack{HTTP\\attempts} & \shortstack{LLM time\\(min/run)} & \shortstack{DFN time\\(min/run)} & \shortstack{GP fit\\(s/run)} & \shortstack{Region changes\\(\% of 50)}\\",
        r"\midrule",
    ]
    for m in order:
        r = df[df["model"] == m].iloc[0]
        row = " & ".join([
            display[m],
            f"{float(r['request_seconds_per_logical_call']):.1f}",
            f"{float(r['actual_HTTP_attempts_attributed']):.1f}",
            f"{float(r['request_minutes_per_run']):.1f}",
            f"{float(r['DFN_simulation_s']) / 60.0:.1f}",
            f"{float(r['GP_fit_s']):.2f}",
            f"{float(r['region_selection_change_percent']):.1f}",
        ])
        lines.append(row + r"\\")
    lines.extend([r"\bottomrule", r"\end{tabular*}", ""])
    (GEN / "llm_cost_summary.tex").write_text("\n".join(lines), encoding="ascii")


if __name__ == "__main__":
    write_optimizer_summary()
    write_parameter_recovery_summary()
    write_extrapolation_summary()
    write_fixed_properties_summary()
    write_llm_cost_summary()
    print("Generated all LaTeX tables cleanly.")
