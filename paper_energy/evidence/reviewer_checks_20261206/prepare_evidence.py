"""Extract archived temperature traces and parameter errors; never run a solver.

Run with the research Python environment (numpy, pandas, matplotlib):
  python prepare_evidence.py --workspace /path/to/research/workspace
The exported CSV files can be plotted independently with --from-export.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
import numpy as np
import pandas as pd

PARAMETERS = ["eps_s_n", "eps_s_p", "D_s_n_ref", "D_s_p_ref", "C_th", "G_th"]
METHODS = ["BO", "LLMBO-MO", "qLogEHVI", "JES-LB", "STAGE-BO", "MOBO-OSD"]
ARMS = {"A00": "BO", "A10": "WarmStart only", "A01": "Region only", "A11": "LLMBO-MO"}
WINDOWS = [60, 300, 600]
RATES = ["0.5C", "1C"]
COLORS = {60: "#0072B2", 300: "#D55E00", 600: "#009E73"}
STYLES = {60: "-", 300: "--", 600: "-."}
HERE = Path(__file__).resolve().parent


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def save_csv(frame, path):
    frame.to_csv(path, index=False, encoding="utf-8-sig", float_format="%.16g")


def scalar(objectives):
    u, t = np.asarray(objectives, dtype=float) / [0.1, 1.0]
    return 0.5 * max(u, t) + 0.025 * (u + t)


def extract(workspace, out):
    inputs = {}

    def record(path):
        path = Path(path)
        inputs[path.relative_to(workspace).as_posix()] = sha256(path)
        return path

    snapshot = workspace / "github_upload_20261205/experiment2-comparison-publish/experiments/experiment2-comparison/process/server-snapshot"
    config = load_json(record(snapshot / "config/base-config.json"))
    seeds = load_json(record(workspace / "outputs/experiment2_comparison_20261122/source/selected_12_seeds.json"))["order"]
    assert len(seeds) == len(set(seeds)) == 12
    truth_sources = [config["data"]["by_rate"][r][c]["provenance"]
                     for r in config["fit_rates"] for c in ["voltage", "cell_temperature_k"]]
    truth = np.asarray(truth_sources[0]["known_parameters"], dtype=float)
    assert all(p["kind"] == "real_DFN_synthetic_generation" and
               np.array_equal(p["known_parameters"], truth) for p in truth_sources)
    assert np.array_equal(truth, [0.5, 0.5, 1e-13, 2e-13, 40.0, 0.1])
    stats_path = record(workspace / "server_setup_20261118/formal_30seed_results_20261120/analysis-final-20261121/per_seed_metrics.csv")
    stats = pd.read_csv(stats_path)
    candidates = pd.read_csv(record(workspace / "server_setup_20261118/formal_30seed_results_20261120/analysis-final-20261121/candidate_trajectories.csv"))
    final = pd.read_csv(record(workspace / "outputs/experiment2_comparison_20261122/source/comparison-final.csv"))
    preflight_path = record(snapshot / "analysis/formal-preflight.json")
    preflight = load_json(preflight_path)
    pools = {p["seed"]: p["records"] for p in preflight["initialization"]}
    source_rows, checks = [], []

    for method in METHODS:
        for seed in seeds:
            if method in ["BO", "LLMBO-MO"]:
                arm = "A00" if method == "BO" else "A11"
                matched = stats[(stats.seed == seed) & (stats.arm == arm)]
                assert len(matched) == 1
                row = matched.iloc[0]
                parameters = json.loads(row.representative_parameters)
                rep_id = row.representative_id
                arm_candidates = candidates[(candidates.seed == seed) & (candidates.arm == arm) & candidates.valid]
                rep_candidate = arm_candidates[arm_candidates.evaluation_id == rep_id]
                assert len(rep_candidate) == 1
                assert np.isclose(rep_candidate.balanced_scalar.iloc[0], arm_candidates.balanced_scalar.min(), rtol=1e-12)
                assert np.allclose(json.loads(rep_candidate.parameters.iloc[0]), parameters, rtol=1e-14, atol=0)
                u, t = row.representative_voltage_RMSE_mV, row.representative_temperature_RMSE_K
                selected_source = str(stats_path.relative_to(workspace).as_posix())
                stored_key = "Full framework" if method == "LLMBO-MO" else method
            else:
                run = snapshot / f"raw/formal-comparison/main-panel-20261121/{method}/s{seed}"
                summary = load_json(record(run / "summary.json"))
                assert summary["status"] == "complete" and summary["seed"] == seed
                metrics = summary["metrics"]
                rep_id = metrics["representative_id"]
                records = [(p, preflight_path) for p in pools[seed]]
                records += [(load_json(record(p)), p) for p in sorted(run.glob("eval-*.json"))]
                assert len(records) == 66
                matched = [(r, p) for r, p in records if r["evaluation_id"] == rep_id]
                assert len(matched) == 1, (method, seed, rep_id)
                selected, selected_path = matched[0]
                # Check the archived choice using objectives alone; never select by parameter error.
                minimum = min(records, key=lambda rp: (scalar(rp[0]["objectives"]),
                              tuple(rp[0]["x"]), rp[0]["evaluation_id"]))[0]
                assert minimum["evaluation_id"] == rep_id, (method, seed, "representative rule")
                parameters = selected["parameters"]
                u, t = metrics["voltage_rmse_mV"], metrics["temperature_rmse_K"]
                assert np.allclose([u / 1000, t], selected["objectives"], rtol=1e-11, atol=1e-12)
                selected_source = selected_path.relative_to(workspace).as_posix()
                stored_key = method
            final_row = final[(final.seed == seed) & (final.method == stored_key)]
            assert len(final_row) == 1
            assert np.allclose([u, t], final_row[["voltage_rmse_mV", "temperature_rmse_K"]].to_numpy()[0],
                               rtol=1e-10, atol=1e-12)
            assert len(parameters) == 6 and np.isfinite(parameters).all() and min(parameters) > 0
            source_rows.append(dict(method=method, seed=seed, representative_id=rep_id,
                                    voltage_rmse_mV=u, temperature_rmse_K=t, source=selected_source,
                                    **dict(zip(PARAMETERS, parameters))))
            checks.append(dict(method=method, seed=seed, representative_id=rep_id, matches_archived_response_metrics=True))

    estimates = pd.DataFrame(source_rows)
    assert len(estimates) == 72 and not estimates.duplicated(["method", "seed"]).any()
    save_csv(estimates, out / "selected_parameter_vectors.csv")
    long = []
    for r in source_rows:
        for j, p in enumerate(PARAMETERS):
            ratio = r[p] / truth[j]
            long.append(dict(method=r["method"], seed=r["seed"], representative_id=r["representative_id"],
                             parameter=p, reference=truth[j], estimate=r[p],
                             absolute_relative_error_pct=100 * abs(ratio - 1),
                             absolute_log10_error=abs(np.log10(ratio))))
    save_csv(pd.DataFrame(long), out / "parameter_recovery_per_run.csv")
    save_json(out / "parameter_reference.json", dict(zip(PARAMETERS, truth)))

    pilot = workspace / "reproduction_20261114/window_comparison_20261117"
    reference_dir = workspace / "reproduction_20261114/region_gated_pilot_20261116/e2/traces/point-0000"
    pilot_config = load_json(record(reference_dir.parents[1] / "selected-experiment-config.json"))
    pilot_reps = load_json(record(pilot / "report/representatives.json"))
    rep_index = {(r["window_s"], r["arm"]): r for r in pilot_reps}
    reference = {}
    for rate in RATES:
        raw = load_json(record(reference_dir / f"{rate}.json"))
        assert np.allclose(raw["parameters"], truth, rtol=1e-14, atol=0)
        trace = raw["trace"]
        reference[rate] = (np.asarray(trace["time_s"]), np.asarray(trace["temperature_k"]))
        series = pilot_config["data"]["by_rate"][rate]["cell_temperature_k"]
        assert np.array_equal(series["provenance"]["known_parameters"], truth)
        assert np.allclose(np.interp(series["time_s"], *reference[rate]), series["values"], atol=1e-10, rtol=0)
    timeseries = []
    for window in WINDOWS:
        for arm in ARMS:
            path = record(pilot / f"common-horizon-verified/traces/w{window}-{arm}.json")
            bundle = load_json(path)
            assert np.array_equal(bundle["parameters"], rep_index[window, arm]["parameters"])
            for rate in RATES:
                trace = bundle["traces"][rate]
                ts, predicted = np.asarray(trace["time_s"]), np.asarray(trace["temperature_k"])
                ref_ts, ref_t = reference[rate]
                assert len(ts) == len(predicted) == 601 and np.array_equal(ts, ref_ts)
                for time, obs, pred in zip(ts, ref_t, predicted):
                    timeseries.append(dict(seed=872104, arm=arm, method=ARMS[arm], training_window_s=window,
                        rate=rate, time_s=time, reference_T_K=obs, predicted_T_K=pred,
                        residual_T_K=pred-obs, within_training_window=time <= window,
                        on_observation_grid=time % 10 == 0))
    ts = pd.DataFrame(timeseries)
    assert len(ts) == 12 * 2 * 601 and not ts.isna().any().any()
    save_csv(ts, out / "window_temperature_timeseries.csv")
    history = pd.read_csv(record(pilot / "report/all_trajectories.csv"))
    history = history[(history.reference_U_mV == 100) & (history.reference_T_K == 1)].copy()
    assert len(history) == 12 * 51
    save_csv(history, out / "window_optimization_history.csv")
    archived = pd.read_csv(record(pilot / "report/common_horizon_by_rate.csv"))
    rows = []
    for (window, arm, rate), group in ts.groupby(["training_window_s", "arm", "rate"]):
        for horizon in WINDOWS:
            observed = group[(group.time_s <= horizon) & group.on_observation_grid]
            value = np.sqrt(np.mean(observed.residual_T_K.to_numpy() ** 2))
            expected = archived[(archived.training_window_s == window) & (archived.arm == arm) &
                                (archived.rate == rate) & (archived.evaluation_window_s == horizon)]
            assert len(expected) == 1 and np.isclose(value, expected.T_K.iloc[0], atol=1e-10, rtol=1e-9)
            rows.append(dict(training_window_s=window, arm=arm, rate=rate, evaluation_window_s=horizon,
                             temperature_rmse_K=value, observation_samples=len(observed)))
    save_csv(pd.DataFrame(rows), out / "window_horizon_rmse_by_rate.csv")
    save_json(out / "source_manifest.json", dict(analysis_date="2026-12-06", seed_order=seeds,
        parameter_order=PARAMETERS, reference_parameters=truth.tolist(),
        selection="Archived balanced representative; fixed weights (0.5,0.5), objective scales (0.1 V,1 K), rho=0.05; no truth-based selection.",
        parameter_statistics="12 archived runs per method; sample SD (ddof=1).",
        window_study=dict(seed=872104, rates=RATES, training_windows_s=WINDOWS, observation_step_s=10,
                          sequential_rounds=50, common_horizon_s=600, trajectory_source="Previously archived common-horizon traces"),
        new_solver_calls=0, new_LLM_calls=0, input_sha256=inputs))
    save_json(out / "extraction_checks.json", dict(reference_provenance_consistent=True,
        selected_vectors=72, per_parameter_errors=432, window_trace_samples=len(ts),
        archived_window_rmse_checks=len(rows), archived_representative_checks=checks))


def summary_table(errors, column, parameters):
    rows = []
    for method in METHODS:
        row = dict(method=method, runs=12)
        for p in parameters:
            values = errors[(errors.method == method) & (errors.parameter == p)][column]
            assert len(values) == 12 and np.isfinite(values).all()
            row[p + "_mean"], row[p + "_sd"] = values.mean(), values.std(ddof=1)
        rows.append(row)
    return pd.DataFrame(rows)


def markdown_table(summary, parameters, digits=3):
    lines = ["| Method | " + " | ".join(parameters) + " |", "|---|" + "---:|" * len(parameters)]
    for _, row in summary.iterrows():
        cells = [f"{row[p + '_mean']:.{digits}f} +/- {row[p + '_sd']:.{digits}f}" for p in parameters]
        lines.append("| " + row.method + " | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def latex_table(summary, parameters, caption, label):
    b = chr(92)
    labels = dict(eps_s_n="$" + b + "varepsilon_{s,n}$", eps_s_p="$" + b + "varepsilon_{s,p}$",
                  D_s_n_ref="$D_{s,n}^{" + b + "mathrm{ref}}$", D_s_p_ref="$D_{s,p}^{" + b + "mathrm{ref}}$",
                  C_th="$C_{" + b + "mathrm{th}}$", G_th="$G_{" + b + "mathrm{th}}$")
    environment = "table*" if len(parameters) > 3 else "table"
    lines = [b + "begin{" + environment + "}[tbp]", b + "centering", b + "small",
             b + "caption{" + caption + "}", b + "label{" + label + "}",
             b + "begin{tabular}{l" + "r" * len(parameters) + "}", b + "toprule",
             "Method & " + " & ".join(labels[p] for p in parameters) + " " + b * 2, b + "midrule"]
    for _, row in summary.iterrows():
        cells = ["$" + f"{row[p + '_mean']:.3f} {b}pm {row[p + '_sd']:.3f}$" for p in parameters]
        lines.append(row.method + " & " + " & ".join(cells) + " " + b * 2)
    lines += [b + "bottomrule", b + "end{tabular}", b + "end{" + environment + "}"]
    return "\n".join(lines) + "\n"


def export_summaries(out):
    errors = pd.read_csv(out / "parameter_recovery_per_run.csv")
    relative = summary_table(errors, "absolute_relative_error_pct", PARAMETERS)
    log = summary_table(errors, "absolute_log10_error", PARAMETERS[2:4])
    estimates = summary_table(errors, "estimate", PARAMETERS)
    save_csv(relative, out / "parameter_relative_error_mean_sd.csv")
    save_csv(log, out / "diffusivity_log_error_mean_sd.csv")
    save_csv(estimates, out / "parameter_estimate_mean_sd.csv")
    tex = latex_table(relative, PARAMETERS,
        r"Absolute relative parameter recovery errors (\%), reported as mean $\pm$ sample SD over 12 runs. Each run uses its archived balanced representative.",
        "tab:parameter_recovery_prepared")
    tex += "\n" + latex_table(log, PARAMETERS[2:4],
        r"Absolute logarithmic diffusivity recovery errors (decades), reported as mean $\pm$ sample SD over 12 runs.",
        "tab:diffusivity_log_prepared")
    (out / "parameter_recovery_tables.tex").write_text(tex, encoding="ascii")

    ts = pd.read_csv(out / "window_temperature_timeseries.csv")
    dynamics, interval_errors, cumulative = [], [], []
    for rate in RATES:
        ref = ts[(ts.arm == "A11") & (ts.training_window_s == 60) & (ts.rate == rate)].sort_values("time_s")
        tt, temp = ref.time_s.to_numpy(), ref.reference_T_K.to_numpy()
        row = dict(rate=rate, initial_T_K=temp[0])
        for a, b in [(0, 60), (60, 300), (300, 600), (60, 600)]:
            delta = temp[b] - temp[a]
            row[f"delta_T_{a}_{b}_K"] = delta
            row[f"secant_dTdt_{a}_{b}_K_per_s"] = delta / (b - a)
        for t in [60, 300, 600]:
            row[f"T_{t}_K"] = temp[t]
            row[f"backward10_dTdt_at_{t}_K_per_s"] = (temp[t] - temp[t-10]) / 10
        row["tau_ref_C_over_G_s"] = 40 / 0.1
        dynamics.append(row)
    for (window, arm, rate), group in ts.groupby(["training_window_s", "arm", "rate"]):
        group = group.sort_values("time_s")
        for a, b in [(0, 60), (60, 300), (300, 600), (60, 600), (0, 600)]:
            mask = (group.time_s >= a if a == 0 else group.time_s > a) & (group.time_s <= b) & group.on_observation_grid
            errors_here = group.loc[mask, "residual_T_K"].to_numpy()
            interval_errors.append(dict(training_window_s=window, arm=arm, rate=rate,
                interval_start_s=a, interval_end_s=b, left_endpoint_included=a == 0,
                temperature_rmse_K=np.sqrt(np.mean(errors_here**2)),
                temperature_mae_K=np.mean(np.abs(errors_here)), max_absolute_T_error_K=np.max(np.abs(errors_here)),
                observation_samples=len(errors_here)))
        samples = group[group.on_observation_grid]
        for i in range(1, len(samples)):
            horizon = samples.iloc[i].time_s
            value = np.sqrt(np.mean(samples.residual_T_K.to_numpy()[:i+1] ** 2))
            cumulative.append(dict(training_window_s=window, arm=arm, rate=rate,
                                   evaluation_horizon_s=horizon, cumulative_temperature_rmse_K=value))
    save_csv(pd.DataFrame(dynamics), out / "reference_temperature_dynamics.csv")
    save_csv(pd.DataFrame(interval_errors), out / "temperature_interval_errors.csv")
    save_csv(pd.DataFrame(cumulative), out / "temperature_cumulative_rmse.csv")
    return relative, log, pd.DataFrame(dynamics)


def style():
    plt.rcParams.update({"font.family": "sans-serif", "font.sans-serif": ["Arial", "DejaVu Sans"],
        "font.size": 9, "axes.labelsize": 9, "axes.titlesize": 10, "xtick.labelsize": 8,
        "ytick.labelsize": 8, "legend.fontsize": 8, "axes.linewidth": 0.7,
        "lines.linewidth": 1.5, "axes.spines.top": False, "axes.spines.right": False,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "savefig.facecolor": "white", "axes.formatter.useoffset": False})


def finish(fig, out, stem):
    fig.align_ylabels()
    for ax in fig.axes:
        ax.tick_params(direction="out", length=3, width=0.7)
        ax.yaxis.set_major_locator(MaxNLocator(5))
    fig.canvas.draw()
    # Check all figure text against the canvas before export.
    renderer = fig.canvas.get_renderer()
    texts = []
    for ax in fig.axes:
        texts.extend([ax.title, ax._left_title, ax.xaxis.label, ax.yaxis.label])
        for axis, limits in [(ax.xaxis, ax.get_xlim()), (ax.yaxis, ax.get_ylim())]:
            lo, hi = sorted(limits)
            texts.extend(t.label1 for t in axis.get_major_ticks() if lo <= t.get_loc() <= hi)
        if ax.get_legend() is not None:
            texts.extend(ax.get_legend().get_texts())
    for text in texts:
        if text.get_visible() and text.get_text():
            box = text.get_window_extent(renderer)
            assert box.x0 > -2 and box.y0 > -2 and box.x1 < fig.bbox.width+2 and box.y1 < fig.bbox.height+2, (stem, text.get_text())
    for fmt in ["pdf", "svg", "png"]:
        fig.savefig(out / f"{stem}.{fmt}", dpi=360)
    plt.close(fig)


def time_axis(ax):
    ax.set_xlim(0, 600)
    ax.set_xticks([0, 60, 300, 600])
    for t in [60, 300]:
        ax.axvline(t, color="#9E9E9E", ls=":", lw=0.8, zorder=0)


def plot(out):
    style()
    ts = pd.read_csv(out / "window_temperature_timeseries.csv")
    fig, axes = plt.subplots(2, 2, figsize=(7.1, 4.65), sharex=True, layout="constrained")
    for col, rate in enumerate(RATES):
        for window in WINDOWS:
            g = ts[(ts.arm == "A11") & (ts.training_window_s == window) & (ts.rate == rate)]
            axes[0, col].plot(g.time_s, g.predicted_T_K, color=COLORS[window], ls=STYLES[window], label=f"{window} s fit")
            axes[1, col].plot(g.time_s, g.residual_T_K, color=COLORS[window], ls=STYLES[window])
        axes[0, col].plot(g.time_s, g.reference_T_K, color="#222222", ls=(0, (5, 2)), lw=1.1, label="Reference", zorder=5)
        axes[0, col].set_title(f"({chr(97+col)})  {rate}", loc="left")
        axes[1, col].set_title(f"({chr(99+col)})  Temperature residual", loc="left")
        axes[1, col].axhline(0, color="#666666", lw=0.6, zorder=0)
        for row in [0, 1]:
            time_axis(axes[row, col])
        axes[1, col].set_xlabel("Time (s)")
    axes[0, 0].set_ylabel("Temperature, $T$ (K)")
    axes[1, 0].set_ylabel("$T_{pred}-T_{ref}$ (K)")
    axes[0, 1].legend(frameon=False, loc="best", handlelength=2.8)
    finish(fig, out, "temperature_window_comparison")

    fig, axes = plt.subplots(4, 2, figsize=(7.1, 7.8), sharex=True, layout="constrained")
    for row, (arm, name) in enumerate(ARMS.items()):
        for col, rate in enumerate(RATES):
            ax = axes[row, col]
            for window in WINDOWS:
                g = ts[(ts.arm == arm) & (ts.training_window_s == window) & (ts.rate == rate)]
                ax.plot(g.time_s, g.predicted_T_K, color=COLORS[window], ls=STYLES[window], label=f"{window} s fit")
            ax.plot(g.time_s, g.reference_T_K, color="#222222", ls=(0, (5, 2)), lw=1.1, label="Reference", zorder=5)
            ax.set_title(f"({chr(97+2*row+col)})  {name}, {rate}", loc="left")
            ax.set_ylabel("$T$ (K)" if col == 0 else "")
            time_axis(ax)
            if row == 3:
                ax.set_xlabel("Time (s)")
    axes[0, 1].legend(frameon=False, loc="best", handlelength=2.8)
    finish(fig, out, "temperature_all_four_variants")

    cumulative = pd.read_csv(out / "temperature_cumulative_rmse.csv")
    fig, axes = plt.subplots(1, 2, figsize=(7.1, 2.65), layout="constrained")
    for ax, rate in zip(axes, RATES):
        for window in WINDOWS:
            g = cumulative[(cumulative.arm == "A11") & (cumulative.training_window_s == window) & (cumulative.rate == rate)]
            ax.plot(g.evaluation_horizon_s, g.cumulative_temperature_rmse_K, color=COLORS[window], ls=STYLES[window], label=f"{window} s fit")
        time_axis(ax)
        ax.set_title(rate, loc="left")
        ax.set_xlabel("Evaluation horizon (s)")
        ax.set_ylim(bottom=0)
    axes[0].set_ylabel("Temperature RMSE (K)")
    axes[1].legend(frameon=False, loc="best", handlelength=2.8)
    finish(fig, out, "temperature_error_vs_horizon")

    history = pd.read_csv(out / "window_optimization_history.csv")
    fig, axes = plt.subplots(1, 2, figsize=(7.1, 2.65), layout="constrained")
    for window in WINDOWS:
        g = history[(history.arm == "A11") & (history.window_s == window)].sort_values("round")
        axes[0].plot(g["round"], g.HV, color=COLORS[window], ls=STYLES[window], label=f"{window} s fit")
        axes[1].plot(g["round"], g.representative_T_K, color=COLORS[window], ls=STYLES[window])
    axes[0].set_ylabel("Normalized HV")
    axes[1].set_ylabel("Representative temperature RMSE (K)")
    for ax in axes:
        ax.set_xlabel("Sequential optimization round")
        ax.set_xlim(0, 50)
    axes[0].legend(frameon=False, loc="best", handlelength=2.8)
    finish(fig, out, "window_optimization_traces")


def write_report(out, relative, log, dynamics):
    interval = pd.read_csv(out / "temperature_interval_errors.csv")
    main = interval[(interval.arm == "A11") & (interval.interval_start_s == 0) & (interval.interval_end_s == 600)]
    common = main.groupby("training_window_s", sort=True).temperature_rmse_K.mean()
    text = """# 窗口温度曲线与参数恢复误差：备查材料

本轮只新增图、数据和可复算代码；未修改论文正文、既有图表或实验结果。
全部由已保存的实验输出提取，新增优化、DFN 仿真和 LLM 调用均为 0。

## 一、60、300、600 s 窗口的温度响应

来源为窗口预实验种子 872104，0.5C/1C 两倍率，观测间隔 10 s，50 轮序贯优化。
三组均采用归档中原有的代表解；统一绘制至 600 s，不重新选择参数。
60/300 s 组在各自窗口之后为外推，600 s 组的 0--600 s 全部为拟合范围。
完整逐秒曲线来自此前已完成的 common-horizon-verified 归档；统计 RMSE 仍使用原实验的每 10 s 观测网格。

- `temperature_window_comparison`：完整方法的温度响应与残差，按倍率分列。
- `temperature_error_vs_horizon`：同一代表解的累计温度 RMSE 随评价终点变化。
- `temperature_all_four_variants`：保留四个方法臂，供检查是否存在一致趋势。
- `window_optimization_traces`：原有优化轮数上的 HV 与代表解温度 RMSE，和物理时间轴区分。不同训练窗口对应不同拟合任务。

### 参考温度在 60 s 后是否仍变化

| Rate | T(0) / K | T(60) / K | T(300) / K | T(600) / K | T(600)-T(60) / K | 最后10 s平均变化率 / K s^-1 |
|---|---:|---:|---:|---:|---:|---:|
"""
    for _, r in dynamics.iterrows():
        text += (f"| {r.rate} | {r.initial_T_K:.6f} | {r.T_60_K:.6f} | {r.T_300_K:.6f} | {r.T_600_K:.6f} | "
                 f"{r.delta_T_60_600_K:.6f} | {r.backward10_dTdt_at_600_K_per_s:.8f} |\n")
    text += "\n60 s 之后的温度变化和残差应结合图直接查看，不能仅用各自窗口内 RMSE 较小判断热信息是否充分。\n\n"
    text += "从归档曲线看，60 s 时两倍率均未达到热稳态。0.5C 在 300 s 后的温升放缓，1C 在 600 s 时仍保持正温升速率。完整方法的 60 s 代表解在窗口外出现随时间变化的残差，尤其 0.5C 下的累计 RMSE 随评价终点继续增大。\n\n"
    text += "### 完整方法在统一 0--600 s 上的温度 RMSE\n\n"
    text += "| Training window / s | Rate-averaged temperature RMSE / K |\n|---|---:|\n"
    for window, value in common.items():
        text += f"| {window} | {value:.6f} |\n"
    text += "\n本种子的完整方法以 60 s 拟合时，统一 600 s 上的温度 RMSE 反而最低；这说明延长窗口没有在本次固定预算优化中稳定改善温度预测。热响应在 60 s 后继续演化，与 60 s 代表解仍可获得较低后段预测误差，是两个同时存在的实验现象。\n"
    text += """
该指标按原实验口径分别计算两倍率 RMSE 后取平均。分段误差详见 `temperature_interval_errors.csv`；
其中 (60,300]、(300,600] 和 (60,600] 均不重复计入左端点，0 起始区间包含 t=0。
参考参数 C_th/G_th=400 s 为热平衡方程的名义时间常数；实际温度轨迹仍受时变产热影响。
当前曲线可检验 60 s 后热响应和预测误差是否继续演化；六参数的唯一恢复需要结合参数恢复结果，不能由温度是否接近平稳单独判定。

## 二、六种方法的参数恢复

参考值 (0.5,0.5,1e-13,2e-13,40,0.1) 已与正式三倍率观测生成配置中两个通道的 known_parameters 逐一核对一致。
每种方法均使用既有完整 12 组记录。BO/LLMBO-MO 从正式实验 per_seed_metrics.csv 读取已存代表解；
其他四种方法由 summary.json 的 representative_id 定位原始评价记录，另核对其与原均衡权重选择规则一致。
全部 72 个向量的电压、温度 RMSE 与原 comparison-final.csv 对应记录一致。
代表解使用权重 (0.5,0.5)、尺度 (0.1 V,1 K) 和增广系数 0.05；没有按参考参数误差重新挑选。

每个运行、每个参数先计算 E_rel=100*abs(theta_hat/theta_ref-1)，再在运行之间取算术均值与样本 SD (ddof=1)。
扩散系数另计算 E_log=abs(log10(theta_hat/theta_ref))，单位为 decades，同样先逐次计算再统计；不是对均值参数取误差，也不是对平均百分比误差取对数。

### 绝对相对误差 / %，Mean +/- SD

""" + markdown_table(relative, PARAMETERS)
    text += "\n\n### 扩散系数绝对对数误差 / decades，Mean +/- SD\n\n" + markdown_table(log, PARAMETERS[2:4])
    text += "\n\n六种方法均存在较大的扩散系数恢复偏差，低电压、温度拟合误差没有同步转化为这两个参数的精确恢复。LLMBO-MO 的六项平均相对误差均低于基础 BO；负极扩散系数的平均对数误差在六法中最低。正极扩散系数的平均对数误差则为 JES-LB 最低（0.352），LLMBO-MO 接近（0.358）。其他方法在体积分数及热参数上各有优势，不能将响应空间中的方法排名直接用于参数恢复精度。\n"
    text += """

`selected_parameter_vectors.csv` 保留每次运行的参数估计、代表解编号、响应 RMSE 和来源；
`parameter_recovery_per_run.csv` 保留逐次逐参数参考值、估计值及两种误差。
`parameter_estimate_mean_sd.csv` 提供参数估计本身的均值与 SD；`parameter_recovery_tables.tex` 为待决定是否采用的三线表片段，尚未插入论文。

## 图注草稿

Temperature responses obtained from the archived balanced representatives fitted over 60, 300, and 600 s for seed 872104: (a,b) predicted and reference temperatures at 0.5C and 1C; (c,d) prediction residuals. Vertical dotted lines mark 60 and 300 s. Predictions beyond the corresponding fitting window are extrapolations.

Cumulative temperature RMSE evaluated on the original 10-s observation grid as the evaluation horizon increases, using the same archived representatives for all horizons.

## 数据与文件核验

源文件及 SHA-256 见 `source_manifest.json`；提取检查见 `extraction_checks.json`。
正文及原有图表的未改动检查见 `verification.json`。图均提供 PNG、PDF、SVG，未平滑、未补点、未重跑实验。

复算：`python prepare_evidence.py --workspace <原始研究工作区> --output <新目录>`。
仅从导出 CSV 重绘：`python prepare_evidence.py --from-export --output <本目录>`。

分析所需依赖：numpy、pandas、matplotlib。
"""
    (out / "核实结果与数据说明.md").write_text(text, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path)
    parser.add_argument("--output", type=Path, default=HERE)
    parser.add_argument("--from-export", action="store_true")
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    protected = {}
    if not args.from_export:
        workspace = args.workspace.resolve() if args.workspace else next(
            p for p in HERE.parents if (p / "server_setup_20261118").is_dir())
        for root in [workspace / "paper_energy", workspace / "LLMBO_Para/paper_energy"]:
            files = [root / "main.tex", root / "main.pdf", *root.glob("sections/*.tex"),
                     *(p for p in (root / "figures").rglob("*") if p.is_file())]
            protected.update({str(p): sha256(p) for p in files if p.exists()})
        extract(workspace, out)
    relative, log, dynamics = export_summaries(out)
    plot(out)
    write_report(out, relative, log, dynamics)
    assert all(sha256(p) == value for p, value in protected.items()), "Existing manuscript changed during preparation"
    save_json(out / "verification.json", dict(passed=True, manuscript_and_original_figures_unchanged=True if protected else "not checked in export-only mode",
        protected_file_count=len(protected), protected_file_sha256=protected,
        new_solver_calls=0, new_LLM_calls=0, statistics="Mean and sample SD, ddof=1",
        uncertainty="No uncertainty bands for the single-seed window pilot"))
    print(markdown_table(relative, PARAMETERS))
    print("\n" + markdown_table(log, PARAMETERS[2:4]))
    print("\n" + dynamics.to_string(index=False))
    print(f"\nSaved: {out}")


if __name__ == "__main__":
    main()
