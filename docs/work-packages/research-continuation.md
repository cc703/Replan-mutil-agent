# 研究续作与虚拟实验室恢复

建立于 2026-12-30，更新于 2027-01-01。状态 IN-PROGRESS。集成基线 `07de9d5b8fd50c7c26c2d03f51aed55c0959881a`。本页为执行记录，不发布研究结果。

## G0 和 G1

已核对设计原文及项目进度。用户要求按前次后续建议制定计划并执行。Claude 当前不可用，沿用项目授权例外，temp 规划，root 已审查通过 [v001 完整计划与提示词](../agents/prompts/research-continuation-temp.v001.md)。规划实际为 gpt-6-astra/high，实施与独立审查子智能体使用 gpt-6.1-terra/high，均为 fork_turns=none。root 负责运行、来源核对、集成、复核、进度与 Git。此前工作台改版和本地未提交实验文件均保留。

主线以 [校准 ADR](../decisions/0008-e1-e2-calibration.md) 为准。`controlled_overlay_v1` 的参考截止倍率为 13/4、5/2、7/4。[历史生成方案](../decisions/0008-research-feasible-baselines.md) 同号但有不同的数据生成与截止期定义。`constructive_v1` 的审计和冒烟只在独立目录执行，不能填入主线分母。

| 顺序 | 交付与执行人 | 当前检查点 |
| --- | --- | --- |
| A | legacyproducer、legacyconsumer 依据 [旧方案](../agents/prompts/research-baselines-temp-plan.v001.md) 完善历史包 | [历史包隔离交接](../agents/handoffs/research-continuation-legacy.md)记录 810 组 v1/v2 物理一致性比对、延期事件重试修复及 E3 重放。仅缺陷子包通过，原完整验收未完成 |
| B | root 用干净基线重建 63 个旧坐标 | S0 取 R3 的 9 个，S1 取 18 个，S2 取 36 个。三个新审计均通过，见[运行记录](../agents/handoffs/research-continuation-rebuild.md) |
| C | matrix 生成，matrixaudit 另写审计，root 执行分片 | [分片记录](../agents/handoffs/research-continuation-efficiency.md)覆盖 594/810 个组合和 1782/2430 个位置。C3 小、中规模已逐片审计，大规模 seed 6–29 在跑。全批和最终复核待完成 |
| D | 正式三次方法对照 | [入口复核](../agents/handoffs/research-continuation-method-review.md)已修复全局缺口拦截。正式冻结和运行次数均为零。全部来源重审和预算复核后先跑 seed 3 |
| E | root 取回 P9，独立核对 | [隔离副本](../agents/handoffs/research-continuation-p9-recovery.md)找回 33 个文件，另生成 7 个。独立功能审查 REWORK，保留恢复候选，与新工作台隔离 |

各包 G2/G3 分开登记。C 只新增 `experiments/calibration/matrix_*.py`、相应配置和测试。D 仅读经审核、无构造和恢复见证的输入。生成端与审计端分别写各自模块、测试和交接。B/E 只在隔离目录和交接内操作。所有运行证据保留在忽略的 artifacts 下，版本化程序不依赖临时文件。变更范围以计划白名单为限。

## 2027-01-01 检查点

G1 批处理增量沿用[受控提速方案](../agents/prompts/research-continuation-efficiency-temp.v001.md)。新事件重放探针没有接入生成或审计。正在执行的批次早于只读镜像返工，已完成的逐片记录只作进度追踪。修正后的读取入口抽验旧来源、C0 和 C3 的 108 个组合通过。[矩阵独立复审](../agents/handoffs/research-continuation-matrix-review.md)和方法复审只涵盖已检查的工程路径。

截至北京时间 16 时 37 分，489 个初排通过，96 个已证初排不可行，9 个未构造。933 个事件有恢复见证。当前 216 个待审计组合对应 648 个事件位置，不能并入正式运行。下一步核对大规模分片最终状态和时耗，选取各片唯一有效版本，完成全来源重审。原始失败、缺口和阶段耗时均须单列。

## 同步记录

2027-01-01，历史构造及重试修复 `4c6dcee`、校准与审计入口 `6e4fc19` 已推送至 `codex/p0-governance` 并核对远端提交。工程交付范围、独立复审与尚未完成的实验见[项目进度](../progress/PROGRESS.md)。P9 恢复材料仅同步审查与来源说明。

## 判定和后续

- 保留所有失败、超时和未构造位置。只有实际构造的事件进入相应恢复率，另列总注册量和缺口。单一窗口无解、全类条件证明和未找到见证分别统计。
- D 的尝试数量为 6I + 9R。I 是 E1 实际可运行输入数，R 是有独立见证的 E2 事件数。认证初排不充当正式重复。配对质量按相同输入和重复编号汇总，另报排除与方法失败。
- E3–E5 的正式运行、付费模型、D7 人工评测、业务规则调整以及论文发布未列入本轮执行。先收口离线证据及独立核验，再决定依赖项。
- G4 既定工程细化沿用用户委托。涉及新业务含义、变更实验协议时单独裁决。G5 需独立审查、统一回归与账号作者核验，运行目录及未核实的恢复候选不进入提交。
