"""Build Chinese tables from completed offline analysis; no solver or API use."""
from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
import statistics

import numpy as np
from scipy import stats

from metrics import hv, hv_independent

ARMS = ("A00", "A10", "A01", "A11")
NAMES = ("BO", "热启动 + BO", "BO + Region", "完整框架")
PARAMETERS = ("eps_s_n", "eps_s_p", "D_s_n_ref", "D_s_p_ref", "C_th", "G_th")


def table(headers, rows):
    return "\n".join(["| " + " | ".join(headers) + " |",
                      "| " + " | ".join("---" for _ in headers) + " |",
                      *["| " + " | ".join(map(str, r)) + " |" for r in rows]])


def save_csv(path, rows):
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)


def report(directory):
    data = json.loads((directory / "summary.json").read_text(encoding="utf-8-sig"))
    if data["status"] != "complete" or data["n_complete_four_arm_seeds"] != 30:
        raise ValueError("Requires all 30 complete paired seeds")
    rows = data["per_seed"]
    groups = {a: [r for r in rows if r["arm"] == a] for a in ARMS}
    if any(len(g) != 30 for g in groups.values()):
        raise ValueError("Missing arm")
    by = {(r["seed"], r["arm"]): r for r in rows}
    reference = data["empirical_reference"]["points_V_K"]
    empirical_hv_reference = tuple(1.1 * max(p[j] for p in reference) for j in (0, 1))
    for f in data["fronts"]:
        value = hv(f["points_V_K"], empirical_hv_reference)
        if abs(value - hv_independent(f["points_V_K"], empirical_hv_reference)) > 1e-12:
            raise ValueError("Independent empirical-reference HV disagrees")
        by[f["seed"], f["arm"]]["HV_empirical_nadir_1p1"] = value

    numeric = [k for k, v in rows[0].items()
               if k != "seed" and type(v) in (int, float)]
    aggregate = []
    for a in ARMS:
        for key in numeric:
            values = [r[key] for r in groups[a]]
            if any(v is None or not math.isfinite(v) for v in values):
                continue
            aggregate.append({"arm": a, "metric": key, "n": len(values),
                              "mean": statistics.fmean(values), "SD": statistics.stdev(values),
                              "median": statistics.median(values), "min": min(values), "max": max(values)})
    save_csv(directory / "all_numeric_metrics_summary.csv", aggregate)
    save_csv(directory / "empirical_HV_per_seed.csv", [
        {"seed": r["seed"], "arm": r["arm"], "HV": r["HV_empirical_nadir_1p1"],
         "reference_voltage_mV": empirical_hv_reference[0] * 1000,
         "reference_temperature_K": empirical_hv_reference[1]} for r in rows])

    def fmt(arm, key, digits=4, factor=1.):
        values = [r[key] for r in groups[arm]]
        if any(v is None for v in values):
            return "用量报告不完整"
        mean = statistics.fmean(values) * factor
        sd = statistics.stdev(values) * factor
        return f"{mean:.{digits}f} ± {sd:.{digits}f}"

    def metrics_table(definitions):
        return table(["指标（方向）", *NAMES], [
            [label, *(fmt(a, key, digits, factor) for a in ARMS)]
            for key, label, digits, factor in definitions])

    diagnostics = []
    for comparison in (c for c in data["paired"] if c["primary"]):
        key, baseline = comparison["metric"], comparison["right"]
        seeds = sorted(s for s, a in by if a == "A11")
        diff = np.array([by[s, "A11"][key] - by[s, baseline][key] for s in seeds])
        q1, q3 = np.quantile(diff, [.25, .75])
        iqr = q3 - q1
        diagnostics.append({
            "metric": key, "contrast": "A11 - " + baseline, "n": len(diff),
            "mean_difference": float(diff.mean()), "median_difference": float(np.median(diff)),
            "skewness": float(stats.skew(diff, bias=False)),
            "Shapiro_W": float(stats.shapiro(diff).statistic),
            "Shapiro_p": float(stats.shapiro(diff).pvalue),
            "IQR_outliers": int(((diff < q1 - 1.5 * iqr) | (diff > q3 + 1.5 * iqr)).sum()),
            "excluded_pairs": 0,
            "sign_test_p_sensitivity_only": float(stats.binomtest(
                int((diff > 0).sum()), int((diff != 0).sum()), p=.5).pvalue),
        })
    save_csv(directory / "primary_assumption_diagnostics.csv", diagnostics)

    parameter_rows = []
    for a in ARMS:
        for p in PARAMETERS:
            signed = [r["relative_error_percent_" + p] for r in groups[a]]
            absolute = [r["absolute_relative_error_percent_" + p] for r in groups[a]]
            parameter_rows.append({"arm": a, "parameter": p,
                                   "identified_mean": statistics.fmean(r["identified_" + p] for r in groups[a]),
                                   "identified_SD": statistics.stdev(r["identified_" + p] for r in groups[a]),
                                   "signed_relative_error_mean_percent": statistics.fmean(signed),
                                   "absolute_relative_error_mean_percent": statistics.fmean(absolute),
                                   "absolute_relative_error_SD_percent": statistics.stdev(absolute)})
    save_csv(directory / "parameter_recovery_summary.csv", parameter_rows)

    per_rate = []
    for item in data["representatives"]:
        for rate in item["record"]["rates"]:
            for channel, unit, factor in (("voltage", "mV", 1000), ("cell_temperature", "K", 1)):
                residual = np.array(rate[channel]["predicted"]) - np.array(rate[channel]["observed"])
                per_rate.append({"seed": item["seed"], "arm": item["arm"], "rate": rate["rate"],
                                 "channel": channel, "unit": unit,
                                 "RMSE": float(np.sqrt(np.square(residual).mean()) * factor),
                                 "MAE": float(np.abs(residual).mean() * factor)})
    for row in rows:
        for channel, label, unit in (("voltage", "voltage", "mV"),
                                     ("cell_temperature", "temperature", "K")):
            values = [v for v in per_rate if (v["seed"], v["arm"], v["channel"])
                      == (row["seed"], row["arm"], channel)]
            if len(values) != 3:
                raise ValueError("Missing rate in representative fits")
            for metric in ("RMSE", "MAE"):
                if not math.isclose(statistics.fmean(v[metric] for v in values),
                                    row[f"representative_{label}_{metric}_{unit}"],
                                    rel_tol=1e-12, abs_tol=1e-12):
                    raise ValueError("Per-rate errors disagree with main report")
    save_csv(directory / "representative_fit_by_rate.csv", per_rate)

    text = [
        "# 30 种子四组实验完整指标汇总",
        "",
        "汇总日期：2026-11-21。30/30 个固定种子、120/120 个方法组均已完成；"
        "每组 50 轮顺序搜索。此前中断的六个种子属于这 30 个种子的恢复子集。",
        "",
        "当前结果：完整框架的主参考点最终HV均值最高，但与三个基线的主检验均未达显著。"
        "完整框架的HV-AUC优于BO及BO+Region，经过六项Holm校正仍显著；"
        "与单独热启动的差异不显著。单独热启动的代表点双目标RMSE、IGD及IGD+均值"
        "略优于完整框架。数据目前更支持热启动带来的早期加速，"
        "尚未建立Region在热启动基础上的稳定增量收益。"
        "固相扩散系数恢复误差仍较大，需要区分响应拟合质量和参数恢复质量。",
        "",
        "## 1. 实验口径",
        "",
        "- 数据：同一套无噪声 DFN 合成观测，联合拟合 0.5C、1C、2C；"
        "观测窗口 60 s，采样点为 0、10、…、60 s，不含 3C。",
        "- 参数：四个电化学参数 eps_s_n、eps_s_p、D_s_n_ref、D_s_p_ref，"
        "两个热学参数 C_th、G_th。",
        "- 四组：A00=BO；A10=热启动+BO；A01=BO+Region；A11=完整框架。",
        "- Region：使用 GitHub 原版 f1101 的 lgbo_v2；未启用早期限时或极端权重跳过规则。",
        "- 每类初始化先评价 16 个候选，再选 8 个用于 GP。"
        "16 个候选均已消耗评价预算，因此均纳入已获得前沿；配对方法共享对应初始池。",
        "- 主比较预算为 198 次 DFN 求解调用，名义上等于 (16+50)×3。"
        "如失败求解消耗额外调用，主比较只使用预算内已完成的有效评价。",
        "- 以下除达标计数、总开销外均为 30 个种子的“均值 ± 样本标准差”。"
        "↑ 越大越好，↓ 越小越好；未按结果删掉不利种子。",
        "",
        "## 2. 拟合精度",
        "",
        metrics_table([
            ("representative_voltage_RMSE_mV", "代表点电压 RMSE / mV ↓", 3, 1),
            ("representative_temperature_RMSE_K", "代表点温度 RMSE / K ↓", 5, 1),
            ("representative_voltage_MAE_mV", "代表点电压 MAE / mV ↓", 3, 1),
            ("representative_temperature_MAE_K", "代表点温度 MAE / K ↓", 5, 1),
            ("min_voltage_RMSE_mV", "电压端点最小 RMSE / mV ↓", 3, 1),
            ("min_temperature_RMSE_K", "温度端点最小 RMSE / K ↓", 5, 1),
        ]),
        "",
        "代表点按固定的平衡增广切比雪夫评分从预算内的候选中选出。"
        "记 u=RMSE_U/(100 mV)、t=RMSE_T/(1 K)，评分为 "
        "s=0.5 max(u,t)+0.025(u+t)。代表点的电压、温度 RMSE/MAE 来自同一个参数向量。"
        "端点指标分别求单目标最小值，通常来自不同参数向量，不能拼成一个模型的精度。",
        "",
        "每倍率先计算曲线 RMSE/MAE，再在三个倍率间等权平均。"
        "逐倍率、逐种子数据见 representative_fit_by_rate.csv。",
        "",
        "## 3. 前沿质量",
        "",
        metrics_table([
            ("HV_at_198_DFN_calls", "HV，参考点 100 mV / 1 K ↑（主）", 6, 1),
            ("IGD", "IGD ↓", 6, 1),
            ("IGD_plus", "IGD+ ↓", 6, 1),
            ("log10_HV_gap", "log10(HV*−HV) ↓", 4, 1),
            ("HV_ref_10mV_0p1K", "HV，参考点 10 mV / 0.1 K ↑", 6, 1),
            ("HV_ref_1000mV_10K", "HV，参考点 1000 mV / 10 K ↑", 6, 1),
            ("HV_empirical_nadir_1p1", "HV，经验前沿 Nadir 外扩 10% ↑（补充）", 6, 1),
            ("HV_GP_history_at_198_calls", "HV，仅 GP 初始8点+搜索历史 ↑（补充）", 6, 1),
            ("HV_after_50_rounds", "50轮结束 HV ↑（补充，非统一调用预算）", 6, 1),
        ]),
        "",
        "HV 使用固定参考点以下的非支配解计算面积，再除以参考矩形面积，结果为 0–1。"
        "HV 的“最终结果”是最终已获得的整条非支配前沿，包含初始化及历史有效候选，"
        "不是仅取最后一轮，也不是仅用折中代表点。",
        "",
        f"IGD/IGD+ 的共同经验参考集为所有保留完整运行有效候选合并后再次非支配筛选，"
        f"共 {len(reference)} 点。距离统一按 100 mV、1 K 缩放，结果无量纲；"
        f"该参考集的主参考点归一化 HV*={data['empirical_reference']['HV']:.9f}。"
        "它是本批实验近似前沿，含各算法自身贡献，并非已知真实 Pareto 前沿。",
        "",
        f"经验 HV 参考点统一为合并非支配前沿逐维最大值的 1.1 倍，即 "
        f"({empirical_hv_reference[0] * 1000:.9g} mV, {empirical_hv_reference[1]:.9g} K)。"
        "这是事后敏感性分析，不替换事前冻结的主参考点，也不按各算法或各轮重新设置。",
        "",
        "## 4. 收敛效率",
        "",
        metrics_table([
            ("HV_AUC_0_198_DFN_calls", "HV-AUC，0–198 DFN ↑（主）", 6, 1),
            ("HV_AUC_rounds_0_10", "HV-AUC，初始化后前10轮 ↑", 6, 1),
            ("balanced_gain_AUC_0_198_calls", "平衡精度增益 AUC，0–198 DFN ↑", 6, 1),
            ("balanced_scalar_AUC_after_initialization", "初始化后平衡评分 AUC ↓", 6, 1),
        ]),
        "",
        "AUC 对每次评价完成后实际可用的指标作阶梯积分，再除以横轴区间长度。"
        "主 HV-AUC 包括初始化成本，越早获得高质量前沿越高；"
        "前10轮 AUC 从初始化完成开始，横轴不同，不与主 AUC 混作一个数。",
        "平衡增益将上述评分截断到参考评分0.55后转为1−s/0.55；"
        "初始化后平衡评分 AUC 使用未截断评分，方向相反，均为辅助指标。",
        "",
        "## 5. 达标率与首次达标成本",
        "",
        "每格为“达标数/30；成功者平均 DFN 调用数；全样本截尾平均调用数”。"
        "未达标者在截尾均值中保留为198次，不能解释为其实际已达标。",
        "",
    ]
    thresholds = sorted({(r["target"], r["threshold_U_or_HV"], r["threshold_T"])
                         for r in data["targets"]}, key=str)
    threshold_table = []
    for kind, u, t in thresholds:
        label = f"HV ≥ {u}" if kind == "HV" else (
            f"电压 RMSE ≤ {u:g} mV" if t is None else f"同一解 RMSE ≤ ({u:g} mV, {t:g} K)")
        cells = []
        for a in ARMS:
            target = next(r for r in data["targets"] if (
                r["arm"], r["target"], r["threshold_U_or_HV"], r["threshold_T"]) == (a, kind, u, t))
            conditional = target["mean_calls_among_hits"]
            cells.append(f"{target['hits']}/30；"
                         + (f"{conditional:.1f}" if conditional is not None else "—")
                         + f"；{target['mean_capped_calls']:.1f}")
        threshold_table.append([label, *cells])
    text += [table(["阈值", *NAMES], threshold_table), "", "## 6. 六参数恢复误差", "",
             "以下为代表点参数相对合成真值的绝对相对误差（%，↓），并非拟合曲线误差。"
             "带符号相对误差、参数估计值和逐种子结果见 CSV。",
             "",
             table(["参数", *NAMES], [
                 [p, *(fmt(a, "absolute_relative_error_percent_" + p, 2) for a in ARMS)]
                 for p in PARAMETERS]),
             "",
             "低电压/温度残差不保证参数唯一恢复；60 s 窗口下的相关参数可能相互补偿。"
             "本表衡量本组合成真值上的恢复，不据此声称解决了结构或实际可辨识性。",
             "", "## 7. 计算和 API 开销", "",
             metrics_table([
                 ("DFN_attributed", "DFN调用数 / 次", 1, 1),
                 ("API_attributed", "算法 API 调用数 / 次", 2, 1),
                 ("actual_HTTP_attempts_attributed", "实际 HTTP 发送数 / 次", 2, 1),
                 ("DFN_simulation_s", "仿真累计时间 / min", 2, 1 / 60),
                 ("GP_fit_s", "GP拟合累计时间 / min", 2, 1 / 60),
                 ("LLM_request_s", "LLM等待累计时间 / min", 2, 1 / 60),
                 ("wall_clock_compute_attributed_s", "单方法归属计算时间 / min", 2, 1 / 60),
                 ("prompt_tokens_attributed", "输入Token / 千", 2, .001),
                 ("completion_tokens_attributed", "输出Token / 千", 2, .001),
                 ("total_tokens_attributed", "总Token / 千", 2, .001),
                 ("valid_candidates", "有效候选 / 个", 2, 1),
                 ("invalid_candidates", "无效候选 / 个", 2, 1),
                 ("competitive_candidates", "使HV严格提高的候选 / 个", 2, 1),
             ]),
             "",
             "方法级成本将完整初始化池成本归属给对应方法；同一池被两个方法复用，"
             "因此本表四列相加不等于实际账单。算法 API 调用按独立逻辑请求计一次；"
             "同一请求的网关重试不重复计入该指标，实际发送、用量、等待时间另外保留。",
             "",
             "整批去重实际账本（包括历史失败尝试和一次恢复接口验证）：",
             "",
             table(["范围", "DFN调用 / 次", "API实际发送 / 次"], [
                 ["保留的完整运行及其共享初始池",
                  data["retained_complete_phase_cost"]["DFN"], data["retained_complete_phase_cost"]["API"]],
                 ["历史作废尝试及恢复验证额外开销",
                  data["recovery_extra_cost"]["DFN"], data["recovery_extra_cost"]["API"]],
                 ["实际总开销", data["actual_campaign_cost"]["DFN"], data["actual_campaign_cost"]["API"]],
             ]),
             "",
             f"已取得供应商usage的响应：{data['actual_campaign_cost']['responses_with_usage']}；"
             f"已报告Token合计：{data['actual_campaign_cost']['total_tokens_available']:,}。"
             "若部分失败请求未报告usage，该数为可核验部分，不能当作完整账单。"
             "无已核验费率，不换算金额。组件计时不等于并行整批端到端时长，"
             "中断且未保存的求解时长无法补造。",
             "",
             "按各阶段协调进程已记录的运行区间相加，"
             f"累计活动墙钟约 {data['actual_campaign_cost']['coordinator_active_wall_clock_s'] / 3600:.2f} h，"
             "不包括暂停等待人工恢复的间隔。最后一次恢复阶段约 "
             f"{data['actual_campaign_cost']['coordinator_wall_clock_s'] / 60:.2f} min，"
             "不能用这51分钟代表整批30种子的耗时。",
             "",
             table(["方法", "Token完整可核验的运行数"], [
                 [name, f"{sum(r['total_tokens_attributed'] is not None for r in groups[a])}/30"]
                 for a, name in zip(ARMS, NAMES)]),
             "", "## 8. Region 实际作用", "",
             metrics_table([
                 ("region_requests", "Region逻辑请求 / 次", 2, 1),
                 ("region_invalid", "Region无效返回 / 次", 2, 1),
                 ("region_valid_actions", "通过动作校验的Region建议 / 次", 2, 1),
                 ("region_selection_changes", "实际改变数值选点 / 次", 2, 1),
             ]),
             "",
             "本节统计顺序搜索 Region，不包含热启动 API。"
             "有效建议不一定改变选点；改变选点也不等于改善结果。"
             "这些次数用于判断建议是否被实际应用，不能单独解释为 Region 有效性证明。",
             "", "## 9. 主指标配对统计", "",
             "按固定随机种子配对，差值为“完整框架减基线”。"
             "主指标均为↑，正差表示完整框架更好。"
             "区间为20,000次种子配对Bootstrap的95%百分位区间；"
             "p值为100,000次双侧符号翻转检验，经六个主比较的Holm校正。",
             "",
             table(["指标", "基线", "均值差", "95%配对区间", "胜/平/负", "Holm p"], [
                 [("HV" if c["metric"] == "HV_at_198_DFN_calls" else "HV-AUC"),
                  NAMES[ARMS.index(c["right"])], f"{c['mean_difference_left_minus_right']:.6f}",
                  f"[{c['paired_CI95'][0]:.6f}, {c['paired_CI95'][1]:.6f}]",
                  f"{c['wins']}/{c['ties']}/{c['losses']}", f"{c['Holm_p_six_primary_tests']:.6g}"]
                 for c in data["paired"] if c["primary"]]),
             "",
             "全部次要指标的配对差、区间和未校正p值保留在 paired_comparisons.csv，"
             "属于探索性结果，不与六项主检验共用显著性承诺。",
             "",
             "配对差分布检查：",
             "",
             table(["指标/比较", "偏度", "Shapiro p", "IQR异常点数", "排除数"], [
                 [d["metric"] + " / " + d["contrast"], f"{d['skewness']:.3f}",
                  f"{d['Shapiro_p']:.4g}", d["IQR_outliers"], 0] for d in diagnostics]),
             "",
             "符号翻转检验依赖零假设下配对差的符号可交换性，常由差值对称性支持；"
             "Shapiro检查正态性，并不能证明该条件。偏斜或离群时应结合区间、"
             "种子胜率和附表中的符号检验敏感性结果谨慎解释。"
             "未因分布检查更换预定主检验，也未排除任何种子。",
             "", "## 10. 适用边界和文件", "",
             "30个种子是同一组合成观测的优化重复，不是30个独立电芯。"
             "本批支持讨论当前60 s三倍率任务上的搜索表现；"
             "不直接证明真实电芯、多噪声、长窗口或独立工况泛化能力。"
             "服务异常后仅补跑中断方法组，复用原签名初始池，"
             "最终性能不混入作废尝试；历史开销全部留账。",
             "",
             "- report.md：原分析程序生成的英文概要。",
             "- per_seed_metrics.csv：120行完整逐种子、逐方法指标。",
             "- all_numeric_metrics_summary.csv：全部数值指标的均值、标准差、中位数、最小/最大值。",
             "- representative_fit_by_rate.csv：代表点在三个倍率上的RMSE和MAE。",
             "- parameter_recovery_summary.csv：六参数恢复汇总。",
             "- target_summary.csv、targets_per_seed.csv：全部冻结阈值及首次达标调用数。",
             "- paired_comparisons.csv、primary_assumption_diagnostics.csv：配对统计与假设诊断。",
             "- empirical_HV_per_seed.csv：统一经验Nadir参考点下的HV。",
             "- physical_phase_costs.csv、LLM_requests.csv、recovery_extra_costs.csv：真实费用和失败恢复账本。",
             "- summary.json：经验参考集、每种子前沿、代表点曲线和收敛轨迹。",
             "- figures/：收敛、前沿、拟合、参数恢复等12类图及图注。",
             "- delivery-verification.json：程序化验收；视觉布局另行检查。",
             ""]
    (directory / "实验结果汇总.md").write_text("\n".join(text), encoding="utf-8")
    print(json.dumps({"report": str(directory / "实验结果汇总.md"),
                      "numeric_summary_rows": len(aggregate),
                      "empirical_HV_reference_mV_K": [
                          empirical_hv_reference[0] * 1000, empirical_hv_reference[1]]},
                     ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("analysis", type=Path)
    report(parser.parse_args().analysis)
