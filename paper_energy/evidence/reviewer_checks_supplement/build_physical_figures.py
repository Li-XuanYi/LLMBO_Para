"""Build two new physical evidence figures from archived results & verified PyBaMM DFN runs:
1. figures/pareto_and_trajectories.{pdf,svg,png}
2. figures/recovery_and_sensitivity.{pdf,svg,png}
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from mpl_toolkits.axes_grid1.inset_locator import inset_axes

ROOT = Path(r"D:\A科研相关\参数识别\paper_energy")
SUPP = ROOT / "evidence" / "reviewer_checks_supplement"
FIG_DIR = ROOT / "figures"

OPTIMIZER_STYLE = [
    ("LLMBO-MO", "#0072B2", "-", 1.9, "o"),
    ("STAGE-BO", "#AA4499", "-.", 1.25, "s"),
    ("qLogEHVI", "#E69F00", "--", 1.25, "^"),
    ("MOBO-OSD", "#009E73", "--", 1.25, "D"),
    ("JES-LB", "#8C6D31", ":", 1.3, "v"),
    ("BO", "#4D4D4D", "-", 1.35, "X"),
]

ABLATION_STYLE = [
    ("BO", "#4D4D4D", "-", 1.35),
    ("WarmStart + BO", "#56B4E9", "--", 1.35),
    ("BO + Region", "#E69F00", "-.", 1.35),
    ("LLMBO-MO", "#0072B2", "-", 2.0),
]


def set_style() -> None:
    plt.rcdefaults()
    plt.rcParams.update({
        "font.family": "serif",
        "font.serif": ["Times New Roman", "STIXGeneral", "DejaVu Serif"],
        "font.size": 8,
        "axes.labelsize": 8,
        "axes.titlesize": 8.2,
        "xtick.labelsize": 7,
        "ytick.labelsize": 7,
        "legend.fontsize": 6.4,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "svg.fonttype": "none",
    })


def save_figure(fig: plt.Figure, stem: str) -> None:
    p = FIG_DIR / stem
    fig.savefig(p.with_suffix(".pdf"), metadata={"CreationDate": None}, bbox_inches="tight", pad_inches=0.06, facecolor="white")
    fig.savefig(p.with_suffix(".svg"), metadata={"Date": None}, bbox_inches="tight", pad_inches=0.06, facecolor="white")
    fig.savefig(p.with_suffix(".png"), dpi=400, bbox_inches="tight", pad_inches=0.06, facecolor="white")
    plt.close(fig)


def style_ax(ax: plt.Axes) -> None:
    ax.grid(True, color="#E6E9EC", linewidth=0.5, linestyle=(0, (2, 2)))
    ax.set_axisbelow(True)
    ax.tick_params(length=2.2, width=0.65, pad=2)
    for sp in ax.spines.values():
        sp.set_color("#5E6368")
        sp.set_linewidth(0.65)


def build_pareto_and_trajectories() -> None:
    pf = pd.read_csv(SUPP / "pareto_fronts_and_reps.csv")
    tr = pd.read_csv(SUPP / "representative_trajectories_1s.csv")
    ref = tr[tr["seed"] == 0].copy()

    fig, axes = plt.subplots(2, 2, figsize=(7.35, 5.15))
    fig.subplots_adjust(left=0.08, right=0.985, top=0.93, bottom=0.11, wspace=0.25, hspace=0.33)
    ax_pf, ax_cut, ax_du, ax_dt = axes.flat

    # Panel (a): Pooled empirical Pareto fronts across 12 paired runs (ablation arms) + 12 reps
    fronts = pf[pf["group"] == "ablation_pooled_front"]
    reps = pf[pf["group"] == "representative_points"]
    for name, color, ls, lw in ABLATION_STYLE:
        sub = fronts[fronts["method"] == name].sort_values("u_rmse_mV")
        x = sub["u_rmse_mV"].to_numpy(float)
        y = sub["t_rmse_K"].to_numpy(float) * 1000.0  # mK
        ax_pf.step(x, y, where="post", color=color, linestyle=ls, linewidth=lw, label=f"{name} front", zorder=4 if name == "LLMBO-MO" else 3)
        ax_pf.scatter(x, y, s=16 if name == "LLMBO-MO" else 11, color=color, edgecolors="white", linewidths=0.35, zorder=5 if name == "LLMBO-MO" else 3)
    for name, color, marker in [("BO", "#4D4D4D", "x"), ("LLMBO-MO", "#0072B2", "o")]:
        rsub = reps[reps["method"] == name]
        ax_pf.scatter(
            rsub["u_rmse_mV"], rsub["t_rmse_K"] * 1000.0,
            s=14, marker=marker, color=color, alpha=0.45, linewidths=0.7,
            label=f"{name} 12-run reps", zorder=2,
        )
    ax_pf.set_xlim(0.2, 6.9)
    ax_pf.set_ylim(0.0, 74.0)
    ax_pf.set_xlabel("Voltage RMSE, $F_U$ (mV)")
    ax_pf.set_ylabel("Temperature RMSE, $F_T$ (mK)")
    ax_pf.set_title("(a) Pooled empirical Pareto fronts (12 runs)", loc="left", pad=4, fontweight="bold")
    style_ax(ax_pf)
    ax_pf.legend(loc="upper right", frameon=True, facecolor="white", edgecolor="#E0E4E8", fontsize=5.8, handlelength=1.5, borderpad=0.35)

    # Panel (b): 2.0C Voltage trajectory & premature cutoff instability (Seed 192583)
    ref_2c = ref[ref["rate"] == 2.0].sort_values("time_s")
    ax_cut.axvspan(0, 60, color="#EEF5FA", alpha=0.8, zorder=0)
    ax_cut.axvline(60, color="#6B7280", linestyle=":", linewidth=0.9, zorder=1)
    ax_cut.axhline(2.5, color="#B91C1C", linestyle="--", linewidth=0.8, alpha=0.75, zorder=1)
    ax_cut.plot(ref_2c["time_s"], ref_2c["voltage_V"], color="#111827", linewidth=2.0, label="Reference (DFN)", zorder=5)
    s192 = tr[(tr["seed"] == 192583) & (tr["rate"] == 2.0)]
    for name, color, ls, lw, _ in OPTIMIZER_STYLE:
        sub = s192[s192["method"] == name].sort_values("time_s")
        ax_cut.plot(sub["time_s"], sub["voltage_V"], color=color, linestyle=ls, linewidth=lw, label=name, alpha=0.92, zorder=6 if name == "LLMBO-MO" else 4)
        if not bool(sub["completed"].iloc[0]):
            t_fail = float(sub["time_s"].iloc[-1])
            v_fail = float(sub["voltage_V"].iloc[-1])
            ax_cut.scatter([t_fail], [v_fail], marker="X", s=34, color=color, edgecolors="white", linewidths=0.5, zorder=7)
            ax_cut.annotate(
                f"{name}\n({t_fail:.0f} s)", xy=(t_fail, v_fail),
                xytext=(t_fail - 125 if name == "MOBO-OSD" else t_fail + 22, 2.75 if name == "MOBO-OSD" else 2.86),
                fontsize=5.6, color=color, fontweight="bold",
                arrowprops=dict(arrowstyle="->", color=color, lw=0.65),
            )
    ax_cut.text(68, 2.55, "2.5 V cut-off", fontsize=5.8, color="#B91C1C")
    ax_cut.text(30, 3.12, "Cal.\n0–60 s", ha="center", fontsize=5.5, color="#4B5563")
    ax_cut.set_xlim(0, 605)
    ax_cut.set_ylim(2.42, 4.02)
    ax_cut.set_xlabel("Time (s)")
    ax_cut.set_ylabel("Terminal voltage (V)")
    ax_cut.set_title("(b) 2.0C extrapolation & early cut-off (seed 192583)", loc="left", pad=4, fontweight="bold")
    style_ax(ax_cut)

    # Panel (c) & (d): Held-out 1.5C signed residuals on neutral pair (seed 673607)
    ref_15 = ref[ref["rate"] == 1.5].set_index("time_s")
    s673 = tr[(tr["seed"] == 673607) & (tr["rate"] == 1.5)]
    for ax in (ax_du, ax_dt):
        ax.axvspan(0, 60, color="#EEF5FA", alpha=0.8, zorder=0)
        ax.axvline(60, color="#6B7280", linestyle=":", linewidth=0.9, zorder=1)
        ax.axhline(0.0, color="#111827", linewidth=0.9, linestyle="-", alpha=0.6, zorder=1)

    for name, color, ls, lw, _ in OPTIMIZER_STYLE:
        sub = s673[s673["method"] == name].sort_values("time_s").set_index("time_s")
        common = sub.index.intersection(ref_15.index)
        du = (sub.loc[common, "voltage_V"] - ref_15.loc[common, "voltage_V"]) * 1000.0
        dt = sub.loc[common, "temperature_K"] - ref_15.loc[common, "temperature_K"]
        ax_du.plot(common, du, color=color, linestyle=ls, linewidth=lw, label=name, zorder=6 if name == "LLMBO-MO" else 4)
        ax_dt.plot(common, dt, color=color, linestyle=ls, linewidth=lw, label=name, zorder=6 if name == "LLMBO-MO" else 4)

    ax_du.set_xlim(0, 605)
    ax_du.set_ylim(-100, 72)
    ax_du.set_xlabel("Time (s)")
    ax_du.set_ylabel("Voltage residual $\\Delta U$ (mV)")
    ax_du.set_title("(c) Held-out 1.5C voltage residual (neutral seed 673607)", loc="left", pad=4, fontweight="bold")
    ax_du.text(30, -88, "0–60 s", ha="center", fontsize=5.5, color="#4B5563")
    style_ax(ax_du)

    ax_dt.set_xlim(0, 605)
    ax_dt.set_ylim(-1.6, 2.25)
    ax_dt.set_xlabel("Time (s)")
    ax_dt.set_ylabel("Temperature residual $\\Delta T$ (K)")
    ax_dt.set_title("(d) Held-out 1.5C thermal residual (neutral seed 673607)", loc="left", pad=4, fontweight="bold")
    ax_dt.text(30, -1.42, "0–60 s", ha="center", fontsize=5.5, color="#4B5563")
    style_ax(ax_dt)

    # Shared bottom legend for optimizer traces across (b)-(d)
    leg_handles = [Line2D([], [], color="#111827", lw=2.0, label="Reference (DFN)")] + [
        Line2D([], [], color=c, ls=ls, lw=lw, label=n) for n, c, ls, lw, _ in OPTIMIZER_STYLE
    ]
    fig.legend(
        handles=leg_handles, loc="lower center", bbox_to_anchor=(0.53, 0.008), ncol=7,
        frameon=False, fontsize=6.1, handlelength=1.6, columnspacing=1.0,
    )
    save_figure(fig, "pareto_and_trajectories")


def build_recovery_and_sensitivity() -> None:
    rec = pd.read_csv(SUPP / "recovery_6methods_summary.csv")
    sens = pd.read_csv(SUPP / "thermal_sensitivity_isothermal_vs_offset.csv")
    fisher = json.loads((SUPP / "fisher_identifiability.json").read_text(encoding="utf-8"))

    fig, (ax_r1, ax_r2, ax_sens) = plt.subplots(
        1, 3, figsize=(7.45, 2.95), gridspec_kw={"width_ratios": [1.22, 0.85, 1.15]}
    )
    fig.subplots_adjust(left=0.068, right=0.99, top=0.88, bottom=0.22, wspace=0.32)

    m_order = ["LLMBO-MO", "BO", "STAGE-BO", "qLogEHVI", "MOBO-OSD", "JES-LB"]
    colors = {n: c for n, c, _, _, _ in OPTIMIZER_STYLE}

    # Panel (a): Volumetric & thermal recovery relative error (%)
    p_lin = ["eps_s_n", "eps_s_p", "C_th", "G_th"]
    p_lin_lbl = [r"$\varepsilon_{s,n}$", r"$\varepsilon_{s,p}$", r"$C_{\mathrm{th}}$", r"$G_{\mathrm{th}}$"]
    x = np.arange(len(p_lin))
    w = 0.13
    offsets = (np.arange(len(m_order)) - (len(m_order) - 1) / 2.0) * w
    for idx, m in enumerate(m_order):
        vals = [float(rec.loc[(rec.method == m) & (rec.parameter == p), "rel_err_pct_mean"].iloc[0]) for p in p_lin]
        ax_r1.bar(
            x + offsets[idx], vals, width=w * 0.88, color=colors[m], alpha=0.88 if m == "LLMBO-MO" else 0.72,
            edgecolor="white", linewidth=0.4, label=m, zorder=3,
        )
    ax_r1.set_xticks(x, p_lin_lbl, fontsize=7.2)
    ax_r1.set_ylim(0, 29.0)
    ax_r1.set_ylabel("Mean relative error (%)")
    ax_r1.set_title("(a) Volumetric & thermal recovery (n = 12)", loc="left", pad=4, fontweight="bold")
    style_ax(ax_r1)
    ax_r1.legend(loc="upper left", ncol=2, frameon=True, facecolor="white", edgecolor="#E0E4E8", fontsize=5.4, handlelength=1.1, columnspacing=0.7, borderpad=0.3)

    # Panel (b): Diffusivity log10 decade error across 6 optimizers
    p_log = ["D_s_n_ref", "D_s_p_ref"]
    p_log_lbl = [r"$D_{s,n}^{\mathrm{ref}}$", r"$D_{s,p}^{\mathrm{ref}}$"]
    x2 = np.arange(len(p_log))
    w2 = 0.13
    off2 = (np.arange(len(m_order)) - (len(m_order) - 1) / 2.0) * w2
    for idx, m in enumerate(m_order):
        vals = [float(rec.loc[(rec.method == m) & (rec.parameter == p), "log10_err_mean"].iloc[0]) for p in p_log]
        bars = ax_r2.bar(
            x2 + off2[idx], vals, width=w2 * 0.88, color=colors[m], alpha=0.90 if m == "LLMBO-MO" else 0.72,
            edgecolor="white", linewidth=0.4, zorder=3,
        )
        if m == "LLMBO-MO":
            for b in bars:
                ax_r2.text(b.get_x() + b.get_width() / 2.0, b.get_height() + 0.03, f"{b.get_height():.3f}", ha="center", va="bottom", fontsize=5.0, fontweight="bold", color=colors[m])
        if m in ("JES-LB", "MOBO-OSD"):
            ax_r2.text(bars[0].get_x() + bars[0].get_width() / 2.0, bars[0].get_height() + 0.03, f"{vals[0]:.3f}", ha="center", va="bottom", fontsize=4.9, color=colors[m])
    ax_r2.set_xticks(x2, p_log_lbl, fontsize=7.5)
    ax_r2.set_ylim(0, 1.65)
    ax_r2.set_ylabel("Mean $|\\log_{10}(\\hat{\\theta}/\\theta^{\\mathrm{ref}})|$ (decades)")
    ax_r2.set_title("(b) Diffusivity recovery error", loc="left", pad=4, fontweight="bold")
    style_ax(ax_r2)

    # Panel (c): Thermal sensitivity: Offset T0=300.15K vs Isothermal T0=Tamb=298.15K (0-60 s & G_th 0-600 s)
    rates = [0.5, 1.0, 2.0]
    xr = np.arange(len(rates))
    bw = 0.19
    def get_s(reg, param, col):
        return [float(sens.loc[(sens.regime == reg) & (sens.rate == r) & (sens.parameter == param), col].iloc[0]) for r in rates]

    c_off = get_s("offset_300p15", "C_th", "sens_0_60_10s_K")
    g_off = get_s("offset_300p15", "G_th", "sens_0_60_10s_K")
    c_iso = get_s("isothermal_298p15", "C_th", "sens_0_60_10s_K")
    g_iso = get_s("isothermal_298p15", "G_th", "sens_0_60_10s_K")

    ax_sens.bar(xr - 1.5 * bw, c_off, width=bw, color="#0072B2", label=r"$C_{\mathrm{th}}$ (offset $T_0{\neq}T_{\mathrm{amb}}$)", zorder=3)
    ax_sens.bar(xr - 0.5 * bw, c_iso, width=bw, color="#56B4E9", hatch="//", edgecolor="#0072B2", linewidth=0.4, label=r"$C_{\mathrm{th}}$ (isothermal $T_0{=}T_{\mathrm{amb}}$)", zorder=3)
    ax_sens.bar(xr + 0.5 * bw, g_off, width=bw, color="#D55E00", label=r"$G_{\mathrm{th}}$ (offset 0–60 s)", zorder=3)
    ax_sens.bar(xr + 1.5 * bw, g_iso, width=bw, color="#E69F00", hatch="//", edgecolor="#B45309", linewidth=0.4, label=r"$G_{\mathrm{th}}$ (isothermal 0–60 s)", zorder=3)

    ax_sens.set_yscale("log")
    ax_sens.set_ylim(0.008, 90.0)
    ax_sens.set_xticks(xr, ["0.5C", "1.0C", "2.0C"], fontsize=7.0)
    ax_sens.set_xlabel("Discharge rate")
    ax_sens.set_ylabel("RMS $\\partial T / \\partial \\ln\\theta$ sensitivity (K)")
    ax_sens.set_title("(c) 60 s thermal sensitivity by $T_0$ regime", loc="left", pad=4, fontweight="bold")
    style_ax(ax_sens)
    ax_sens.legend(loc="upper left", ncol=1, frameon=True, facecolor="white", edgecolor="#E0E4E8", fontsize=5.0, handlelength=1.15, borderpad=0.25)

    # Annotate Fisher CRLB / 600 s note cleanly above all bars (max bar = 2.07 K, well below y=4.2 K)
    sv_ratio = fisher["singular_values_0_600"][-1] / fisher["singular_values_0_60"][-1]
    ax_sens.text(
        0.98, 0.69, f"Iso. $G_{{\\mathrm{{th}}}}$ 0–600 s: 0.65–5.96 K\nFisher $\\sigma_{{\\min}}$ gain: {sv_ratio:.1f}$\\times$",
        transform=ax_sens.transAxes, ha="right", va="bottom", fontsize=4.95,
        bbox=dict(boxstyle="round,pad=0.22", facecolor="#F8FAFC", edgecolor="#CBD5E1", lw=0.5),
    )

    save_figure(fig, "recovery_and_sensitivity")


if __name__ == "__main__":
    set_style()
    build_pareto_and_trajectories()
    build_recovery_and_sensitivity()
    print("Built new physical evidence figures successfully.")
