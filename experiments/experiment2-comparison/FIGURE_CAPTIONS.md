# Experiment 2 comparison: figure captions

## 最终选用：全预算 HV-AUC 箱型图

**中文图注：** 六种方法在全部 12 个配对优化种子上的全预算 HV-AUC。各方法在统一的 198 次倍率级 DFN 调用预算下辨识同一固定无噪声电热模型任务，工况为 0.5C、1C、2C，各 60 s。HV 使用共同参考点（100 mV，1 K）；HV-AUC 为预算 0–198 内累计非支配前沿 HV 的归一化阶梯积分，越大越好。箱体为四分位区间，横线为中位数，须线延伸至 1.5 IQR 范围内的最远观测，散点显示全部种子，菱形表示样本均值。未剔除观测。

**English caption:** Full-budget HV-AUC across 12 paired optimization seeds for six methods. Each method is evaluated on the same fixed, noise-free electrothermal identification task at 0.5C, 1C, and 2C over a 60 s observation window per rate, with a common budget of 198 rate-level DFN calls. HV uses the fixed reference point (100 mV, 1 K). HV-AUC is the normalized step-function integral of the cumulative nondominated-set HV over the full budget; larger values are better. Boxes show the interquartile range, horizontal lines the medians, whiskers the most extreme observations within 1.5 IQR, dots all individual seeds, and diamonds the sample means. All observations are retained.

文件：[PNG](figures/selected/experiment2-comparison-full-budget-hv-auc-boxplot.png) / [PDF](figures/selected/experiment2-comparison-full-budget-hv-auc-boxplot.pdf)。

## 已选线性收敛案例图

**中文图注：** 六种方法在种子 245821、446704、673607 和 993676 上的累计 HV 随 DFN 调用数的变化。主线为四个种子的均值，阴影为 ±1 标准误，展示预算 48–198。四个种子根据已观察到的表现选作典型案例；该图不替代全部 12 种子的总体比较。共同 HV 参考点为（100 mV，1 K）。

**English caption:** Cumulative HV versus the number of rate-level DFN calls for six methods on seeds 245821, 446704, 673607, and 993676. Lines show the across-seed means and shaded bands denote one standard error over calls 48–198. These four seeds were selected after observing the outcomes as illustrative cases; aggregate comparisons use all 12 seeds. The common HV reference point is (100 mV, 1 K).

文件：[PNG](figures/selected/experiment2-comparison-cumulative-hv-case4.png) / [PDF](figures/selected/experiment2-comparison-cumulative-hv-case4.pdf)。

## 三种子结果表

**中文表注：** 六种方法在事后选定种子 993676、446704 和 245821 上的均值 ± 样本标准差（各方法 n=3）。Final HV 与 HV-AUC 越大越好，IGD+ 与代表解的电压/温度 RMSE 越小越好。代表解通过同一个固定平衡标量化规则选择。该表用于案例说明，完整 12 种子结果另行报告。

文件：[三种子均值表](results/experiment2-comparison-three-seed-summary.md)。
