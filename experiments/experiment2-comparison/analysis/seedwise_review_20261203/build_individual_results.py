from __future__ import annotations

import csv
import hashlib
import json
import math

from build_seedwise_review import HERE, ROOT, SOURCE, ORDER, OUR, METRICS, TOL, read_csv, table


def main():
    rows = read_csv(SOURCE)
    seeds = json.loads((ROOT / "source/selected_12_seeds.json").read_text(encoding="utf-8"))["order"]
    raw = {(int(r["seed"]), r["method"]): r for r in rows}
    data = {pair: {k: float(r[k]) for k in METRICS} for pair, r in raw.items()}
    assert len(rows) == len(raw) == 120
    assert all((s, m) in raw for s in seeds for m in ORDER)
    assert all(math.isfinite(v) for r in data.values() for v in r.values())
    ranks = {}
    for s in seeds:
        for k, (_, _, high) in METRICS.items():
            ours = data[s, OUR][k]
            ranks[s, k] = 1 + sum(
                data[s, m][k] > ours + TOL if high else data[s, m][k] < ours - TOL
                for m in ORDER
            )
    external = [m for m in ORDER if m != OUR]
    auc_margins = {
        s: data[s, OUR]["full_budget_hv_auc"] - max(data[s, m]["full_budget_hv_auc"] for m in external)
        for s in seeds
    }
    hv_margins = {
        s: data[s, OUR]["final_hv"] - max(data[s, m]["final_hv"] for m in external)
        for s in seeds
    }
    temperature_reduction = 100 * (
        1 - data[446704, OUR]["temperature_rmse_K"] /
        min(data[446704, m]["temperature_rmse_K"] for m in external)
    )
    assert max(auc_margins, key=auc_margins.get) == 245821
    assert max(hv_margins, key=hv_margins.get) == 673607
    assert max(seeds, key=lambda s: data[s, OUR]["final_hv"]) == 993676
    assert max(seeds, key=lambda s: data[s, OUR]["full_budget_hv_auc"]) == 993676
    for s in (993676, 446704):
        assert sum(ranks[s, k] == 1 for k in METRICS) == 5

    def value(s, m, k, bold=True):
        _, digits, high = METRICS[k]
        v = data[s, m][k]
        best = (max if high else min)(data[s, other][k] for other in ORDER)
        out = f"{v:.{digits}f}"
        return f"**{out}**" if bold and abs(v - best) <= TOL else out

    report = [
        "# 实验 2：全部种子、全部方法的逐项结果",
        "整理日期：2026-12-03。本文件逐一列出 12 个种子 × 10 种方法 × 8 项指标，共 960 个指标值，不用跨种子均值替代单次结果。所有结果均保留。",
        "## 指标与条件",
        "0.5C/1C/2C，60 s，六参数辨识；共同预算为 198 次倍率级 DFN 调用。HV 的固定参考点为 (100 mV, 1 K)。Final HV、全预算 HV-AUC、早期 HV-AUC 越大越好，IGD+、RMSE、MAE 越小越好。早期 AUC 对应调用 48–78；AUC 衡量仿真评价预算内的累计前沿质量，不代表实际运行秒数。",
        "RMSE/MAE 均来自统一规则选出的平衡代表解，电压与温度属于同一个代表解；IGD+ 相对全方法、全种子的经验联合前沿计算。每张表加粗该种子该指标的最优值。名次按未舍入数据计算，显示值相同不代表原值相同。",
        "## 全部逐种子明细",
    ]
    for i, s in enumerate(seeds, 1):
        report.extend([
            f"### {i}. 种子 {s}",
            table(["方法"] + [v[0] for v in METRICS.values()], [
                ["我们的方法" if m == OUR else m] + [value(s, m, k) for k in METRICS]
                for m in ORDER
            ]),
            "我们的方法各项名次（共 10 种方法）：" + "；".join(
                f"{METRICS[k][0]} 第 {ranks[s, k]}" for k in METRICS
            ) + "。",
        ])
    report.extend([
        "## 我们的方法：各个种子的完整指标",
        table(["种子"] + [v[0] for v in METRICS.values()], [
            [s] + [value(s, OUR, k) for k in METRICS] for s in seeds
        ]),
        "## 我们的方法：各个种子的指标名次",
        "数字为本种子内 10 种方法的名次，1 表示最优，不是跨种子平均名次。",
        table(["种子"] + [v[0] for v in METRICS.values()], [
            [s] + [ranks[s, k] for k in METRICS] for s in seeds
        ]),
        "## 推荐用于案例图的种子",
        "以下选择是查看结果后的展示案例选择，用来展示具体搜索行为与误差权衡。正式对比仍保留全部 12 个种子；案例不能替代全部种子的证据。没有为推荐更换指标、参考点或评价规则。",
        "### 首选 993676：前沿质量、预算内表现与温度精度同时领先",
        "本方法 Final HV 0.9928、全预算 AUC 0.9702、早期 AUC 0.9772、温度 RMSE 0.00737 K、温度 MAE 0.00595 K，五项均为该种子第一。全部 12 次本方法运行中，这次的 Final HV 与全预算 AUC 也最高。相应最强外部结果分别为 STAGE-BO 的 Final HV 0.9919、全预算 AUC 0.9311，及温度 RMSE 0.01128 K。适合展示累计搜索质量和温度拟合优势。",
        "限制：电压 RMSE 为 2.250 mV，MOBO-OSD 为 0.887 mV；IGD+ 为 0.00690，STAGE-BO 为 0.00176，不能描述为所有精度指标最优。",
        "### 次选 446704：最终 HV 与温度误差优势明显",
        f"本方法 Final HV 0.9860、全预算 AUC 0.9487、早期 AUC 0.9733、温度 RMSE 0.00524 K、温度 MAE 0.00430 K，五项为该种子第一。外部最佳温度 RMSE 为 qLogEHVI 的 0.01892 K；本方法相对其下降约 {temperature_reduction:.2f}%。适合展示温度拟合曲线和最终前沿质量。",
        "限制：电压 RMSE 2.932 mV、IGD+ 0.01159，均不及 MOBO-OSD 的 1.442 mV 和 0.00812；不能把温度优势推广到电压精度。",
        "### 第三选 245821：累计搜索表现的差距最大",
        "本方法全预算 AUC 0.9527，最强外部方法为 qLogEHVI 的 0.8848，差值约 +0.0679，是全部种子中本方法相对当种子最强外部 AUC 的最大领先。早期 AUC 0.9713、温度 RMSE 0.00631 K、温度 MAE 0.00552 K 也均为第一。适合展示预算内累计前沿质量与温度精度。",
        "限制：Final HV 0.9845 排第二，qLogEHVI 为 0.9873；本方法电压 RMSE 2.738 mV、IGD+ 0.01184 也并非最优。",
        "### 可补充 673607：最终前沿质量和两项 AUC 同时领先",
        "本方法 Final HV 0.9870、全预算 AUC 0.9313、早期 AUC 0.9422 均为第一；Final HV 相对当种子最佳外部方法 STAGE-BO 的 0.9816 提高约 0.0054，是本方法取得 Final HV 第一的三个种子中领先幅度最大的一次。适合补充展示最终前沿质量优势。",
        "限制：电压 RMSE 3.541 mV、IGD+ 0.01865 并非最优；温度 RMSE 0.01546 K 排第二。",
        "### 若专门展示电压拟合，可用 328096",
        f"本方法电压 RMSE 1.178 mV、MAE 1.052 mV 均为第一，电压 RMSE 优于最强外部方法 MOEA-D 的 2.448 mV。但本方法早期 AUC 排第 {ranks[328096, 'early10_hv_auc']}、温度 RMSE 排第 {ranks[328096, 'temperature_rmse_K']}，因此只适合解释电压精度与其他目标的权衡，不适合作为整体领先案例。",
        "### 同时保留的边界案例",
        f"711237 的全预算和早期 AUC 均第一，但 Final HV 低于 BO，IGD+ 也略差于 BO，适合解释过程质量与最终质量的区别。845958 的早期 AUC 排第 {ranks[845958, 'early10_hv_auc']}、温度 RMSE 排第 {ranks[845958, 'temperature_rmse_K']}、IGD+ 排第 {ranks[845958, 'igd_plus']}，适合解释方法失效或受限的情形。",
        "不存在一个种子使本方法在全部 8 项指标上都优于全部基线；不能把某个种子的一项目标优势写成全面占优。",
        "## 来源与校验",
        f"正式源表：`{SOURCE}`。SHA-256：`{hashlib.sha256(SOURCE.read_bytes()).hexdigest()}`。",
        "本文件只整理既有正式数据，没有重跑仿真、调用 LLM API 或更改既有结果。CSV 同时保留源表的全部数值精度，文档仅作显示舍入。",
    ])
    output = HERE / "全部种子全部指标明细与案例推荐.md"
    output.write_text("\n\n".join(report) + "\n", encoding="utf-8")
    headers = ["种子", "方法"] + [v[0] for v in METRICS.values()]
    csv_path = HERE / "全部种子全部方法全部指标.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        for s in seeds:
            for m in ORDER:
                writer.writerow([s, "我们的方法" if m == OUR else m] + [raw[s, m][k] for k in METRICS])
    exported = read_csv(csv_path)
    assert len(exported) == 120
    for exported_row, (s, m) in zip(exported, ((s, m) for s in seeds for m in ORDER)):
        assert int(exported_row["种子"]) == s
        assert all(float(exported_row[METRICS[k][0]]) == data[s, m][k] for k in METRICS)
    print(json.dumps({
        "output": str(output), "csv": str(csv_path), "rows": len(exported),
        "metric_values_verified": len(exported) * len(METRICS),
        "recommendation_checks_passed": True,
        "seed_446704_temperature_reduction_percent": temperature_reduction,
        "our_ranks": {str(s): [ranks[s, k] for k in METRICS] for s in seeds},
    }, ensure_ascii=True, indent=2))
    print(table(["种子"] + [v[0] for v in METRICS.values()], [[s] + [value(s, OUR, k) for k in METRICS] for s in seeds]))


if __name__ == "__main__":
    main()
