# Experiment 2: comparison

实验 2 对比实验完整归档，更新于 **2026-12-05**。本目录集中保存正式结果、逐次评价记录、实验过程、代码与配置、统计分析和全部已绘制图表。

正式面板共 **10 种方法 × 12 个种子 = 120 条最终结果**。其中 BO 和本文完整框架沿用已完成的历史归档，8 个外部基线在服务器实验 2 中运行完成。当前论文展示保留 **LLMBO、BO、qLogEHVI、JES-LB、STAGE-BO、MOBO-OSD** 六种方法；其余方法的原始结果和图表一并保存。

## 快速入口

| 内容 | 位置 |
|---|---|
| 总体实验过程、设置、结果与解释 | [SUMMARY.md](SUMMARY.md) |
| 全部图片索引，包括历史版、全部方法版及敏感性图 | [FIGURE_INDEX.md](FIGURE_INDEX.md) |
| 10 方法、12 种子的全部八项指标 | [完整逐种子 CSV](results/experiment2-comparison-all-methods-per-seed.csv) |
| 当前保留的 6 方法、12 种子数据 | [六方法逐种子 CSV](results/experiment2-comparison-core6-per-seed.csv) |
| 6 方法的完整 12 种子均值与样本标准差 | [完整样本汇总 CSV](results/experiment2-comparison-core6-12seed-summary.csv) |
| 此前确定的 3 个种子均值表 | [三种子案例汇总表](results/experiment2-comparison-three-seed-summary.md) |
| 所有方法的逐预算 HV 轨迹，8,040 行 | [过程轨迹 CSV](analysis/server_convergence_20261204/combined_12seed_convergence/raw_hv_trajectories_12seeds.csv) |
| 服务器逐次评价、日志、配置、预检与恢复记录 | [服务器快照](process/server-snapshot/) |
| 本面板复用的 BO、LLMBO 候选历史 | [复用历史 CSV](process/experiment2-comparison-reused-candidate-history.csv) |
| 最终状态与经验 IGD+ 参考前沿 | [status.json](process/server-snapshot/raw/formal-comparison/main-panel-20261121/status.json)、[参考集](analysis/source/igd-plus-reference.json) |
| 完整性检查与逐文件 SHA-256 | [完整性报告](provenance/experiment2-comparison-integrity.json)、[文件校验表](provenance/experiment2-comparison-sha256.csv) |

## 最终选用图表

**全预算 HV-AUC 箱型图**：6 种方法、全部 12 个种子，无剔除。散点为单个种子，箱内横线为中位数，菱形为均值。全预算口径为 `0–198` 次倍率级 DFN 调用。

![Full-budget HV-AUC](figures/selected/experiment2-comparison-full-budget-hv-auc-boxplot.png)

[矢量 PDF](figures/selected/experiment2-comparison-full-budget-hv-auc-boxplot.pdf)

此前选定的**线性 Cumulative HV 收敛图**另作典型过程展示：种子 `245821、446704、673607、993676`，曲线为均值，阴影为 **± SEM**，显示预算 `48–198`。这四个种子是按已有结果选定的案例，与上述 12 种子总体分布、下述三种子表属于不同样本范围。

![Cumulative HV case comparison](figures/selected/experiment2-comparison-cumulative-hv-case4.png)

[矢量 PDF](figures/selected/experiment2-comparison-cumulative-hv-case4.pdf) · [图注与口径](FIGURE_CAPTIONS.md)

## 核心结果

在完整 12 种子样本中，LLMBO 的平均全预算 HV-AUC 为 **0.9243 ± 0.0253**，六方法中最高；STAGE-BO 为 **0.9055 ± 0.0163**，BO 为 **0.8809 ± 0.0139**。这支持讨论相同仿真预算下的累计搜索质量。Final HV 与 IGD+ 的总体最佳均值属于 STAGE-BO，电压 RMSE 的总体最佳均值属于 MOBO-OSD，因此本归档不将结果解释为本文方法在所有指标上全面领先。

此前选定的三种子表使用 `993676、446704、245821`，保留 Final HV、全预算 HV-AUC、IGD+、电压 RMSE 和温度 RMSE，报告均值 ± 样本标准差。该表用于案例比较；总体结果以全部 12 种子为准。

## 离线核对与复画

在本目录运行以下命令，仅核对归档，不启动 DFN、不调用 LLM API：

```bash
python scripts/verify_archive.py
```

安装本地分析依赖后，可以使用已归档的数据重画箱型图或完整 12 种子收敛候选图：

```bash
python -m pip install -r requirements-analysis.txt
python analysis/build_core6_boxplots.py
python analysis/server_convergence_20261204/clean_figures_20261204/plot_clean_candidates.py
```

历史脚本保留原始文件名及运行时路径，部分服务器提取脚本需要原来的目录布局和解释器，不能直接当作一个全新仿真的安装入口。详细环境清单在 `process/server-snapshot/provenance/`；上游提交在服务器 `experiment.json` 和预检说明中。未打包虚拟环境、依赖二进制或上游第三方仓库。

## 归档说明

- `analysis/` 保留原本地结果目录结构，包括所有已经绘制的 PNG、PDF、SVG、分析脚本、审计报告和候选版本；[图表索引](FIGURE_INDEX.md) 可逐项浏览。
- `figures/selected/` 为最终选用图表的规范命名副本，未重新计算或更改图形内容。
- `process/server-snapshot/` 是服务器 **实验 2** 的只读快照，保存小测试、正式队列、历史错误和恢复证据。快照中早期 `README.md` 和 `experiment.json` 的“尚未正式运行”等字段是历史记录，最终完成状态以队列 `status.json` 和 `comparison-final.csv` 为准。
- `process/experiment2-comparison-reused-candidate-history.csv` 从已有本地归档中仅抽取本面板 12 个种子的 A00/A11 候选记录，补齐 BO、LLMBO 的参数及双目标过程；原运行指标副本另行保存，其中旧 IGD/IGD+ 不作为本面板结果，统一参考集重算值以正式 CSV 为准。
- 历史报告中的“异常种子”可能实际指表现不佳。没有证实数据损坏或运行失败的种子仍保留在完整 12 种子统计中。按表现筛选的案例图和删高值敏感性图不能替代总体结论。
- 本次只归档既有实验，不重跑实验，不修改服务器源码或其他实验目录。上传副本的凭据处理记录见 [redactions.json](provenance/experiment2-comparison-redactions.json)。
