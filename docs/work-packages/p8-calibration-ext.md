# P8 校准扩展

2026-11-30 · 基线 `6ee89a6` · `codex/p0-governance`

## G0 与规划来源

用户要求接回右侧 Claude，由 Claude 规划后继续。原会话第 107 条为 Codex 交接，第 108 条为 Claude Sonnet 5.5 Medium 的完整回复。第 108 条于本轮读完，随后网页提示免费额度恢复时间为 20:00。Claude 的此前方案和已验收的临时规划试点分别保留原来源。[Claude 原会话](https://claude.ai/chat/54ab7bfe-2bca-4714-9759-e3ae3e5474e7) · [前轮试点](p8-calibration.md) · [用户已批准的校准方向](../decisions/0008-e1-e2-calibration.md)

## G1 审查与本次派发范围

Claude 提议先验证历史 R0，再实现设备窗口和人员相关的不可行证书，之后恢复 R1–R3 的资源约束并逐步扩展至 S1、S2。总设计师先批准其中可独立验收的两项：**R0 构造重放及证据审计，资源容量与最早完成的不可行证书**。这两项为后续约束梯度提供可重复的输入核验和失败归因。[Claude 方案全文](../agents/prompts/p8-calibration-ext-claude.v001.md) · [冻结派发](../agents/prompts/p8-calibration-ext-dispatch.v001.md)

- 利用率目标继续使用已批准的处理量除以净开放容量。同步计算含准备时长的设备占用量。Claude 提议的占用率校准目标留待正式样本协议裁决。
- 历史只有种子 0 的 S/M/L 三个 R0 输入。逐字节重放只比较这三个已保存输入，并用同一次历史 CP-SAT 基准重算九个 E2 事件。新种子与八线程重新求解的结果各自保留出处。
- 历史构造阶段按当时流程标记 `partial`，配套方法运行标记 `completed`。审计识别这一已记录的阶段组合，核对覆盖、manifest、证据哈希、独立校验与配对。
- 采用仓库现有 `experiments.methods` 单文件、`Case`、`ResultRow` 与 `direct_affected`。方法行不引入 Claude 历史版的另一套 schema。证书不调用求解器，重复 setup 映射按实际校验语义处理。
- 高负载重度事件的正式纳入规则、CP-SAT 作为见证搜索工具、新校准族的截止定义进入相应阶段再裁决。本次推导和历史重放无需这些取值。

总设计师持有工作包、来源归档、进度和 Git。资源诊断与历史重放分别由 `/root/cal_ext_resources` 和 `/root/cal_ext_replay` 执行，独立审查由 `/root/cal_ext_review` 负责。三者的实际配置均为 `gpt-6.1-terra/high/fork_turns=none`。

## 原始矩阵诊断

对原配置重新生成 810 份初排输入，逐一核对上次审计保存的输入哈希。补充设备与人员容量下界、最早可完成时刻传播后，已有不可行证据的实例由 565 个增至 595 个。新证书涉及 29 个存在人员容量或技能缺口的实例，其中 3 个也触发设备容量不足。另有 1 个仅触发最早完成时刻证书。

| 规模 | 输入数 | 原有证据 | 合计有证据 | 新增 |
| --- | ---: | ---: | ---: | ---: |
| 小 | 270 | 206 | 209 | 3 |
| 中 | 270 | 195 | 206 | 11 |
| 大 | 270 | 164 | 180 | 16 |
| 合计 | 810 | 565 | 595 | 30 |

另逐份对照原离线运行保存的 66 个 E1 CP-SAT 计划。输入哈希均匹配，独立校验全部通过，均未触发已汇总的不可行证据。未触发必要条件证书的样本仍需可行见证或实际求解。原矩阵诊断只读原配置，停用窗口的阈值和兼容任务上界沿用前轮的审计结论。

在仓库根目录运行以下命令。输出和探针源码保存在本地 ArtifactStore 运行 `p8_calibration_resource_probe/20261130-073327_6ee89a6_offline`，含 `summary.json`、`proofs.json` 和 `plan-crosscheck.json`。[资源诊断交接](../agents/handoffs/p8-calibration-ext-resources.md)

```powershell
$env:PYTHONPATH='src;.'
.venv/Scripts/python.exe artifacts/tmp/p8-calibration-next/probe_resources.py
```

## G2 历史重放与 G3 独立复验

历史种子 0 的 S/M/L 三份实例与已存档案逐字节一致，9 个停用事件和恢复见证复现，33 个原方法计划通过独立校验，B2–M 有效配对 9/9。处理工作量和净开放容量为 150/250、480/800、1200/2000。审计读取历史保存的 CP-SAT 基准和方法计划，并重新核对数据、规则与指标。运行 `e1-e2-calibration-audit/20261130-073421_6ee89a6_replay` 记录两份输入 manifest、各原始文件和实例等语义哈希。[重放交接](../agents/handoffs/p8-calibration-ext-replay.md)

独立 G3 初审发现，合法空白造成的实例字节不符、方法档案声明的构造来源不匹配均不能被原实现拒绝。返工后两种篡改均被拒绝，方法记录还须明确为离线。独立复验用原始历史运行和临时合成档案得出 ACCEPT。人员证书另外与 1,024 组独立穷举对照，306 个可行例中未发现证书冲突。审计可用于显式指定的历史运行，字节哈希随运行记录保存。[G3 记录](../agents/handoffs/p8-calibration-ext-review.md)

全仓检查发现两处测试导入和一处状态类型标注问题并完成修正。最终 `\.venv\Scripts\python.exe tools/check.py` 退出 0，1175 项测试通过，1 项既有 Windows 符号链接测试跳过，256 个文件通过 Ruff 格式与 mypy，布局、导入边界及设计原文校验均通过。

## 后续验证边界

本包的 G4 为 N/A，因为实现只复核已批准的试点、为原始输入增加数学证书。后续从 60% 处理利用率开始，依次验证设备准备时长、日历、人员技能与可用性，每步保留参考可行证据和失败归因。资源约束覆盖后再验证 80% 和 95% 等组合。涉及正式配对的纳入规则、评估所用负载定义和新截止期公式，进入相应工作包时分别裁决。

## G5 同步回执

2026-11-30，提交 `05bc50659cd35bd3b00cac4d6ed8bcede9e61fcf` 由 chm 创建，经 cc703 普通推送到 `origin/codex/p0-governance`。`git ls-remote` 核验集成分支一致，远端 main 为 `40cdafd47c66d3dd075d16a81d004eee088b97ab`。本首包 ACCEPTED。

在上述干净提交上复验得到 `e1-e2-calibration-audit/20261130-074144_05bc506_replay` 和 `p8_calibration_resource_probe/20261130-074144_05bc506_offline`。两份 manifest 均记录上述提交且 `git.dirty=false`，汇总重现历史三规模、9 个事件、33 条记录和 9 组配对，以及原 810 个样本的 595 个不可行证据和 66 份有效计划交叉检查。运行产物留在本地 ArtifactStore。
