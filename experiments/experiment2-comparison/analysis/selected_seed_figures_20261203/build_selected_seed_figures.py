from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import Normalize
from matplotlib.patches import Rectangle, Patch
import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "source/comparison-final.csv"
SEEDS = [993676, 446704, 245821, 328096]
OUR = "Full framework"
METHODS = ["BO", OUR, "NSGA-II", "SMPSO", "GDE3", "MOEA-D", "qLogEHVI", "JES-LB", "STAGE-BO", "MOBO-OSD"]
METRICS = {
    "final_hv": ("Final HV", "Final\nHV", 4, True),
    "full_budget_hv_auc": ("全预算 HV-AUC", "Budget\nHV-AUC", 4, True),
    "early10_hv_auc": ("早期 HV-AUC", "Early\nHV-AUC", 4, True),
    "igd_plus": ("IGD+", "IGD+", 5, False),
    "voltage_rmse_mV": ("电压 RMSE (mV)", "U RMSE\n(mV)", 3, False),
    "temperature_rmse_K": ("温度 RMSE (K)", "T RMSE\n(K)", 5, False),
    "voltage_mae_mV": ("电压 MAE (mV)", "U MAE\n(mV)", 3, False),
    "temperature_mae_K": ("温度 MAE (K)", "T MAE\n(K)", 5, False),
}
plt.rcParams.update({
    "font.family": "Arial", "font.size": 8,
    "axes.labelsize": 8, "axes.titlesize": 9,
    "xtick.labelsize": 7, "ytick.labelsize": 7,
    "pdf.fonttype": 42, "ps.fonttype": 42,
    "savefig.facecolor": "white", "axes.spines.top": False,
    "axes.spines.right": False,
})


def table(headers, rows):
    return "\n".join([
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] + ["---:"] * (len(headers) - 1)) + " |",
        *["| " + " | ".join(map(str, row)) + " |" for row in rows],
    ])


def export(fig, stem):
    fig.savefig(HERE / f"{stem}.pdf", dpi=600)
    fig.savefig(HERE / f"{stem}.png", dpi=600)
    fig.savefig(HERE / f"{stem}_preview.png", dpi=200)
    with Image.open(HERE / f"{stem}_preview.png") as preview:
        preview.convert("L").save(HERE / f"{stem}_grayscale_qa.png")
    plt.close(fig)


def main():
    with SOURCE.open(encoding="utf-8-sig", newline="") as f:
        raw = list(csv.DictReader(f))
    lookup = {(int(r["seed"]), r["method"]): r for r in raw}
    assert len(raw) == len(lookup) == 120
    data = {(s, m): {k: float(lookup[s, m][k]) for k in METRICS} for s in SEEDS for m in METHODS}
    assert all(np.isfinite(v) for d in data.values() for v in d.values())
    ranks = {}
    for s in SEEDS:
        for m in METHODS:
            for k, (_, _, _, high) in METRICS.items():
                v = data[s, m][k]
                ranks[s, m, k] = 1 + sum(
                    data[s, other][k] > v + 1e-12 if high else data[s, other][k] < v - 1e-12
                    for other in METHODS
                )

    def formatted(s, m, k):
        v = f"{data[s, m][k]:.{METRICS[k][2]}f}"
        return f"**{v}**" if ranks[s, m, k] == 1 else v

    external = [m for m in METHODS if m != OUR]
    error_keys = ["voltage_rmse_mV", "temperature_rmse_K", "voltage_mae_mV", "temperature_mae_K"]
    reductions = []
    for s in SEEDS:
        for k in error_keys:
            best = min(external, key=lambda m: data[s, m][k])
            reductions.append({
                "seed": s, "metric": k, "best_external_method": best,
                "ours": data[s, OUR][k], "best_external": data[s, best][k],
                "error_reduction_percent": 100 * (1 - data[s, OUR][k] / data[s, best][k]),
            })

    report = [
        "# 四个指定种子的逐方法比较与绘图说明",
        "本文件仅包含种子 993676、446704、245821、328096 的单次运行结果，不计算跨种子平均值。每个种子包含全部 10 种方法、8 个指标；加粗该种子该指标的最优值。",
        "HV/AUC 越大越好，IGD+/RMSE/MAE 越小越好。电压单位 mV，温度单位 K。实验条件为 0.5C/1C/2C、60 s、198 次倍率级 DFN 评价；HV 参考点固定为 (100 mV, 1 K)。RMSE/MAE 是统一规则选出的平衡代表解误差。",
    ]
    for s in SEEDS:
        report += [f"## 种子 {s}", table(["方法"] + [v[0] for v in METRICS.values()], [
            ["**我们的方法**" if m == OUR else m] + [formatted(s, m, k) for k in METRICS]
            for m in METHODS
        ])]
    report += [
        "## 效果是否明显",
        "993676：Final HV、两项 AUC、温度 RMSE/MAE 共五项第一。全预算 AUC 比最强外部方法 STAGE-BO 高约 0.0391，温度 RMSE 从外部最佳 0.01128 K 降至 0.00737 K；Final HV 0.9928 对 0.9919，差距较小。IGD+ 与电压误差仍落后于部分先进基线。",
        "446704：同样五项第一。温度 RMSE 为 0.00524 K，外部最佳 qLogEHVI 为 0.01892 K，下降约 72.29%；温度优势明显。电压 RMSE 2.932 mV，不及 MOBO-OSD 的 1.442 mV。",
        "245821：全预算 AUC 0.9527 对最强外部 qLogEHVI 的 0.8848，差约 0.0679，搜索过程表现的差距最突出；温度 RMSE 也最低。最终 HV 略低于 qLogEHVI，电压误差与 IGD+ 也并非最优。",
        "328096：电压 RMSE 1.178 mV、MAE 1.052 mV 均第一，电压 RMSE 较最强外部 MOEA-D 的 2.448 mV 下降约 51.86%；温度误差与早期 AUC 没有优势，体现目标间的权衡。",
        "## 图 1：原始数值与名次联合热图",
        "四个面板分别对应四个种子，行对应全部方法，列保留 Final HV、全预算 AUC、IGD+、电压和温度 RMSE 五项核心指标。单元格直接写原始指标数值，颜色仅编码该种子该指标内的名次，粗体为第一，我们的方法加框。早期 AUC 与 MAE 已完整留在前面的表中，不在主图重复堆叠。",
        "图的用途：同时显示预算内搜索表现、最终前沿质量和拟合误差的优势分布，避免单独摘取一个有利指标。颜色相同仅表示名次相同，不能推断改善幅度相同；改善幅度须看数字。",
        "建议英文图注：Method-by-metric performance for four post hoc selected illustrative seeds. Entries show observed values; colors encode within-seed, within-metric ranks (1 = best). Bold entries denote the best value, and outlined rows identify the proposed framework. All methods use a common budget of 198 rate-level DFN evaluations. These examples complement, rather than replace, the complete 12-seed comparison.",
        "## 图 2：相对最强外部基线的误差变化图",
        "每个面板比较四项拟合误差。每项单独选取所有外部方法中最低的误差作为基准，横轴为 100×(1−本方法误差/外部最低误差)。正值表示本方法误差更小，负值表示更大。基准方法写在对应行上，不隐藏负向结果。各项最强基准可能来自不同方法，不声称某一种外部方法同时达到所有最低误差。",
        table(["种子", "指标", "最强外部基准", "本方法误差变化（正值=下降）"], [
            [r["seed"], METRICS[r["metric"]][0], r["best_external_method"], f"{r['error_reduction_percent']:+.2f}%"]
            for r in reductions
        ]),
        "图的用途：清楚说明前三个案例的温度拟合优势与 328096 的电压拟合优势，同时显示另一目标上的代价。它支持目标间权衡的讨论，不能证明全部精度最优或 Region 的独立因果贡献。",
        "建议英文图注：Representative-fit error reduction relative to the lowest-error external baseline for each metric and seed. Positive values indicate lower error for the proposed framework; negative values indicate higher error. The comparator is selected separately for each metric and is named on the corresponding row. Each value describes one optimization run; no confidence interval or significance inference is attached to these selected examples.",
        "## 论文中可以说明什么",
        "可表述为：在这些展示案例中，所提框架在有限 DFN 评价预算内保持较高的累计前沿质量，并在三个案例中获得更低的温度拟合误差；另一案例体现其电压拟合优势。这些结果同时揭示了不同误差目标间的权衡，最终精度的改善并非在全部目标和所有运行中一致。",
        "四个种子均是查看结果后选出的案例，应在图注注明；全部 12 个种子的正式比较仍需保留。不能从所选案例计算总体成功率或宣称普遍显著领先。当前表没有逐评价轨迹及时间序列，不能由 AUC 反画收敛曲线，也不能从 RMSE 反造电压/温度拟合曲线。",
        f"数据来源：`{SOURCE}`。SHA-256：`{hashlib.sha256(SOURCE.read_bytes()).hexdigest()}`。未重跑实验，未修改任何原始数据。",
    ]
    (HERE / "四个种子全部指标与绘图说明.md").write_text("\n\n".join(report) + "\n", encoding="utf-8")
    with (HERE / "four_seeds_all_methods.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(raw[0]))
        writer.writeheader()
        writer.writerows(lookup[s, m] for s in SEEDS for m in METHODS)
    with (HERE / "best_external_error_reduction.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(reductions[0]))
        writer.writeheader()
        writer.writerows(reductions)

    # Color shows ordinal rank; every cell retains its observed physical value.
    heat_keys = ["final_hv", "full_budget_hv_auc", "igd_plus", "voltage_rmse_mV", "temperature_rmse_K"]
    fig, axes = plt.subplots(2, 2, figsize=(7.2, 7.3))
    for index, (ax, s) in enumerate(zip(axes.flat, SEEDS)):
        rank_array = np.array([[ranks[s, m, k] for k in heat_keys] for m in METHODS])
        im = ax.imshow(rank_array, cmap="cividis_r", norm=Normalize(1, 10), aspect="auto", interpolation="nearest")
        ax.set_xticks(range(len(heat_keys)), [METRICS[k][1] for k in heat_keys])
        ax.xaxis.tick_top()
        ax.tick_params(axis="x", length=0, pad=6, labelsize=6.5)
        ax.set_yticks(range(len(METHODS)), ["Ours" if m == OUR else m for m in METHODS])
        ax.tick_params(axis="y", length=0, pad=4, labelsize=7)
        for label, m in zip(ax.get_yticklabels(), METHODS):
            if m == OUR:
                label.set_fontweight("bold")
        for row, m in enumerate(METHODS):
            for col, k in enumerate(heat_keys):
                rank = ranks[s, m, k]
                ax.text(col, row, f"{data[s, m][k]:.{METRICS[k][2]}f}",
                        ha="center", va="center", fontsize=6.25,
                        fontweight="bold" if rank == 1 else "normal",
                        color="#111111" if rank <= 5 else "white")
        ax.set_xticks(np.arange(-0.5, len(heat_keys), 1), minor=True)
        ax.set_yticks(np.arange(-0.5, len(METHODS), 1), minor=True)
        ax.grid(which="minor", color="white", linewidth=0.6)
        ax.tick_params(which="minor", length=0)
        ax.add_patch(Rectangle((-0.5, 0.5), len(heat_keys), 1, fill=False,
                               edgecolor="#111111", linewidth=1.8, zorder=4))
        for spine in ax.spines.values():
            spine.set_visible(False)
        ax.set_title(f"{chr(65 + index)}  Seed {s}", loc="left", pad=40, fontweight="bold")
    fig.subplots_adjust(left=0.13, right=0.99, top=0.83, bottom=0.15, wspace=0.48, hspace=0.53)
    fig.suptitle("Per-seed performance across methods and metrics", y=0.985, fontsize=11)
    cax = fig.add_axes([0.37, 0.075, 0.40, 0.018])
    colorbar = fig.colorbar(im, cax=cax, orientation="horizontal", ticks=[1, 2, 4, 6, 8, 10])
    colorbar.set_label("Within-seed rank (1 = best)", fontsize=7, labelpad=3)
    colorbar.ax.tick_params(labelsize=6.5, length=2)
    fig.text(0.13, 0.012, "Numbers: observed values. Bold: best value. Outlined row: ours. Four selected examples; no averaging.", fontsize=6.5)
    export(fig, "figure1_metric_rank_matrix")

    fig, axes = plt.subplots(2, 2, figsize=(7.2, 5.9), sharex=True)
    min_reduction = min(r["error_reduction_percent"] for r in reductions)
    xmin = min(-250, np.floor(min_reduction / 50) * 50) - 40
    for index, (ax, s) in enumerate(zip(axes.flat, SEEDS)):
        items = [r for r in reductions if r["seed"] == s]
        values = [r["error_reduction_percent"] for r in items]
        y = np.arange(len(items))
        ax.barh(y, values, color=["#0072B2" if v >= 0 else "#ABB1B5" for v in values], height=0.50)
        for yy, item, v in zip(y, items, values):
            ax.text(v + (5 if v >= 0 else 8), yy, f"{v:+.1f}%",
                    ha="left", va="center", fontsize=7)
        ax.set_yticks(y, [f"{METRICS[r['metric']][1].split(chr(10))[0]}\n{r['best_external_method']}" for r in items])
        ax.tick_params(axis="y", labelsize=7, length=0, pad=4)
        ax.set_ylim(3.65, -0.65)
        ax.axvline(0, color="#333333", linewidth=0.8)
        ax.set_xlim(xmin, 160)
        ax.set_xticks([-200, -100, 0, 100])
        ax.grid(axis="x", color="#E4E7E8", linewidth=0.5)
        ax.set_axisbelow(True)
        ax.set_title(f"{chr(65 + index)}  Seed {s}", loc="left", fontweight="bold", pad=9)
        ax.spines["left"].set_visible(False)
    fig.subplots_adjust(left=0.14, right=0.99, top=0.85, bottom=0.18, wspace=0.59, hspace=0.43)
    fig.suptitle("Fit-error changes relative to the best external baseline", y=0.975, fontsize=10.5)
    fig.legend(handles=[Patch(facecolor="#0072B2", label="Lower error (ours better)"),
                        Patch(facecolor="#ABB1B5", label="Higher error (ours worse)")],
               loc="upper center", bbox_to_anchor=(0.5, 0.94), ncol=2, frameon=False, fontsize=7)
    fig.supxlabel("Error reduction (%) relative to the metric-specific best external baseline", y=0.095, fontsize=8)
    fig.text(0.12, 0.035, "Row labels name the comparator. Positive = lower error; negative = higher error.\nEach panel is one selected run; no confidence intervals or significance claims.", fontsize=6.5)
    export(fig, "figure2_best_baseline_error_changes")

    audit = {
        "seeds": SEEDS, "source_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        "rows": len(data), "metric_values": len(data) * len(METRICS),
        "means_computed": False,
        "our_metric_ranks": {str(s): {k: ranks[s, OUR, k] for k in METRICS} for s in SEEDS},
        "error_reductions": reductions,
    }
    (HERE / "figure_data_audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(audit, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
