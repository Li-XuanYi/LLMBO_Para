# Appendix A 修订与一致性核对

日期：2026-12-06。正文附录为 `sections/appendix_a.tex`。

## 修改前后

| 项目 | 原有问题 | 本次处理 |
|---|---|---|
| WarmStart 版本 | 展示普通 WarmStart 文件，未对应实验 worker 的 candidate-only 入口 | 改为完整展示冻结的 `warm_start_candidates_electrothermal.txt` |
| Regional Guidance | 只有提示词，缺少接口定义 | 完整保留冻结的 `region_preference_lgbo_v2_electrothermal.txt`，补齐上下文与输出契约 |
| 静态与动态信息 | 参数边界、倍率和历史记录的来源不清晰 | 分开说明静态指令、运行时字段、response contract 与 host 校验 |
| 请求绑定 | 容易把两阶段均描述成回传 request_id | WarmStart 由 host 绑定；区域建议必须回传当前 64 位十六进制 SHA-256 字符串 |
| JSON Schema | 正文未展示真实结构 | 从真实归档请求提取两个完整 schema；区域 digest 仅替换为明确标注的占位符 |
| 参数与数学定义 | 缺少统一映射 | 明确六参数顺序、前两维线性/后四维 log10、固定尺度 [0.1,1]、零理想点和增强系数 0.05 |
| 残差 | 缺少符号和采样定义 | 明确 prediction minus observation、初始/后续残差与最多八个展示采样点 |
| 校验和回退 | 未区分模型拒答、无效建议与网络错误 | 分别说明数值/结构/身份校验、kind:none、普通 EI 回退及 campaign transport 重试 |
| 观测来源 | 旧提示词可能造成 measured objective pairs 歧义 | 实际 candidate-only 提示词使用 complete true objective pairs；外围说明明确为仿真所得误差 |
| 历史任务提醒 | 容易把编辑后的提示词冒充实际实验版本 | 冻结原文保留实际的旧任务隔离提醒；没有润色或替换已执行的提示词 |
| 排版 | 长字段在双栏中易造成大间距 | 附录说明采用左对齐，提示词与 schema 使用可自动换行的等宽 listings |

## 冻结版本检查

`audit_appendix_interfaces.py` 已核对最终三倍率 protocol 的 14 个源码 SHA-256。
后端实验设计的 source fingerprint 与该 protocol 相同：

`0fb9366d594bf5a1aa7e943173ee88dc23e46d0f2a818bb83c75381d2da091e2`

| 文件 | SHA-256 |
|---|---|
| `warm_start_candidates_electrothermal.txt` | `8490142dfa3005fac2b0683109138fee08a25e052d7ada88b160d6d63c93c23f` |
| `region_preference_lgbo_v2_electrothermal.txt` | `1ac26c3de5301821e89ef463e03f52f30fa05cf662a98d6a4349020a9c841e74` |

附录通过 `lstinputlisting` 直接读取上述冻结文件，没有复制后再人工编辑。
真实 HTTP 归档的 system message 均等于静态提示词加 JSON-mode 通用指令：

`Return exactly one JSON object matching the supplied response contract.`

核对结果与 schema 哈希保存在 `consistency_check.json`。运行时请求曾记录两个倍率，
这里只用它们验证静态文本和接口，未把该动态 payload 当作最终三倍率实验。

## Schema 与代码对应

以下路径相对 `evidence/method_snapshot/frozen_f1101/`。

| 附录内容 | 真实实现 |
|---|---|
| WarmStart payload、candidate-only schema | `src/llmbo_para/electrothermal_payloads.py:86` |
| WarmStart request 绑定与逐候选解码 | `src/llmbo_para/electrothermal_warmstart_wire.py:63`、`:113` |
| Region runtime context 和变换 | `src/llmbo_para/electrothermal_payloads.py:110`、`:153`、`:160` |
| 区域 oneOf schema、digest 和 wire request | `src/llmbo_para/electrothermal_lgbo_wire.py:14`、`:26`、`:34` |
| 区域解码与上下界/confidence 校验 | `src/llmbo_para/electrothermal_lgbo_wire.py:46`、`src/llmbo_para/electrothermal_lgbo.py:36` |
| 有界 posterior mean tilt 与退化回退 | `src/llmbo_para/electrothermal_lgbo.py:71`、`:100` |
| 候选池 16 选 8、请求和候选处理上限 | `scripts/et_factorial_worker.py:14`、`:73` |
| campaign 重试 | 工作区 `experiments/03_llm_comparison/scripts/transport.py:35`、`:79` |

WarmStart 输出只有 candidates；没有新增 request_id 字段。区域输出为
`request_id` 和 `region`，后者为 `kind:none` 或带 lb、ub、confidence 的 `kind:region`。
lb/ub 均为六维 [0,1] 数值数组，host 严格要求每维 lb < ub；confidence 为 [0,1] 数值，
布尔值不作为数值接受。JSON 键顺序和缩进仅为排版调整，不改变字段、类型与取值约束。

## 单独保留的待核对事项

1. Section 4 写有 180 s timeout；后端 design/transport 给出每次 attempt 300 s。
   本次没有更改第四节实验设置，附录仅描述真实重试机制，没有将二者强行统一。
2. Section 4 及既有结果锁中同时存在 12-run 分布、3-run 汇总与 4-run 轨迹。
   本次没有变动其数据、图形、运行集合或样本规模文字。
3. 既有 Word 消融表与 raw 方法列映射差异仍按 `sections/04_author_checks.md`
   单独记录。结论按用户给定原文保留；未借文献或附录修订替换实验数字。
4. 为保证可复现，冻结提示词中的旧任务隔离语句仍原样显示。若今后清理该提示词，
   应保存为新版本，不能追溯替换本次实验提示词。

未发现缺失的 schema；本次未修改科学源码、真实 prompt、API 输出格式或优化行为。
