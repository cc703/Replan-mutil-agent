# P8 S2 截止紧度覆盖规划与完整提示词 v001

2026-12-03 · 工作目录 `D:\Default\Replan-mutil agent` · 读取基线 `ea9f6da4493527f607c8340ef6181cf350f312f4`。

来源为临时 planner `/root/s2_temp`；不是 Claude 输出。root 报告 Claude 原会话访问失败且重开超时，按已授权 temp 例外派发。实际派发模型由 root 在派发记录核实，不以本文件猜测覆盖历史策略。本文只提出计划，G1 尚须 root 审查；不实施、不提交、不推送。2026-12-03 已执行 `python tools/verify_source.py`，三份原文及全部批次 PASS。

## 一、事实与 G1 必须确认的边界

1. 设计原文 `docs/source/design_v2.original.md` 第 1137 行定义 60/80/95% 和宽/中/紧，未给出数值截止公式。既有 `experiments/configs/experiments/research.yaml` 登记紧度 0.25/0.5/0.75；原生成器 `generation/timing.py` 采用 `1+(1-t)*deadline_slack_span`，默认 K=3，并乘 DAG 最早完成量。不得声称原文直接定义了校准参考排程公式。
2. Claude 校准扩展 §3.3 提议参考完成偏移公式，但使用实验级释放时刻，并伴随尚未采用的 SGS/占用目标提议。已验收 S0 的实际公式是任务级 `r_i+ceil(13*(ref_end_i-r_i)/4)`；热点 release=0，尾部 release=参考 start。S1 保留这个公式。S2 必须沿用任务级 release，不恢复未通过当前 G1 的实验级 release、重新构造参考或改用 DAG early。
3. 建议 S2 仅改任务 deadline：`d_i(t)=min(H,r_i+ceil((1+3*(1-t))*(ref_end_i-r_i)))`，t=0.5 时倍率 5/2，t=0.75 时 7/4。H 和其他字段完全冻结。原供体截止均小于 H，两个新倍率更小，min(H,...) 在本批不改变数值。使用 Fraction/整数，不从旧截止反推跨度，避免 ceil 信息丢失。
4. root 本轮只读预检报告：18 个供体逐任务符合旧公式；36 个新格的原 reference 均通过独立校验；t=0.5 的两个负载各 9/9 alternate 通过，t=0.75 两档各 7/9 通过。本 planner 已静态核对源码公式，未重复实测这些数字；G1 要求 root 保留实际命令及证据，G2/G3 再从归档重算。备用失效是覆盖缺口，不能删除这四格或重建日历、扩大视野以恢复备用。
5. root 转达用户最新裁决：“先参考对标的开源项目 然后结合采用推荐的方法”。root 正在归档参考来源和两项决定：同一任务级参考公式；所有预登记格计覆盖，取得恢复见证后进入方法比较。本包生效前 root 应在 G1 引用该裁决的实际落盘路径和范围。外部项目只提供设计参照，不能作为本项目可行性的证据。本文件不修改 ADR。

## 二、范围与预登记

目标为 R3 全约束、60%/80% 处理利用率、0.5/0.75 紧度的小样本覆盖诊断。完整交叉积：负载 `[60,80]` × 紧度 `[0.5,0.75]` × 规模 `[S,M,L]` × 种子 `[0,1,2]`，按此顺序共 36 格，每格 light/medium/heavy 三行，共 108 行。所有失败、未决和预算用尽保留。

显式输入（禁止自动选 latest）：

- 60%：`artifacts/runs/experiment/p8-calibration-s0/20261201-014417_4f3bacc_build` 的九个 R3 实例、reference、alternate、regions。
- 80%：`artifacts/runs/experiment/p8-calibration-s1-coverage/20261201-023427_40b7f50_build` 的九个 80% constructed 格及其实际实例、reference、alternate、regions。保留 S1 所选容量、后缀与原始关联，不重新调用容量搜索选择另一供体。
- 两份输入及其配置、manifest、index、格文件原字节 SHA 均绑定。80% 与 S0 根供体关联必须匹配；95% 仅作为来源归档完整性核查，不进入 S2。

新配置 `experiments/configs/calibration/s2_v1.yaml` 固定以上集合、K=3、processing utilization 容差 1 个百分点、每格初排 10 秒/8 workers/同 seed、每档候选上限 50000、全运行墙钟 180 分钟。总预算从新构造 manifest 开始，不能按格重置。无容量/偏移重试；不得更换 seed。与已通过 G1 的 S1 一样，此包不运行比较方法，所有方法字段显式 `NOT_RUN`；恢复认证行是以后方法比较的候选，不是正式研究结果。

## 三、实施工作流

### A 输入与纯变换

先读取 AGENTS、RESUME、PROGRESS、工程规范、门禁、ADR0008、S0/S1 工作包及本文件；核验原文。复用已验收的只读来源哈希和 ArtifactStore 能力。对 S0/S1 运行类型、completed、完整登记集合、配置及证据文件逐项核对。来源校验失败须拒绝整次运行，不以“未决格”吞掉损坏。

将十八个供体规范化为 S2 自己的输入模型。每格只深复制替换 task.deadline，保存任务级 r/ref_end/multiplier/新旧 deadline 的可重算记录。比较除 deadline 外的全部 Instance 语义值，严格保持设备、人员、setup、DAG、日历、axis、release、需求、状态、类型、权重。再次独立 validate reference 和 alternate；alternate 失败仍保存完整报告并保留格，reference 失败属于已知数学保证矛盾，停线报告。不要把失效备用提交为有效计划。

将全部 36 个构造结果写入新运行后才开始任何求解。保存 source run/case/bytes SHA、语义 hash、配置 hash；所有文件通过 ArtifactStore，仅在 artifacts 内。文件身份包含 tightness（例如 `s-0-u60-t50`），不能以旧 case_id 覆盖另一紧度。

### B 真实初排与恢复认证

每格只调用一次现有 CP-SAT 初排，输入只有 Instance，不传 reference、alternate 或任何 hints。不能复用 t=0.25 的实际初排当成新紧度下的求解结果。状态保留 OPTIMAL/FEASIBLE/UNKNOWN/INFEASIBLE 的真实区别；有计划时先独立 validate。

注意现有 `s0_certify.certify_baseline` 只在前两份见证都有效时报告 INFEASIBLE 冲突。S2 不改 S0：在新编排中额外检查“存在任一有效参考却返回 INFEASIBLE”即停线；不能因为 alternate 失效而漏报。reference 有效也不保证十秒内求解器产出计划，UNKNOWN 保留未决。有效计划必须具备真实求解结果，不以 reference 顶替。

对真实有效基准，沿用 `s0_events.candidates`、相同供体 regions、确定性排序和 `direct_affected`。轻度严格小于 10%，中度含 10%/30%，重度严格大于 30%，分母使用实际待执行任务；每档最多前 50000 个候选。先按实际停用窗口和开放并集复算容量损失，再依次尝试供体 reference、alternate 两份固定见证；在当前紧度已失效的路线应登记并跳过，不搜索第三种见证。恢复必须经 `_post` 的正确上下文、真实 base 和 `parent_id=base.id` 独立校验。保存首个有效事件和路线。严禁新 CP-SAT 见证 fallback、重新优化参考或按方法表现挑窗。

可以读取复用 `s1_bounds.calculate_bounds` 和局部窗口必要条件，但每次校验证书前提，并从新输入复算，不直接复制旧证明结论。截止收紧不会使容量必要条件变为充分条件。无见证不能标为不可恢复；类证明、枚举内窗口证书、未知三者分开。

事件状态至少覆盖 `ACCEPTED`、`CLASS_NOT_HIT`、`CLASS_HIT_EVENT_CERT_INFEASIBLE`、`CLASS_HIT_NO_WITNESS`、`CLASS_PROVEN_NONRECOVERABLE_CONDITIONAL`、`BUDGET_EXHAUSTED`，初排未取得有效计划则显式 `INIT_UNRESOLVED` 并保存具体原因。有限候选集未命中不证明整个严重度类不存在。若重用 S1 分类器，须通过适配保留 S2 身份且确认失效备用不会被误当有效；不得改变 S1 的已验行为。

保存 36 个 initial 和 108 个事件行，即使未运行也有明确状态。报表每个负载/紧度固定九格：有效初排/9；各严重度取得见证/9，同时可另报有效初排内比例，分母必须明示。不把预检的 36 个构造 reference 当成 36 个实际初排。已认证候选只表达存在可行恢复，不预告 B2/B3/M 表现。

### C 离线审计

新 `s2_audit` 从显式三个路径（S0、S1、S2）核对来源关系、字节 hash、冻结配置、严格顺序和唯一完整 36/108 集合；独立重算任务截止、其他字段不变性、容量及证书前提，重新 validate 每份 reference/alternate、所有实际初排及接受恢复见证。重放确定性候选与已记录状态，不调用任何求解器或比较方法。预算中断不能被完整重放的结果偷偷替换，需用归档 scanned 前缀/终止原因核查。

拒绝来源漂移、配置漂移、跨格基准/parent 错绑、事件严重度篡改、失效备用标有效、缺行/重复/额外格、证据指针或字节 hash 不符。不仅验证哈希自洽，还从可信供体重推语义。审计结果通过新的 ArtifactStore 运行保存；不得更新旧 completed 目录。

## 四、文件所有权与完整派发提示词

实施专项：工作目录如头部，仅读全仓，只写下列白名单；不得提交、推送、改 Git 配置、添加依赖、改生产调度/生成器/校验器、改 S0/S1 源码或测试、改历史档案、写 docs/results。采用适用模型策略，模型不可用报告。完整任务就是本文件第一至六节。先冻结自身模块接口再实现；无需为了并行拆更多 agent。

- `experiments/calibration/s2_config.py`：严格预登记、身份和配置读取。
- `experiments/calibration/s2_records.py`：来源绑定、S2 数据契约及证据读取。
- `experiments/calibration/s2_cells.py`：纯截止变换和供体验证。
- `experiments/calibration/s2_build.py`：真实初排、候选认证及 ArtifactStore 编排。
- `experiments/calibration/s2_classify.py`：如适配既有分类需要则新增，只承担 S2 事件语义。
- `experiments/calibration/s2_audit.py`：离线审计；职责过多可在 G1 时预授权 `s2_report.py`，否则不另扩文件。
- `experiments/configs/calibration/s2_v1.yaml`。
- `tests/experiments/calibration/test_s2_config.py`、`test_s2_cells.py`、`test_s2_pipeline.py`、`test_s2_audit.py`。
- `docs/agents/handoffs/p8-calibration-s2-implementation.md`。
- 经 ArtifactStore 创建的新 `p8-calibration-s2-coverage` 与 `p8-calibration-s2-audit` 运行。

独立 G3 专项：未参与实施，仅读上述交付及真实档案，只写 `docs/agents/handoffs/p8-calibration-s2-review.md`。从原供体独立重算全部 36 格 deadline 和保持字段、验证 108 行集合及分母、逐计划复验所有接受证据；核对 0.75 备用失效格是否保留。使用独立边界 oracle 和篡改探针检验审计，特别检查仅一个参考有效时的求解器矛盾、同任务不同 tightness 错绑、有限枚举被夸大为全类不可行。不得重新求解，也不跑 root 统一检查。给 ACCEPT/REWORK/ESCALATE 与真实命令和限制。

root 独占工作包卡、ADR、进度、CHANGELOG、RESUME、registry、实际模型/派发记录、G1/G4/G5 和 Git。先完成最新裁决归档与 G1 才授权实施；不把本规划文件的写入当作 G1 通过。

## 五、验收与命令契约

入口建议固定如下，交接记录实际参数、退出码、运行 ID/manifest SHA 和代码 dirty 状态：

```powershell
$env:PYTHONPATH='src;.'
.\.venv\Scripts\python.exe -m experiments.calibration.s2_build --s0-cases-run <s0路径> --s1-coverage-run <s1路径> --config experiments/configs/calibration/s2_v1.yaml --dry-run
.\.venv\Scripts\python.exe -m experiments.calibration.s2_build --s0-cases-run <s0路径> --s1-coverage-run <s1路径> --config experiments/configs/calibration/s2_v1.yaml
.\.venv\Scripts\python.exe -m experiments.calibration.s2_audit --s0-cases-run <s0路径> --s1-coverage-run <s1路径> --coverage-run <新S2路径>
.\.venv\Scripts\python.exe -m pytest tests/experiments/calibration -q
```

有意义测试包括整数 ceil 边界与 t=0.25 历史一致性、t=0.5/0.75/1 单调性和 reference 满足截止；深复制不修改供体；真实不同任务 release 不能替换为实验 release；一份备用失效仍保留格且 reference 有效；UNKNOWN 不变 INFEASIBLE；任何有效见证与求解器 INFEASIBLE 矛盾停线；篡改/漏格/错关联拒绝。合成测试不依赖本机真实 archives；实测重放独立记录。

工程验收要求配置/来源/隔离/状态/审计/上述反例通过，36 格与 108 行完整，各 accepted 计划独立校验。覆盖验收报告实测数，不设“必须全通过”的结果门槛，不用修改输入追求通过率。root 最后运行 `tools/check.py` 并按实际输出记录；任何失败不得删断言、跳测试或以旧全仓结果替代。

## 六、裁决与停止条件

按 root 转达的新用户决定执行任务级参考公式与两层纳入：全体格用于覆盖报告，只有输入侧独立恢复认证通过的行可进入后续方法比较；方法失败仍留在该比较分母。G1 必须引用 root 归档的具体决定，不能仅引用 temp 转述作为最终授权凭证。

若用户裁决记录尚不能明确涵盖新紧度公式，准确选项是：A（推荐）仅对冻结的 18 个供体使用上述任务级参考跨度、倍率 5/2 与 7/4，保持所有其他字段，报告覆盖缺口；B 保持 0.25 并暂停 S2，不宣称验证中/紧；C 改回原生成器 DAG early 或采用实验级释放/SGS 新族，将改变校准构造语义，需另立包重审。最晚裁决点为 S2 实例落盘/实测之前，已授权只读核对可继续。当前建议 A，不提出额外容量、占用率、兼容关系或 CP-SAT 见证授权请求。

正式矩阵、95% 纳入、线上 B1、D7/E6、论文发布、方法效果结论均不在本包。遇到来源损坏、reference 保证冲突、求解器与有效参考矛盾、越界写入即停止受影响运行，保留失败 manifest，报告 root。Claude 恢复后移交本计划与实际验收，历史 temp 来源保持不改。
