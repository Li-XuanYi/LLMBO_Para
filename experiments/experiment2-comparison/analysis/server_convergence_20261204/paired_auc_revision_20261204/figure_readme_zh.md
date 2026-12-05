# 图表与结果说明

## 本图表达什么

图中选用全预算 HV-AUC（0–198 次 DFN 调用），而不是只看最后一次调用的 Final HV。HV-AUC 汇总搜索预算全过程的 Pareto 解集质量，更适合讨论“同等预算下，方法是否更早、持续地找到更好的解”。左侧色块是每个预先确定种子的配对差值 `LLMBO - comparator`，蓝色为 LLMBO 更高，橙色为比较方法更高；右侧同时展示逐种子差值、配对均值、95% 配对 bootstrap 区间及胜种子数。

主图保留全部 12 个种子，不根据结果筛选或删除种子。此前约定的 `993676、446704、245821` 可作为补充案例，但不应替代全种子结果；在这三个种子中，LLMBO 的 full-budget HV-AUC 均高于四个较强模型化基线（qLogEHVI、JES-LB、STAGE-BO、MOBO-OSD）。其中对四个基线的最小优势分别为：`446704: 0.0267`、`993676: 0.0391`、`245821: 0.0678`。`245821` 的优势较大，应避免只用它代表整体表现。

## 数据支持的结论

| 对照方法 | 平均配对差值 | LLMBO 胜种子 | Holm 校正 p 值 |
|---|---:|---:|---:|
| BO | 0.0433 | 12/12 | 0.0166 |
| NSGA-II | 0.0545 | 12/12 | 0.0166 |
| SMPSO | 0.0523 | 11/12 | 0.0215 |
| GDE3 | 0.0570 | 12/12 | 0.0166 |
| MOEA-D | 0.0600 | 12/12 | 0.0166 |
| qLogEHVI | 0.0205 | 9/12 | 0.2002 |
| JES-LB | 0.0221 | 9/12 | 0.2002 |
| STAGE-BO | 0.0188 | 10/12 | 0.2427 |
| MOBO-OSD | 0.0229 | 9/12 | 0.1772 |

对 BO 和经典进化基线，HV-AUC 优势经当前多重比较校正后仍显著；对 qLogEHVI、JES-LB、STAGE-BO 和 MOBO-OSD，样本均值方向有利于 LLMBO，但 Holm 校正后未达显著。因此论文可将结果解释为预算内累计搜索效率的优势趋势，不应写成 LLMBO 已显著优于所有先进 MOBO 基线。

也不能用本图推导最终拟合误差全面更优：Final HV 的总体均值最高者是 STAGE-BO，IGD+ 总体均值最低者也是 STAGE-BO。建议主文以 HV-AUC 讨论 anytime 效率，同时完整报告 Final HV、IGD+ 和逐种子数据。

## 曲线重合的代码核查

只读检查了服务器实验 2 文件 `/home/wang/kitty/LLMBO_Para/experiments/02_comparison/scripts/run_comparison.py`。入口代码将每个种子的 16 个冻结初始化样本（48 次 DFN 调用）作为所有方法共同的起点；随后每个方法再执行 50 次候选评价，因此 48 次预算之前的 HV 轨迹相同是配对实验的设计结果。归档轨迹显示 8 个外部基线在 48 次处仍完全相同，并从第 51 次调用开始出现分歧。

轨迹缓存按方法名和种子分别读取；96 条外部基线 summary 的预算网格、单调性、方法/种子唯一性和最终 HV 均通过检查，并与正式汇总 CSV 的端点一致。没有发现把不同方法映射成同一曲线的绘图错误。该核对针对共享初始化和曲线映射，不等同于对每个优化器实现进行完整的独立数学审计。

## 文件

- `paired_full_budget_hv_auc_12_seeds.png`：快速预览
- `paired_full_budget_hv_auc_12_seeds.pdf`：矢量图
- `paired_full_budget_hv_auc_12_seeds.svg`：矢量图
- `per_seed_hv_auc_advantages.csv`：108 个逐种子配对差值
- `paired_hv_auc_summary.csv`：均值差、bootstrap 区间、胜负数和校正 p 值
- `build_paired_auc_figure.py`：可复算作图脚本
- `figure_audit.json`：输入哈希与审计摘要
