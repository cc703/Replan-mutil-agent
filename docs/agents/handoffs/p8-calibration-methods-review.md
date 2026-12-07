# P8 校准方法独立 G3 审查

结论：REWORK（审查未完成）。审查角色 `/root/methods_review`，派发参数 `gpt-6.2-sol / low / fork_turns=none`。仅针对本批小样本证据，不代表正式研究结论。

## 已核验

- `python tools/verify_source.py` 全部 PASS。
- 对 `20261207-020924_3c04da0_methods` 的 coverage 与原始 CSV 独立脚本逐条重算全部 990 条配对报告的 eligible、pairs、excluded 总数，差异 0；按条件和方法、实际 input/event hash、双方 valid 与指标非空计算。输入 hash 覆盖实例、基准 assignments、context、params，事件 hash 单独计算。
- CSV 455 行：CP-SAT 49、EDD 49、B2/B3/M 各 119；valid 455。事件 162：ACCEPTED 119、CLASS_HIT_NO_WITNESS 15、CLASS_HIT_EVENT_CERT_INFEASIBLE 8、NOT_APPLICABLE_INIT 15、CLASS_PROVEN_NONRECOVERABLE_CONDITIONAL 5。未接受的 43 行未并入方法尝试。
- 方法相关四组 pytest：10 passed（1.12s）。实际负面测试包含已登记文件字节篡改、未登记链接、路径逃逸、重复来源身份、CP UNKNOWN 后 EDD 异常仍登记，以及缺首次结果仍生成 EDD job；另有合成条件隔离和失败/缺失配对检查。
- 阅读 `method_audit.audit`：其逐条核对来源到导出、输入和事件、首次 CP 原始结果、每条输出的独立 validate 与 measure、CSV 和 pending；父角色提供 G2 真数据全链重放退出 0 的证据。本审查没有独立重跑该耗时链，不能将其冒称独立 G3 运行。

## 阻塞及后续

1. `method_audit.audit` 不校验已归档 coverage/pairing 报告、既有统计报告和图表是否由已验 CSV 正确生成；不能单凭 G2 成功宣称报告全链已验。上述独立重算只覆盖配对总数，尚未逐项核对 attempted、valid、排除原因、统计输出及图表与 CSV 的数值一致性。
2. 尚未完成所有指定实际负面探针：删除失败行、向导出 metadata 注入 witness、预算耗尽 pending，以及三类方法失败的完整覆盖。现有单元测试不能替代这些探针。
3. 全部接受计划的独立重验及逐格来源、事件、parent/context 的真数据全链审查尚需本审查角色独立执行并记录命令结果；现仅有 G2 证据与代码阅读。

完成上述检查后重新出具 G3；不得将此记录作为 ACCEPT。未提交、未推送。

## 补充复核

990 条配对报告中，所有 attempted 和 valid 数均等于 eligible；219 条含排除的记录仅为 `metric_missing`，结合逐条按 CSV 指标非空独立计算的 pairs 与 excluded 数，原因及数量一致。图表抽验 e1-001、e2-001：分别依据 CSV 重算各方法平均加权延期与 n，各 SVG 标签均为 0.00、n=3，一致（仅抽验该指标）。

报告自动重算未被 G1 明确要求作为审计器功能；这一观察本身不构成代码返工依据。当前 REWORK 表示 G3 证据未完成，非判定已发现实现缺陷。独立真实数据 method_audit 已启动，待结果。

## 独立真数据全链重放

使用 `.venv\Scripts\python.exe -m experiments.calibration.method_audit`，显式传入 S0 `20261201-014417_4f3bacc_build`、S1 `20261201-023427_40b7f50_build`、S2 `20261203-015319_ea9f6da_build`、导出 `20261207-020145_3c04da0_export`、方法 `20261207-020924_3c04da0_methods`，退出码 0：cells 54、jobs 455、attempted 455、pending 0、statuses ok 455。此执行逐条重建来源、逐个校验所有计划并重算行；更正前文“没有独立重跑”的当时状态。

其余未完成的指定负面探针仍为 G3 未完成原因，尤其真实归档失败行删除、witness 注入和预算耗尽；不得误记为已经运行或已经通过。

## 补充负面探针

以真实导出作只读输入，在 `_read` 返回值中注入 `metadata.witness`（其余不变），`jobs_for` 抛出 `unexpected initial metadata or parameters`。在系统临时目录复制输入，patch 时钟为预算后、只安排一项 EDD，输出 manifest `partial`、pending 1、rows 0，mock 方法确保未被调用；不修改真实归档。首次该探针因临时目录不在 Git 仓库报 `Git evidence unavailable`，补充 patch Git 元数据后如上通过。

以一个真实 E2 输入在隔离临时运行注入三种不同方法结果：B2 no_plan、B3 抛异常、M 返回在扰动后无效的原基准计划；三行均保留，分别为 `no_plan/valid=None`、`error/valid=None`、`ok/valid=False`。这是合成失败，不改变真运行。

在真实全链审计的内存读取结果中移除一条已登记方法行（真实行状态为 ok），其余不变；审计拒绝 `attempts and pending do not cover jobs`。结合上面的合成失败行保留测试和覆盖检查按 job key 而非状态执行的代码，支持失败行被删同样无法通过；本次并未将真实行伪造为失败行。

## 最终结论

ACCEPT：前文 REWORK 为中间状态，由上述独立全链重放、配对与图表抽验、负面探针补齐后替代。未发现必须返工的实现缺陷。图表只抽验两张的延期数值，统计推断有效性及全 30 种子研究不在此结论之内；归档报告派生值未由自动 audit 全量重算，本次对指定配对表逐项核算和图表抽验提供独立证据。上述临时探针依赖 mock 和实际归档输入，并未更改真实归档；未提交或推送。
