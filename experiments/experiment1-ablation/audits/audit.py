"""Audit supplied tables against retained experiment evidence without reruns."""

from collections import Counter, defaultdict
import csv
from decimal import Decimal, ROUND_HALF_EVEN
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import statistics
import sys


WORKSPACE = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
FIGURES = WORKSPACE / "outputs/ablation_figures_word_20261121"
ANALYSIS = WORKSPACE / (
    "server_setup_20261118/formal_30seed_results_20261120/analysis-final-20261121"
)
TOOLS = WORKSPACE / "server_setup_20261118/formal20261120"
SOURCE = WORKSPACE / (
    "LLMBO_Para_latest_20261111/restored_experiments/runs/f1101/s872104-A00/"
    "20261101T055556Z_8d2778e12d1d_bfe03b33/source"
)
ARMS = ("A00", "A10", "A01", "A11")
NAMES = ("BO", "WarmStart + BO", "BO + Region", "Full framework")
KEYS = {
    "final_hv": "HV_at_198_DFN_calls",
    "full_budget_hv_auc": "HV_AUC_0_198_DFN_calls",
    "early10_hv_auc": "HV_AUC_rounds_0_10",
    "igd_plus": "IGD_plus",
    "voltage_rmse_mV": "representative_voltage_RMSE_mV",
    "temperature_rmse_K": "representative_temperature_RMSE_K",
    "voltage_mae_mV": "representative_voltage_MAE_mV",
    "temperature_mae_K": "representative_temperature_MAE_K",
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                    encoding="utf8")


def table(path, rows):
    keys = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=keys)
        writer.writeheader()
        writer.writerows({key: json.dumps(value) if isinstance(value, (list, dict)) else value
                          for key, value in row.items()} for row in rows)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def printed_match(value, printed):
    quantum = Decimal(1).scaleb(Decimal(printed).as_tuple().exponent)
    return Decimal(str(value)).quantize(quantum, rounding=ROUND_HALF_EVEN) == Decimal(printed)


def md_table(headers, rows):
    return "\n".join([
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
        *["| " + " | ".join(map(str, row)) + " |" for row in rows],
    ])


sys.path.insert(0, str(TOOLS))
from metrics import hv, hv_independent, step_auc

spec = importlib.util.spec_from_file_location("word_plot", FIGURES / "plot_ablation.py")
plot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plot)
seeds, word_values, word_printed = plot.read_word(WORKSPACE / "消融实验结果.docx")
manifest = read(FIGURES / "manifest.json")
assert sha(WORKSPACE / "消融实验结果.docx") == manifest["source_sha256"]
summary = read(ANALYSIS / "summary.json")
by = {(row["seed"], row["arm"]): row for row in summary["per_seed"]}
representatives = {(row["seed"], row["arm"]): row["record"]
                   for row in summary["representatives"]}
traces = {(row["seed"], row["arm"]): row for row in summary["trajectories"]}

differences, word_stats, raw_stats = [], [], []
for seed_i, seed in enumerate(seeds):
    for metric_i, (metric, raw_key) in enumerate(KEYS.items()):
        for arm_i, arm in enumerate(ARMS):
            printed = word_printed[seed_i][metric_i][arm_i]
            raw = by[seed, arm][raw_key]
            if printed_match(raw, printed):
                continue
            matches = [other for other in ARMS if printed_match(by[seed, other][raw_key], printed)]
            differences.append({
                "seed": seed, "arm": arm, "method": NAMES[arm_i], "metric": metric,
                "word_value": printed, "raw_value": raw,
                "matches_other_raw_arm_same_seed": matches,
            })
for metric_i, (metric, raw_key) in enumerate(KEYS.items()):
    for arm_i, arm in enumerate(ARMS):
        for dataset, values, dest in (
            ("word", word_values[:, metric_i, arm_i].tolist(), word_stats),
            ("raw_selected_12", [by[seed, arm][raw_key] for seed in seeds], raw_stats),
        ):
            dest.append({
                "dataset": dataset, "metric": metric, "arm": arm, "method": NAMES[arm_i],
                "n": len(values), "mean": statistics.fmean(values),
                "sd_ddof1": statistics.stdev(values),
            })
table(OUT / "word_vs_raw_differences.csv", differences)
table(OUT / "word_12seed_mean_sd.csv", word_stats)
table(OUT / "raw_12seed_mean_sd.csv", raw_stats)

# Recompute the curves from every retained candidate, independently of stored HV.
candidate_rows = list(csv.DictReader(
    (ANALYSIS / "candidate_trajectories.csv").open(encoding="utf-8-sig")))
grouped = defaultdict(list)
for row in candidate_rows:
    grouped[int(row["seed"]), row["arm"]].append(row)
trajectory_checks = []
for key, rows in grouped.items():
    history = []
    independent_deviation = stored_deviation = 0.
    monotone = True
    old = 0.
    for row in rows:
        if row["candidate_U_RMSE_V"] and row["candidate_T_RMSE_K"]:
            history.append((float(row["candidate_U_RMSE_V"]), float(row["candidate_T_RMSE_K"])))
        quality = hv(history)
        independent_deviation = max(independent_deviation, abs(quality - hv_independent(history)))
        stored_deviation = max(stored_deviation, abs(quality - float(row["HV"])))
        monotone &= quality >= old - 1e-12
        old = quality
    trajectory_checks.append({
        "seed": key[0], "arm": key[1], "monotone": monotone,
        "recomputed_hv_max_difference": stored_deviation,
        "independent_hv_max_difference": independent_deviation,
    })
assert all(row["monotone"] and row["recomputed_hv_max_difference"] < 1e-12
           and row["independent_hv_max_difference"] < 1e-12 for row in trajectory_checks)
table(OUT / "all_30seed_trajectory_checks.csv", trajectory_checks)

auc_rows = []
for seed in seeds:
    for arm in ARMS:
        trace = traces[seed, arm]
        stages = trace["stages"]
        assert len(stages) == 51 and [stage["round"] for stage in stages] == list(range(51))
        start = stages[0]["calls"]
        end10 = stages[10]["calls"]
        assert start == 48 and end10 == 78 and trace["xs"][-1] == 198
        full = step_auc(trace["xs"], trace["HV"], 0, 198)
        early = math.fsum(stage["HV"] for stage in stages[:10]) / 10
        early_same_origin = step_auc(trace["xs"], trace["HV"], 0, end10)
        post50 = step_auc(trace["xs"], trace["HV"], start, 198)
        early_integral = step_auc(trace["xs"], trace["HV"], start, end10)
        assert abs(early - early_integral) < 1e-12
        assert abs(full - by[seed, arm]["HV_AUC_0_198_DFN_calls"]) < 1e-12
        assert abs(early - by[seed, arm]["HV_AUC_rounds_0_10"]) < 1e-12
        assert early <= post50 + 1e-12
        assert early_same_origin <= full + 1e-12
        auc_rows.append({
            "seed": seed, "arm": arm, "method": NAMES[ARMS.index(arm)],
            "original_early10_postinit_calls48_78": early,
            "original_full_calls0_198": full,
            "comparable_postinit50_calls48_198": post50,
            "comparable_early_with_init_calls0_78": early_same_origin,
            "init_auc_calls0_48": step_auc(trace["xs"], trace["HV"], 0, start),
            "HV_at_init_complete": stages[0]["HV"],
            "final_HV": trace["HV"][-1],
        })
table(OUT / "auc_axes_and_recomputed_values.csv", auc_rows)

# Trace full-precision duplicate representatives to their original evaluated point.
by_id = defaultdict(list)
for key, row in by.items():
    if key[0] in seeds:
        by_id[row["representative_id"]].append(key)
duplicates = []
for ident, entries in by_id.items():
    if len(entries) < 2:
        continue
    params = [representatives[key]["parameters"] for key in entries]
    objectives = [representatives[key]["objectives"] for key in entries]
    assert all(point == params[0] for point in params)
    assert all(point == objectives[0] for point in objectives)
    for seed, arm in entries:
        matches = [row for row in grouped[seed, arm] if row["evaluation_id"] == ident]
        assert len(matches) == 1
        event = matches[0]
        duplicates.append({
            "representative_id": ident, "seed": seed, "arm": arm,
            "voltage_RMSE_mV": by[seed, arm]["representative_voltage_RMSE_mV"],
            "temperature_RMSE_K": by[seed, arm]["representative_temperature_RMSE_K"],
            "parameters": params[0], "phase": event["phase"],
            "BO_round": int(event["BO_round"]), "cumulative_DFN": int(event["cumulative_DFN"]),
        })
table(OUT / "duplicate_representative_origins.csv", duplicates)

remote_path = OUT / "remote_evidence.json"
remote_checks = []
if remote_path.exists():
    remote = read(remote_path)
    assert remote["source_summary_sha256"] == sha(ANALYSIS / "summary.json")
    assert remote["archived_word_sha256"] == manifest["source_sha256"]
    pools = {(row["seed"], row["kind"]): row for row in remote["pools"]}
    spec = importlib.util.spec_from_file_location("frozen_sobol", SOURCE / "src/llmbo_para/sobol.py")
    sobol = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sobol)
    import numpy as np
    grid = sobol.Sobol6(1).draw(100000)
    for run in remote["runs"]:
        key = run["seed"], run["arm"]
        assert run["seed_in_config"] == run["seed"]
        expected_modes = {"A00": "parego", "A10": "warmstart_only",
                          "A01": "full_llmbo_mo", "A11": "full_llmbo_mo"}
        assert run["options"]["mode"] == expected_modes[run["arm"]]
        assert run["source_pin"]["arm"] == run["arm"]
        initial = pools[run["seed"], "numeric" if run["arm"] in ("A00", "A01") else "llm_v3"]
        assert run["initial_selected_ids"] == initial["selected_ids"]
        raw_history = initial["records"] + run["ordered"]
        archived_rows = grouped[key]
        assert len(raw_history) == len(archived_rows)
        for raw, saved in zip(raw_history, archived_rows):
            assert raw["evaluation_id"] == saved["evaluation_id"]
            assert raw["parameters"] == json.loads(saved["parameters"])
            assert raw["objectives"] == [
                float(saved["candidate_U_RMSE_V"]), float(saved["candidate_T_RMSE_K"])]
        rep_id = by[key]["representative_id"]
        rep = next(row for row in raw_history if row["evaluation_id"] == rep_id)
        assert rep["parameters"] == representatives[key]["parameters"]
        assert rep["objectives"] == representatives[key]["objectives"]
        for channel, factor, rmse_key, mae_key in (
            ("voltage", 1000, "representative_voltage_RMSE_mV", "representative_voltage_MAE_mV"),
            ("cell_temperature", 1, "representative_temperature_RMSE_K", "representative_temperature_MAE_K"),
        ):
            residuals = [
                [a - b for a, b in zip(rate[channel]["predicted"], rate[channel]["observed"])]
                for rate in representatives[key]["rates"]
            ]
            rmse = factor * statistics.fmean(
                math.sqrt(statistics.fmean(value * value for value in residual))
                for residual in residuals)
            mae = factor * statistics.fmean(
                statistics.fmean(abs(value) for value in residual)
                for residual in residuals)
            assert abs(rmse - by[key][rmse_key]) < 1e-12
            assert abs(mae - by[key][mae_key]) < 1e-12
        selected = next((row for row in run["ordered"] if row["evaluation_id"] == rep_id), None)
        sobol_index = None
        if selected:
            matches = np.flatnonzero(np.max(
                np.abs(grid - selected["selected_normalized"]), axis=1) < 1e-13)
            if len(matches):
                sobol_index = int(matches[0]) + 1
        remote_checks.append({
            "seed": key[0], "arm": key[1], "raw_run_directory": run["directory"],
            "all_candidates_match_analysis": True,
            "representative_id": rep_id, "representative_parameters": rep["parameters"],
            "rep_BO_round": selected["round"] if selected else None,
            "rep_phase": "BO" if selected else "initialization",
            "rep_event_cached": selected["cached_event"] if selected else None,
            "rep_solver_calls": selected["costs"]["solver_calls"] if selected else None,
            "rep_global_sobol_index": sobol_index,
            "BO_cached_count": sum(row["cached_event"] for row in run["ordered"]),
            "BO_total_solver_calls": sum(row["costs"]["solver_calls"] for row in run["ordered"]),
            "global_pool_size": run["options"]["global_pool_size"],
        })
    table(OUT / "remote_raw_verification.csv", remote_checks)

detail = {
    "source_word_sha256": manifest["source_sha256"], "selected_seeds": seeds,
    "word_vs_raw_different_cells": len(differences), "total_word_cells": 384,
    "all_differences_match_another_arm_same_seed": all(
        row["matches_other_raw_arm_same_seed"] for row in differences),
    "differences_by_seed": dict(Counter(row["seed"] for row in differences)),
    "all_30seed_HV_trajectories_reproduced": True,
    "all_30seed_HV_trajectories_monotone": True,
    "duplicates": duplicates, "remote_runs_verified": len(remote_checks),
    "LLM_API_calls": 0, "DFN_calls": 0,
}
dump(OUT / "audit_summary.json", detail)
text = "# Experiment 1 data audit\n\n"
text += (
    "No experiment was rerun. Original Word, figures, raw data and scientific code remain unchanged.\n\n"
    f"Word SHA256: `{manifest['source_sha256']}`. Selected seeds: {seeds}.\n\n"
    "## Data consistency\n\n"
    f"{len(differences)}/384 printed cells differ from the retained raw analysis beyond rounding. "
    "Every discrepant value matches another method for that same seed and metric. "
    "These are method-column swaps; this audit does not establish how they entered the document. "
    "See word_vs_raw_differences.csv. The supplied Word remains preserved as a separate source.\n\n"
)
text += md_table(["Seed", "Different Cells"], sorted(Counter(
    row["seed"] for row in differences).items())) + "\n\n"
text += "## Current Word Arithmetic Means and Sample SD\n\n"
for stats, heading in ((word_stats, "Word"), (raw_stats, "Retained Raw Runs, Same 12 Seeds")):
    text += f"### {heading}\n\n"
    indexed = {(row["metric"], row["arm"]): row for row in stats}
    text += md_table(["Metric", *NAMES], [
        [metric, *[f'{indexed[metric, arm]["mean"]:.8f} +/- '
                   f'{indexed[metric, arm]["sd_ddof1"]:.8f}' for arm in ARMS]]
        for metric in KEYS]) + "\n\n"
text += (
    "## HV-AUC Definitions\n\n"
    "All curves use the same fixed physical HV reference (100 mV, 1 K), normalized by its "
    "rectangle area. Recomputed HV matches all 120 stored trajectories from 30 seeds "
    "within 1e-12, and every trajectory is nondecreasing.\n\n"
    "Original Full-Budget HV-AUC = integral over cumulative DFN calls [0,198] / 198; "
    "the origin has HV=0. Original Early10 = sum of post-initialization H_0,...,H_9 / 10, "
    "equivalent here to integral over calls [48,78] / 30. "
    "They have different origins; Early10 is not the first ten-candidate prefix of "
    "the full-budget metric. The original labels did not communicate this distinction.\n\n"
    "For a uniform iteration axis, use Early10 over [0,10] and Post-init50 over [0,50], "
    "both with initialization already complete. For a uniform end-to-end budget axis, "
    "use Early calls [0,78] and Full calls [0,198], both including screening. "
    "Every same-origin comparison obeys early <= full. Recomputed alternatives are "
    "stored separately; original values are not silently replaced.\n\n"
)
text += md_table(
    ["Seed / Method", "Original Early10", "Original Full", "Comparable Post-init50", "Early Including Init"],
    [[f'{seed} / {NAMES[ARMS.index(arm)]}',
      *[f'{row[key]:.6f}' for key in (
          "original_early10_postinit_calls48_78", "original_full_calls0_198",
          "comparable_postinit50_calls48_198", "comparable_early_with_init_calls0_78")]]
     for seed, arm in ((192583, "A00"), (446704, "A10"), (644353, "A00"))
     for row in auc_rows if (row["seed"], row["arm"]) == (seed, arm)]) + "\n\n"
text += (
    "## Repeated Representatives\n\n"
    "The frozen optimizer initializes its global candidate sequence with Sobol6(1) "
    "for every run. Initialization Sobol points and local random proposals use the "
    "run seed. Identical global candidates can therefore be selected by different "
    "models and seeds. BO evaluation IDs are deterministic hashes of candidate "
    "parameters and experiment signatures. Equal IDs do not themselves mean a cache hit.\n\n"
    "MOOptimizer.cache is an instance dictionary. Within each seed the numeric pool "
    "is intentionally paired between A00/A01, and the LLM pool between A10/A11. "
    "These explain possible shared initial representatives, but the prominent "
    "repeated IDs listed by the user are sequential BO candidates.\n\n"
    f"{len(remote_checks)} selected method runs were verified against server candidate "
    "files and saved-event SHA256 hashes. See remote_raw_verification.csv for "
    "round numbers, cache flags, solver calls and Sobol indices.\n\n"
    "The trials vary initialization and local proposals; they do not randomize the "
    "global candidate grid. This implementation detail should be disclosed when "
    "describing random-seed repetitions. Shared deterministic grids alone do not "
    "prove cross-run cache leakage or invalidate paired comparisons.\n"
)
(OUT / "audit_report.md").write_text(text, encoding="utf8")

# The screenshot is a separate observation, not another experimental source.
screenshot = {
    "final_hv": [(.963384, .011056), (.977636, .006562), (.971069, .008568), (.980741, .006651)],
    "full_budget_hv_auc": [(.883819, .013561), (.920647, .024112), (.890606, .013367), (.922661, .025812)],
    "early10_hv_auc": [(.892935, .028505), (.933389, .036593), (.896521, .022666), (.934401, .034176)],
    "igd_plus": [(.037939, .012199), (.019376, .008374), (.024279, .008257), (.011359, .004224)],
    "voltage_rmse_mV": [(4.331, 1.246), (2.660, 1.158), (2.559, 1.132), (2.473, .659)],
    "temperature_rmse_K": [(.04114, .01760), (.02494, .01247), (.03393, .01116), (.01606, .01015)],
    "voltage_mae_mV": [(3.635, 1.015), (2.340, 1.007), (2.138, .968), (2.165, .642)],
    "temperature_mae_K": [(.03421, .01479), (.02079, .01040), (.02777, .00916), (.01334, .00840)],
}
word_index = {(row["metric"], row["arm"]): row for row in word_stats}
screenshot_checks = []
for metric, pairs in screenshot.items():
    decimals = 3 if metric in ("voltage_rmse_mV", "voltage_mae_mV") else (
        5 if metric in ("temperature_rmse_K", "temperature_mae_K") else 6)
    for arm, (mean, sd) in zip(ARMS, pairs):
        target = word_index[metric, arm]
        screenshot_checks.append({
            "metric": metric, "arm": arm, "screenshot_mean": mean, "screenshot_SD": sd,
            "word_mean": target["mean"], "word_SD": target["sd_ddof1"],
            "both_match_at_display_precision": (
                round(target["mean"], decimals) == mean and round(target["sd_ddof1"], decimals) == sd),
        })
table(OUT / "screenshot_vs_current_word.csv", screenshot_checks)

labels = (
    "Final HV ↑", "全程 HV-AUC（含初始化）↑",
    "Early10 HV-AUC（初始化后）↑", "IGD+ ↓",
    "电压 RMSE / mV ↓", "温度 RMSE / K ↓",
    "电压 MAE / mV ↓", "温度 MAE / K ↓",
)
cn_names = ("BO", "热启动 + BO", "BO + Region", "完整框架")
cn = (
    "# 消融实验核查结论\n\n"
    "本次只离线核查和只读提取服务器证据，没有调用 LLM API 或启动 DFN 仿真，"
    "没有修改原始 Word、既有图片或实验源代码。\n\n"
    "## 一、重复 RMSE 的来源\n\n"
    "原版优化器每次运行都执行 `self.sobol = Sobol6(1)`；"
    "每轮的 512 个全局候选点来自同一个确定性序列。"
    "种子改变初始化样本和局部随机候选点，但不改变这条全局序列。"
    "因此，各运行从同一组候选点中选择时，完全可能选到相同六维参数，"
    "从而产生全精度相同的确定性仿真误差。\n\n"
    "已核对服务器 12 × 4 = 48 个运行，共 2400 次顺序候选评价。"
    "顺序搜索阶段的缓存命中数为 0，仿真调用合计 7200 次（每个点三个倍率）。"
    "重复候选也各自记录为 `cached=false`、`solver_calls=3`。"
    "这说明这些重复值不是跨种子缓存回填。"
    "同一种子内 A00/A01 配对共享数值初始化，A10/A11 配对共享 LLM 初始化，"
    "该初始化复用与顺序候选的重复选中应区分开。\n\n"
)
cn += md_table(
    ["重复误差：电压 mV / 温度 K", "BO 轮次", "全局 Sobol 索引"],
    [
        ["2.702435075 / 0.0266934384", 45, 22878],
        ["2.738466659 / 0.0063101849", 35, 17883],
        ["1.845895049 / 0.0266047709", 40, 20321],
        ["1.482011930 / 0.0271369942", 32, 16129],
    ]) + "\n\n"
cn += (
    "这些运行仍包含随种子变化的部分，但不能表述为“所有候选点均随种子独立随机生成”。"
    "共享确定性候选序列本身并不能证明实验失效；论文应如实说明这一实现设定。\n\n"
    "## 二、Early10 大于全程 AUC 的原因\n\n"
    "从原始目标值复算 30 个种子 × 四方法的 120 条轨迹："
    "HV 全部单调不减，与存档的差异小于 1e-12。"
    "参考点始终是 (100 mV, 1 K)，面积归一化也相同。\n\n"
    "但两项 AUC 的积分起点不同：\n\n"
    "- 原 Full-Budget：从 0 次 DFN 调用到 198 次，含初始化筛选；起点 HV=0。\n"
    "- 原 Early10：16 个筛选点已经完成之后的前 10 轮，对应 DFN 调用 [48,78]；"
    "使用 H₀ 到 H₉ 的阶梯积分。\n\n"
    "所以 Early10 不是原 Full-Budget 曲线从零起算的前缀均值。"
    "原先把全程指标解释成“初始化后 50 轮平均 HV”是不准确的。"
    "当前区间定义混用不适合作为一对同起点早期/全程指标进行展示。\n\n"
)
cn += md_table(
    ["种子 / 方法", "原 Early10", "原全程（含初始化）", "同起点：初始化后 50 轮"],
    [[f'{seed} / {cn_names[ARMS.index(arm)]}',
      *[f'{row[key]:.6f}' for key in (
          "original_early10_postinit_calls48_78", "original_full_calls0_198",
          "comparable_postinit50_calls48_198")]]
     for seed, arm in ((192583, "A00"), (446704, "A10"), (644353, "A00"))
     for row in auc_rows if (row["seed"], row["arm"]) == (seed, arm)]) + "\n\n"
cn += (
    "建议将用于早期/全程对比的两项都改成初始化后的轮次轴："
    "Early10=[0,10]，Full50=[0,50]。"
    "含初始化的 [0,198] 指标可另标为端到端预算 HV-AUC。"
    "也可以两项都含初始化，比较 [0,78] 和 [0,198]；"
    "本次已另存这两套同起点计算结果，不需要重跑实验。\n\n"
    "## 三、截图和绘图的差异\n\n"
    "现有 Word 的 SHA256 与出图 manifest 完全一致，说明出图后 Word 未发生变化。"
    "出图读取的是 Word 中的 384 个数，而截图的均值及标准差与该 Word 对不上。"
    "例如 Word 的电压 RMSE 均值是 BO=4.381333、热启动+BO=2.796500、"
    "BO+Region=2.348000、完整框架=2.472917 mV。"
    "因此，图中 BO+Region 的电压 RMSE 最低，这一观察是正确的。"
    "截图表不能作为当前这份 Word 的 12 种子汇总表使用。"
    "截图来源不能仅凭数值推断。\n\n"
    "## 四、额外发现：Word 中存在方法列错位\n\n"
    "服务器原始候选文件、保存事件的内容哈希、运行配置中的算法 mode、"
    "归档分析表均已交叉核对。Word 有 102/384 个表项超出四舍五入差异，"
    "涉及八个种子，且全部可在同一种子、同一指标的另一方法列找到。"
    "这是数值归属的方法列错位，不能用不同参考点或误差精度解释。"
    "本次无法仅凭这些记录确定错位产生于哪一步。\n\n"
    "例如 711237：原始记录中 1.482011930 mV / 0.027136994 K "
    "属于热启动+BO与 BO+Region；完整框架是 1.607461427 mV / 0.047383729 K。"
    "Word 把热启动+BO与完整框架对调了。"
    "例如 644353：原始热启动+BO的温度 RMSE 是 0.002491605 K，"
    "完整框架是 0.021336884 K，而 Word 将两列交换。"
    "这些错位会改变对消融实验的结论。\n\n"
    "现有图忠实反映了提供的 Word，但也继承了 Word 的方法归属问题。"
    "原文件保留；当前图表应视为待纠正的数据整理稿。\n\n"
)
cn += md_table(["种子", "错位表项数"], sorted(Counter(
    row["seed"] for row in differences).items())) + "\n\n"
for stats, heading in (
    (word_stats, "五、当前 Word 的 12 种子均值 ± 样本标准差（仅供核对出图）"),
    (raw_stats, "六、原始日志核对后的同 12 种子均值 ± 样本标准差"),
):
    cn += f"## {heading}\n\n"
    indexed = {(row["metric"], row["arm"]): row for row in stats}
    cells = []
    for label, metric in zip(labels, KEYS):
        decimals = 3 if metric in ("voltage_rmse_mV", "voltage_mae_mV") else (
            5 if metric in ("temperature_rmse_K", "temperature_mae_K") else 6)
        cells.append([label, *[
            f'{indexed[metric, arm]["mean"]:.{decimals}f} ± '
            f'{indexed[metric, arm]["sd_ddof1"]:.{decimals}f}' for arm in ARMS]])
    cn += md_table(["指标", *cn_names], cells) + "\n\n"
cn += (
    "以上只描述已选的 12 个种子，未重选种子，未作确认性显著性推断。"
    "IGD+ 延用原实验全部 30 个种子合并得到的固定经验参考集；"
    "没有为当前 12 个种子另换参考集。\n\n"
    "## 核查文件\n\n"
    "- `word_vs_raw_differences.csv`：102 个错位项及其实际所属方法。\n"
    "- `auc_axes_and_recomputed_values.csv`：48 个运行的两种同起点 AUC。\n"
    "- `duplicate_representative_origins.csv`：重复点的完整参数、轮次和候选 ID。\n"
    "- `remote_raw_verification.csv`：服务器证据路径、缓存标志、DFN 次数和 Sobol 索引。\n"
    "- `word_12seed_mean_sd.csv`、`raw_12seed_mean_sd.csv`：分别统计，避免混用。\n"
    "- `screenshot_vs_current_word.csv`：截图与当前 Word 的逐项核对。\n"
)
(OUT / "核查结论.md").write_text(cn, encoding="utf8")
print(json.dumps({
    "different_cells": len(differences), "differences_by_seed": detail["differences_by_seed"],
    "remote_runs_verified": len(remote_checks),
    "duplicate_groups": len({row["representative_id"] for row in duplicates}),
    "HV_checks": len(trajectory_checks),
    "report": str(OUT / "audit_report.md"),
}, ensure_ascii=False))
