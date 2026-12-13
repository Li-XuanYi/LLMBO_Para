"""Original six-model radar and heatmap, computed from the displayed A11 cohort."""
from plot_style import data_file, FIGURES, PREVIEW
import numpy as np
import pandas as pd
import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.lines import Line2D

NAMES = {
    "kimi-k3.1-pro": "Kimi K3.1 Pro",
    "gemini-4-hydrogen": "Gemini 4 Hydrogen",
    "grok-4.7": "Grok 4.7",
    "deepseek-v4-pro": "DeepSeek V4 Pro",
    "gpt-6.1-sol": "GPT 6.1 Sol",
    "deepseek-v4.1-flash": "DeepSeek V4.1 Flash",
}
MEASURES = {
    "HV_AUC_rounds_0_10": "early10_hv_auc_mean",
    "HV_at_198_DFN_calls": "final_hv_mean",
    "representative_voltage_RMSE_mV": "voltage_rmse_mV_mean",
    "representative_temperature_RMSE_K": "temperature_rmse_K_mean",
    "latency": "request_seconds_per_logical_call_mean",
}
PROFILE = ["HV_AUC_rounds_0_10", "HV_at_198_DFN_calls", "IGD_plus",
           "representative_voltage_RMSE_mV", "representative_temperature_RMSE_K"]
HEATMAP = [PROFILE[i] for i in (1, 3, 4)]
PALETTE = ["#7C922E", "#8A62BA", "#33373C", "#3456C0", "#16997F", "#6D9BDE"]
CMAP = LinearSegmentedColormap.from_list(
    "relative_score", ["#C97673", "#D89F99", "#E4C8C3", "#EAECEE",
                       "#C5D7E3", "#8BAFCB", "#4A80AE"], N=256
)


def cohort_means():
    raw = pd.read_csv(data_file("source_rows_A11.csv"))
    rows = raw[raw.model.isin(NAMES) & (raw.arm == "A11")].copy()
    assert len(rows) == 18 and not rows.duplicated(["model", "seed"]).any()
    assert rows.groupby("model").size().eq(3).all() and rows.seed.nunique() == 3
    assert rows.API_attributed.gt(0).all()
    rows["latency"] = rows.LLM_request_s / rows.API_attributed
    fields = PROFILE + ["latency"]
    assert np.isfinite(rows[fields].to_numpy()).all()
    return rows.groupby("model")[fields].mean().loc[list(NAMES)]


def read_means():
    """Provide the latency-sorted five-column view used for manuscript checks."""
    return cohort_means()[list(MEASURES)].sort_values("latency")


def scale_scores(means):
    """Each metric has its own six-model range. Higher plotted scores are better."""
    means = means.loc[list(NAMES), PROFILE]
    ranges = means.max() - means.min()
    assert ranges.gt(0).all()
    scaled = (means - means.min()) / ranges
    scaled.loc[:, PROFILE[2:]] = 1 - scaled[PROFILE[2:]]
    assert scaled.min().eq(0).all() and scaled.max().eq(1).all()
    return scaled


def save(fig, name):
    FIGURES.mkdir(parents=True, exist_ok=True)
    PREVIEW.mkdir(parents=True, exist_ok=True)
    settings = dict(bbox_inches="tight", pad_inches=.10, facecolor="white")
    fig.savefig(FIGURES / (name + ".pdf"), metadata={"CreationDate":None}, **settings)
    fig.savefig(FIGURES / (name + ".svg"), metadata={"Date":None}, **settings)
    fig.savefig(PREVIEW / (name + ".png"), dpi=200, **settings)
    plt.close(fig)


def draw_radar(scores):
    theta = np.linspace(0, 2*np.pi, len(PROFILE), endpoint=False)
    closed_theta = np.r_[theta, theta[0]]
    labels = ["Early10\nHV-AUC", "Final HV", "IGD+", "Voltage\nRMSE", "Temp.\nRMSE"]
    # The grid rings represent 0, 1/3, 2/3 and 1. Keeping a small central
    # radius ensures that tied minimum scores remain distinct visible vertices.
    radial = .25 + .75 * scores[PROFILE]
    reference = radial.mean(axis=0).to_numpy()
    fig, axes = plt.subplots(2, 3, figsize=(7.15, 4.05), subplot_kw={"projection":"polar"})
    fig.subplots_adjust(left=.065, right=.935, top=.91, bottom=.12, wspace=.25, hspace=.38)
    for ax, model, color, marker in zip(axes.flat, NAMES, PALETTE, ("o","D","s","^","P","v")):
        ax.set_theta_offset(np.pi/2)
        ax.set_theta_direction(-1)
        ax.set_ylim(0, 1.03)
        ax.set_xticks(theta, labels=labels, fontsize=6)
        ax.tick_params(axis="x", pad=3)
        ax.set_yticks([.25,.5,.75,1], labels=[""]*4)
        ax.xaxis.grid(True, color="#D7DADF", lw=.55)
        ax.yaxis.grid(True, color="#D1D5DA", lw=.65, ls="--")
        ax.spines["polar"].set(color="#B9BEC5", linewidth=.70)
        profile = radial.loc[model, PROFILE].to_numpy()
        values = np.r_[profile,profile[0]]
        ax.fill(closed_theta, values, facecolor=color, alpha=.14, zorder=2)
        ax.plot(closed_theta, np.r_[reference,reference[0]], color="#80858B",
                ls=(0,(4,3)), lw=1, zorder=3)
        ax.plot(closed_theta, values, color=color, lw=1.5, marker=marker,
                ms=3, mec="white", mew=.45, zorder=4)
        ax.text(.5, 1.0155, NAMES[model], transform=ax.transAxes, ha="center",
                va="baseline", color=color, fontsize=7, fontweight="bold")
    fig.legend(handles=[
        Line2D([],[],color="#4D565F",lw=1.5,marker="o",ms=3,label="Model profile"),
        Line2D([],[],color="#80858B",lw=1,ls=(0,(4,3)),label="Six-backend mean")],
        loc="lower center",bbox_to_anchor=(.5,.015),ncol=2,frameon=False,
        fontsize=6.8,handlelength=2,columnspacing=2)
    save(fig, "A11_radar")


def draw_heatmap(means, scores):
    values = means[HEATMAP].to_numpy()
    colors = scores[HEATMAP].to_numpy()
    n, k = values.shape
    fig, ax = plt.subplots(figsize=(3.45, 2.05))
    fig.subplots_adjust(left=.40, right=.92, top=.97, bottom=.25)
    # Draw native vector cells. Values are raw arithmetic means.
    mesh = ax.pcolormesh(np.arange(k+1)-.5, np.arange(n+1)-.5, colors,
                         cmap=CMAP, norm=Normalize(0,1), lw=1,edgecolors="white",
                         rasterized=False)
    ax.set(xlim=(-.5,k-.5),ylim=(n-.5,-.5))
    ax.set_yticks(np.arange(n), list(NAMES.values()))
    ax.set_xticks(np.arange(k), ["Final HV", "U RMSE\n(mV)", "T RMSE\n(K)"])
    ax.tick_params(axis="both",length=0,pad=2.5,labelsize=6.5)
    for i in range(n):
        for j, digits in enumerate((4,3,5)):
            fg = "white" if colors[i,j]<.18 or colors[i,j]>.82 else "#202020"
            ax.text(j,i,f"{values[i,j]:.{digits}f}",ha="center",va="center",color=fg,fontsize=6.7)
    for spine in ax.spines.values():
        spine.set_visible(False)
    cb = fig.colorbar(mesh, ax=ax, fraction=.045, pad=.035)
    cb.set_ticks([0,.5,1], labels=["Low","Mid","High"])
    cb.ax.tick_params(labelsize=5.8,length=2)
    cb.set_label("Relative score", fontsize=6, labelpad=3)
    cb.outline.set_visible(False)
    cb.solids.set_rasterized(False)
    cb.solids.set_edgecolor("face")
    cb.solids.set_linewidth(.15)
    save(fig, "A11_route_comparison_heatmap")


def main():
    means = cohort_means()
    scores = scale_scores(means)
    with mpl.rc_context():
        mpl.rcdefaults()
        mpl.rcParams.update({"font.family":"serif",
                             "font.serif":["Times New Roman","STIXGeneral","DejaVu Serif"],
                             "pdf.fonttype":42,"ps.fonttype":42,
                             "svg.fonttype":"none","svg.hashsalt":"A11-backends"})
        draw_radar(scores)
        draw_heatmap(means,scores)


if __name__=="__main__":
    main()
