# P8-CAL-EXT 首包派发 v001

来源为 Claude 原会话第 108 条的第 3.1、3.2、3.9 节与实施的阶段 0、1 及相关重放要求。总设计师按仓库实际接口和已批准的利用率语义冻结本次可独立交付的范围。[工作包与审查细化](../../work-packages/p8-calibration-ext.md)

## 公共前言

目标仓库 `D:\Default\Replan-mutil agent`，基线 `6ee89a6`。实施与独立审查模型均为 `gpt-6.1-terra/high/fork_turns=none`。模型不可用须报告，不替换。先读 AGENTS、工作包、前一包证据和指定实现代码。只改白名单，保留既有行为。提交、推送及修改 Git 配置由总设计师负责。Python 3.11、类型完整，复用现有模型、校验器和 ArtifactStore。所有真实临时运行留在 `artifacts/`，测试使用 `tmp_path`。既有归档和历史运行只读。本包范围为两项基础工作以及联合真实验收，正式扩展输入、线上 B1、D7、S1/S2 另有各自计划。

## 实施 A 资源诊断

仅可写 `experiments/calibration/occupancy.py`、`flow.py`、`propagation.py`，及 `tests/experiments/calibration/test_occupancy.py`、`test_flow.py`、`test_propagation.py`，独占交接 `docs/agents/handoffs/p8-calibration-ext-resources.md`。与实施 B 共享接口为 `processing_work(instance: Instance) -> int` 和 `open_device_capacity(instance: Instance) -> dict[str, int]`，均在 occupancy。

按 Claude 计划量化整数容量槽。阻塞窗与计划视野取交集并合并重叠或相接区间。计算处理量、实际计划设备占用量和允许设备下界；设备准备规则与真实校验器的映射一致。不改变已批准的处理率口径。将设备和所需人员必要条件表为允许集合的容量分配放松，证书需给出受限设备或人员集合、必需量及可用量；使用纯 Python，不引入求解库。对限于未执行 E1/E2 DAG 的任务做 release、lag_min、设备连续开放区间和准备时长的保守前向传播。每项证书只证明违反必要条件，没发现证书时保留未决。考虑兼容满足 demand、技能资格与人员禁用窗、遍历确定性及无解证书不能误报。自行用独立逐槽/微型枚举检查两类边界和反例。交接列出 API、真实命令及结果。

## 实施 B 历史重放和审计

仅可写 `experiments/calibration/__init__.py`、`construct.py`、`records.py`、`audit.py`，及 `tests/experiments/calibration/test_records.py`、`test_audit.py` 和独占交接 `docs/agents/handoffs/p8-calibration-ext-replay.md`。与 A 共享的两项只读接口见上。若 A 尚未写入，可以先完成纯构造和输入结构核对，单写边界不变。

真实输入构造目录 `artifacts/runs/experiment/e1-e2-calibration-pilot/20261130-024450_4339915_construct`，方法目录 `artifacts/runs/experiment/e1-e2-calibration-pilot/20261130-024502_4339915_methods`。阅读两份归档脚本，提取必要的历史构造规则为无 IO、无求解的纯函数，证据以实际历史 JSON 字节和内容哈希为准。保持 0.25 紧度下逐任务 release 的公式和三位小数权重、参考与备用窗；不得直接执行归档的有副作用脚本。

CLI `python -m experiments.calibration.audit --pilot-cases-run <路径> --pilot-methods-run <路径>`。通过显式路径加载受 ArtifactStore 保护的运行及 manifest，核对其预期名称、状态和完整记录。历史构造 `partial` 必须有 S/M/L 完整三组，方法 `completed` 必须有 33 行和九个事件。按已存 E2 基准重算严重度；重放证据用独立 Validator 验证基准、参考/备用、九个恢复见证和 33 个实际方法计划。核对原方法行的语义输入及事件哈希、基准关联、指标和 B2–M 配对，忽略真实运行耗时的重算值。审计不调用求解器、仿真器或 LLM；方法输入只含原 Case 字段。用 ArtifactStore 单独保存带输入路径、manifest 哈希和实例/计划证据哈希的报告。拒绝损坏、缺项或越出受信运行目录的输入。测试验证正常与至少两类实际可能的篡改，覆盖历史状态和显式路径。交接附可运行命令、产物及已知限制。

## 唯一独立 G3

仅写 `docs/agents/handoffs/p8-calibration-ext-review.md`。阅读方案、工作包、两份实施交接、联合证据。按项目存储规则放置探针。独立核算实际 S/M/L 的净容量和处理量，重新验证三份 R0 输入及 33 个方法结果与九个事件的配对，抽查受控报告的篡改拒绝。使用独立逐槽、枚举或明确反例检验证书不会把可行归为不可行，未决字段保持未决。检查证书/审计不触发求解或联网，静态范围仅含批准文件。给出 ACCEPT、REWORK 或 ESCALATE 和实证。总设计师负责最后一次统一检查与远端同步核验。
