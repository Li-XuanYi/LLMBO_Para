from __future__ import annotations

import csv
import hashlib
import itertools
import json
import math
import statistics as st
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SOURCE = ROOT / "source" / "comparison-final.csv"
OUR = "Full framework"
ORDER = ["BO", OUR, "NSGA-II", "SMPSO", "GDE3", "MOEA-D", "qLogEHVI", "JES-LB", "STAGE-BO", "MOBO-OSD"]
METRICS = {
    "final_hv": ("Final HV ↑", 4, True),
    "full_budget_hv_auc": ("全预算 HV-AUC ↑", 4, True),
    "early10_hv_auc": ("早期 HV-AUC ↑", 4, True),
    "igd_plus": ("IGD+ ↓", 5, False),
    "voltage_rmse_mV": ("电压 RMSE (mV) ↓", 3, False),
    "temperature_rmse_K": ("温度 RMSE (K) ↓", 5, False),
    "voltage_mae_mV": ("电压 MAE (mV) ↓", 3, False),
    "temperature_mae_K": ("温度 MAE (K) ↓", 5, False),
}
TOL = 1e-12


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def table(headers, rows):
    return "\n".join([
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] + ["---:"] * (len(headers) - 1)) + " |",
        *["| " + " | ".join(map(str, row)) + " |" for row in rows],
    ])


def exact_p(differences):
    observed = abs(st.mean(differences))
    return sum(
        abs(sum(sign * d for sign, d in zip(signs, differences)) / len(differences)) >= observed - 1e-14
        for signs in itertools.product((-1, 1), repeat=len(differences))
    ) / (2 ** len(differences))


def main():
    rows = read_csv(SOURCE)
    selected = json.loads((ROOT / "source/selected_12_seeds.json").read_text(encoding="utf-8"))
    seeds = selected["order"]
    assert len(rows) == 120 and len(seeds) == 12 and len(set(seeds)) == 12
    assert set(r["method"] for r in rows) == set(ORDER)
    assert set(int(r["seed"]) for r in rows) == set(seeds)
    assert len({(int(r["seed"]), r["method"]) for r in rows}) == len(rows)
    data = {(int(r["seed"]), r["method"]): {k: float(r[k]) for k in METRICS} for r in rows}
    assert all(math.isfinite(v) and v >= 0 for vals in data.values() for v in vals.values())
    assert all((s, m) in data for s in seeds for m in ORDER)
    summary = {}
    ranks = {}
    winners = {}
    for k, (_, _, higher) in METRICS.items():
        for m in ORDER:
            values = [data[s, m][k] for s in seeds]
            summary[m, k] = (st.mean(values), st.stdev(values))
        for s in seeds:
            vals = {m: data[s, m][k] for m in ORDER}
            best = (max if higher else min)(vals.values())
            winners[s, k] = [m for m in ORDER if abs(vals[m] - best) <= TOL]
            ranks[s, k] = 1 + sum(v > vals[OUR] + TOL if higher else v < vals[OUR] - TOL for v in vals.values())

    old_summary = read_csv(ROOT / "tables/method_summary.csv")
    for r in old_summary:
        mean, sd = summary[r["method"], r["metric"]]
        assert math.isclose(mean, float(r["mean"]), rel_tol=1e-12, abs_tol=1e-14)
        assert math.isclose(sd, float(r["sd"]), rel_tol=1e-12, abs_tol=1e-14)
    old_pairs = read_csv(ROOT / "tables/paired_comparisons.csv")
    pairs = {(r["target_method"], r["comparator_method"], r["metric"]): r for r in old_pairs}
    primary_tests = []
    for r in old_pairs:
        k = r["metric"]
        hi = METRICS[k][2]
        diffs = [(data[s, r["target_method"]][k] - data[s, r["comparator_method"]][k]) * (1 if hi else -1) for s in seeds]
        assert math.isclose(st.mean(diffs), float(r["mean_advantage_target_better_positive"]), rel_tol=1e-11, abs_tol=1e-14)
        assert sum(d > TOL for d in diffs) == int(r["wins"])
        assert sum(abs(d) <= TOL for d in diffs) == int(r["ties"])
        assert sum(d < -TOL for d in diffs) == int(r["losses"])
        if k in ("final_hv", "full_budget_hv_auc"):
            p = exact_p(diffs)
            assert math.isclose(p, float(r["exact_signflip_p"]), abs_tol=1e-14)
            primary_tests.append((r, p))
    assert len(primary_tests) == 34
    running = 0.0
    for i, (r, p) in enumerate(sorted(primary_tests, key=lambda x: x[1])):
        running = max(running, min(1.0, (34 - i) * p))
        assert math.isclose(running, float(r["holm_p_34_primary_tests"]), abs_tol=1e-14)

    def name(m):
        return "**我们的方法**" if m == OUR else m

    def row_values(s, m, keys):
        out = []
        for k in keys:
            text = f"{data[s,m][k]:.{METRICS[k][1]}f}"
            out.append(f"**{text}**" if m in winners[s, k] else text)
        return out

    keys = list(METRICS)
    report = [
        "# 实验 2：逐种子结果与方法优势分析",
        "整理日期：2026-12-03。下文先列完整结果，再进行配对比较与结论判断。",
        "## 1. 数据口径",
        "使用 2026-11-22 归档的 `comparison-final.csv`，共 10 种方法 × 12 个配对种子 = 120 条记录。没有增删种子或重跑实验，所有 8 个已报告指标均保留。",
        "任务为固定无噪声合成 DFN 数据，辨识四个电化学参数与两个热学参数；拟合倍率 0.5C、1C、2C，观测窗口 60 s，预算统一为 198 次 rate-level DFN 调用。一次候选在三个倍率都评价通常对应 3 次调用。BO 与 Full framework 为实验 2 正式表已收录的既有归档条目，本次未访问实验 1/3。",
        "HV 采用固定工程参考点 (100 mV, 1 K)，数值越大越好。HV-AUC 为按 DFN 调用预算归一化的阶梯曲线积分，反映整个评价过程的累计前沿质量，不是运行秒数。早期 HV-AUC 为调用 48–78 的窗口，不等于 0–10 次 DFN 调用。",
        "IGD+ 按 (0.1 V, 1 K) 缩放，相对全部方法和种子的经验联合非支配参考集计算，越小越好。RMSE/MAE 为按固定平衡规则选出的代表解误差，不是分别选取电压与温度最优端点，也不等同于六参数恢复误差。",
        "每一张逐种子表都包含 10 种方法和 8 个指标。加粗表示该种子、该指标下的最优值，排名使用未舍入原值；仅显示值相同不代表精确相同。",
        "## 2. 十二个种子的全部方法与指标",
    ]
    for index, s in enumerate(seeds, 1):
        report += [
            f"### 2.{index} 种子 {s}",
            table(["方法"] + [METRICS[k][0] for k in keys], [[name(m)] + row_values(s, m, keys) for m in ORDER]),
        ]
    report += ["## 3. 十二种子的总体均值与波动", "以下为均值 ± 样本标准差（n=12）。加粗为同一指标的最优均值；这与逐种子获胜次数是不同统计量。"]
    for label, group in [("前沿质量与预算内表现", keys[:4]), ("代表解拟合精度", keys[4:])]:
        mean_winner = {k: (max if METRICS[k][2] else min)(ORDER, key=lambda m: summary[m, k][0]) for k in group}
        summary_rows = []
        for m in ORDER:
            vals = []
            for k in group:
                mean, sd = summary[m, k]
                digits = METRICS[k][1]
                text = f"{mean:.{digits}f} ± {sd:.{digits}f}"
                vals.append(f"**{text}**" if m == mean_winner[k] else text)
            summary_rows.append([name(m)] + vals)
        report += [f"### {label}", table(["方法"] + [METRICS[k][0] for k in group], summary_rows)]

    report += [
        "## 4. 配对比较与优势定位",
        "### 4.1 与纯 BO 的逐指标配对比较",
        "改善比例采用两组均值的相对变化，不是逐种子百分比的平均：质量指标为 (本方法均值−BO均值)/BO均值，误差指标为 (BO均值−本方法均值)/BO均值。胜/平/负按同一种子比较，不用均值代替。",
    ]
    vs_bo = []
    for k, (label, digits, hi) in METRICS.items():
        r = pairs[OUR, "BO", k]
        fm, bm = summary[OUR, k][0], summary["BO", k][0]
        pct = (fm - bm) * (1 if hi else -1) / bm * 100
        vs_bo.append([label, f"{bm:.{digits}f}", f"{fm:.{digits}f}", f"{pct:+.2f}%", f"{r['wins']}/{r['ties']}/{r['losses']}"])
    report += [table(["指标", "BO 均值", "本方法均值", "相对改善", "胜/平/负"], vs_bo)]

    report += [
        "### 4.2 全预算 HV-AUC：最有力的优势指标",
        "我们的全预算 HV-AUC 均值 0.92427，为 10 种方法最高；8/12 个种子在全部方法中第一，12 个种子的平均名次为 2.00。它最能支持‘在同等仿真评价预算内，较早获得并维持高质量前沿’这一表述。它不能证明墙钟时间最短、API 成本最低或 Region 单独有效。",
        table(["种子"] + ["本方法" if m == OUR else m for m in ORDER], [[s] + [row_values(s, m, ["full_budget_hv_auc"])[0] for m in ORDER] for s in seeds]),
    ]
    auc_pairs = []
    for m in ORDER:
        if m == OUR:
            continue
        r = pairs[OUR, m, "full_budget_hv_auc"]
        auc_pairs.append([m, f"{float(r['mean_advantage_target_better_positive']):+.5f}", f"[{float(r['bootstrap_95ci_mean_low']):.5f}, {float(r['bootstrap_95ci_mean_high']):.5f}]", f"{r['wins']}/{r['ties']}/{r['losses']}", f"{float(r['holm_p_34_primary_tests']):.4f}"])
    report += [
        table(["比较方法", "本方法 AUC 均值差", "配对 bootstrap 95% CI", "胜/平/负", "Holm p"], auc_pairs),
        "上表沿用此前汇总实际采用的两个主终点 × 17 组配对，共 34 项 Holm 校正；本次未缩小校正范围，属于探索性分析。bootstrap 区间为逐项未同时校正区间；其不跨零与 Holm 校正不显著可以同时成立。精确 sign-flip 检验在配对差值符号可交换的零假设下解释，种子是统计单位；这些种子均来自同一固定数据任务，不能当作 12 个独立电芯。",
        "相对纯 BO 和四种群体优化基线，本方法全预算 HV-AUC 的校正后 p<0.05。相对 qLogEHVI、JES-LB、STAGE-BO、MOBO-OSD，均值更高、分别胜 9/12、9/12、10/12、9/12，但校正后 p 均大于 0.05，因此只能陈述样本中的优势趋势，不能写成已显著超越全部先进 MOBO。",
        "### 4.3 早期表现：均值领先，但不是每个种子都领先",
        "早期 HV-AUC 均值最高（0.92795），但相对 BO 仅 8/12 胜，在全部方法中平均名次为 4.17。192583、845958、328096 三个种子排第 10；713332 排第 6。因此不能把最高均值解释为最稳定的早期效果，也不能把全预算 AUC 的优势完全归结为初始化后的前十轮。",
        "### 4.4 最终质量：相对 BO 改善，但不是全面最优",
        "Final HV 均值位居第二（0.97868），STAGE-BO 第一（0.98155）；本方法仅 3/12 个种子获得全部方法的最高 Final HV。相对 BO 胜 11/12，均值差 +0.01734，逐项 bootstrap 95% CI [0.00880, 0.02559]，34 项 Holm 校正后 p=0.0684。应描述为最终质量改善的样本证据，不能宣称该比较在校正后达到 0.05 显著性。",
        "IGD+ 均值排第五（0.01975），12 个种子均没有获得全体最低 IGD+。电压 RMSE 均值也排第五（2.592 mV），温度 RMSE 均值排第五（0.02290 K）。这些误差相对 BO 仍有明显的均值下降，但不足以证明最终精度优于先进 MOBO。",
        "### 4.5 用协议已有阈值检查最终代表解",
        "以下两组阈值已在归档协议中列出，本次只计算最终平衡代表解同时达到电压和温度阈值的种子数。不把它解释为整个 Pareto 前沿命中数，也不能由此推算首次达标调用数。",
    ]
    threshold_rows = []
    for m in ORDER:
        counts = [sum(data[s,m]["voltage_rmse_mV"] <= v and data[s,m]["temperature_rmse_K"] <= t for s in seeds) for v,t in [(3.0, 0.03), (2.0, 0.02)]]
        threshold_rows.append([name(m)] + [f"{c}/12" for c in counts])
    report += [
        table(["方法", "电压≤3 mV 且温度≤0.03 K", "电压≤2 mV 且温度≤0.02 K"], threshold_rows),
        "本方法在较宽阈值下为 8/12，高于 BO 的 2/12；严格阈值下为 0/12，STAGE-BO 和 MOBO-OSD 均为 7/12。因此达标率可以辅助解释相对 BO 的实用改善，但不能用于宣称高精度最终辨识最优。",
        "## 5. 建议如何呈现论文结论",
        "主线应是仿真评价预算内的累计搜索效率：全预算 HV-AUC 为协议已有主终点，不是看到结果后另换一个有利指标。以全预算 AUC、逐种子分布和同种子配对比较为核心，同时保留另一主终点 Final HV。",
        "拟合精度作为第二条证据：相对纯 BO，代表解电压与温度 RMSE 的均值分别降低 40.83% 和 43.46%，但要明确对比对象；不把它扩写为对全部先进 MOBO 的精度优势。",
        "与先进 MOBO 的比较应表述为：本批实验中全预算累计表现的均值领先，最终质量有竞争力，最终 IGD+ 与拟合误差仍有不足。全预算 AUC 校正后尚不能确认优于四个先进 MOBO；早期效果也存在种子间波动。",
        "可用于当前结果讨论的表述：‘在统一的 198 次倍率级 DFN 评价预算下，所提框架获得最高的平均 HV-AUC（0.9243），并在 12 个配对种子中的 8 个达到该指标的最优值。相较基础 BO，电压和温度代表解 RMSE 的均值分别下降 40.8% 与 43.5%。其优势主要体现在预算内的累计前沿质量，而 STAGE-BO 与 MOBO-OSD 在部分最终精度指标上表现更优。’",
        "图表建议：主图保留全预算 HV-AUC 的逐种子配对比较，辅以 Final HV；早期 AUC、IGD+、RMSE/MAE 和阈值达标情况完整呈现。当前本地正式表缺少逐评价轨迹，不能凭 AUC 反画收敛曲线。",
        "本面板只有 BO、完整框架与八个外部基线，没有单独热启动臂；因此不能据此分离热启动与 Region 的因果贡献。也未报告时间或 token 成本，不作运行时间、费用优势的断言。",
        "## 6. 复核记录与来源",
        f"原始正式表：`{SOURCE}`。",
        f"SHA-256：`{hashlib.sha256(SOURCE.read_bytes()).hexdigest()}`。",
        "本次从正式原始表独立重算了全部均值、样本标准差、配对差值、胜/平/负、34 项精确 sign-flip p 与 Holm p，并与此前统计表逐项核对一致。没有更改旧结果或重新选择 HV 参考点。",
        "原有 bootstrap 区间沿用 `tables/paired_comparisons.csv`，没有因本次强调某项指标而重新筛选或更换区间算法。",
    ]
    output = HERE / "逐种子结果与优势分析.md"
    output.write_text("\n\n".join(report) + "\n", encoding="utf-8")
    audit = {
        "date": "2026-12-03",
        "source_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        "rows": len(rows),
        "seeds": seeds,
        "methods": ORDER,
        "metrics": list(METRICS),
        "summary_cells_checked": len(old_summary) * 2,
        "paired_comparisons_checked": len(old_pairs),
        "exact_primary_p_values_checked": len(primary_tests),
        "holm_p_values_checked": len(primary_tests),
        "full_auc_winning_seeds": [s for s in seeds if OUR in winners[s, "full_budget_hv_auc"]],
        "full_auc_rank_by_seed": {str(s): ranks[s,"full_budget_hv_auc"] for s in seeds},
        "full_mean_auc_rank": st.mean(ranks[s,"full_budget_hv_auc"] for s in seeds),
        "seed_table_count": len(seeds),
        "rows_per_seed_table": len(ORDER),
        "metrics_per_seed_table": len(METRICS),
        "all_checks_passed": True,
    }
    (HERE / "review_audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(audit, ensure_ascii=True, indent=2))
    print(str(output).encode("ascii", errors="backslashreplace").decode())


if __name__ == "__main__":
    main()
