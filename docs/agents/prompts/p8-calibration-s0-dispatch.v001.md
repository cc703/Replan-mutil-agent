# P8 资源梯度实际派发 v001

2026-11-30 · 基线 `4f3bacc` · 工作目录 `D:\Default\Replan-mutil agent`。实施专项均使用 `gpt-6.1-terra/high/fork_turns=none`。[冻结规划的共同规则和完整 A/B/G3 提示词](p8-calibration-s0-temp.v001.md) · [G1 审查](../../work-packages/p8-calibration-s0.md)

## 构造

`/root/s0_construct` 按完整 A 提示词执行。先将 `s0_schema.py` 的公共签名、索引和文件路径告知认证及审计专项，再完成真实 build。交接中分别登记直接替换诊断与双区域受控构造。生成运行后立刻移交实际路径，两个下游专项复用同一份已登记产物。A 独占 schema、配置和构造文件，并保留旧重放入口。

## 认证与方法运行

`/root/s0_certify` 负责 B 的真实初排、停用认证和方法进程。独占 `s0_events.py`、`s0_certify.py`、`s0_methods.py`、相应事件、认证、方法、防泄露测试和 `p8-calibration-s0-certify.md` 交接。与审计专项冻结认证索引与干净 Case 的哈希结构。A 交付后先跑真实认证，R3 的方法共用首次初排与事件。阶段预算以 build manifest 的开始时间为起点，不由每个进程重新开始。

## 离线审计与汇总

`/root/s0_audit` 是离线审计实施者。独占 `s0_audit.py`、`s0_report.py`、`test_s0_audit.py` 和 `docs/agents/handoffs/p8-calibration-s0-audit.md`。先读旧审计、ArtifactStore、P8 指标和校验，通过可移植合成夹具与构造、认证并行。审计只读显式产物路径，重算预登记集合、净容量和准备时长、来源日历与人员、原截止规则、基准、实际停用影响、恢复和方法计划、完整配对及未决分母。对配置、来源、证据字节、索引、方法结果篡改必须失败。保留真实审计路径和覆盖汇总，披露任何尚需独立验证的边界。

## 联合验收

三个专项仅写各自白名单，运行定向测试、Ruff、格式和 `mypy --explicit-package-bases`。总设计师核实实际运行后依冻结规划安排单独 G3，负责全仓检查、进度和普通 Git 同步。运行产物经 ArtifactStore 保存，测试夹具无需已存在的历史运行。

## 续作的写入移交

为配合两个阶段的交付，总设计师从构造专项接手 `s0_config.py`、`s0_calendar.py`、`s0_v1.yaml` 及其定向测试，从认证专项接手 `s0_methods.py`、方法测试与防泄露测试。构造专项提交 schema、参考排程、实例构造与 build 的交接，认证专项提交初排和停用认证的交接。离线审计专项额外持有 `s0_audit_cases.py`，用于拆出构造核查。方法适配器只读取认证运行中的 `method_inputs/`、运行清单和配置。该目录的 `provenance.json` 绑定输入索引原始字节哈希，完整认证索引独立记录同一哈希供审计。
