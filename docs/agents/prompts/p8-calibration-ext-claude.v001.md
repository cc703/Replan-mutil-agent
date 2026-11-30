# Claude v001 原会话转录

2026-11-30 · 原会话第 108 条 · 页面模型 Sonnet 5.5 Medium。由原回复的可见正文转录，去除界面控件与运行状态，保留文本与代码区内容。实际 G1 派发以配套的审查和派发记录为准。[原会话](https://claude.ai/chat/54ab7bfe-2bca-4714-9759-e3ae3e5474e7)

# P8 研究实例校准扩展（P8-CAL-EXT）计划

## 0. 来源与核验声明

用户消息提供的事实：基线 6ee89a6、810 个实例中 565 个可证初排不可行、大规模 270 个中 243 个达不到重度阈值、受控试点的数字（20/60/150 任务，150/250、480/800、1200/2000，重度 14/20、40/60、100/150，33 份计划，B2–M 配对 9/9）、E2 的分级定义。这些我没有独立核验。
我自己的依据：之前会话里我留存的 spec 与 v2 原文副本，用于 E2 强度定义与 C2 生成器的常数（K=3.0 等）。
本机文件：docs/work-packages/p8-calibration.md、docs/decisions/0008-e1-e2-calibration.md、experiments/cases.py、experiments/events.py、experiments/run.py、src/scheduler_core/generation/timing.py 我一个也没读过，什么都没运行。涉及它们的地方都写成"实施前先读并记录"。
我对"参考完成量"的理解是按参考排程得到的每任务参考完成时刻。若指别的量，请 G1 指出。

## 1. 目标与非目标

目标

在预先登记的固定小样本上，把受控试点逐步恢复为带资源限制的研究实例（设备准备时间、日历、人员技能与可用性）。每一步都验证：

- 输入是否可行（证书证明不可行；见证证明可行；证明不了就记"未决"）。
- E2 事件与基础计划、方法输入、评估结果能否由 artifacts 独立重算。
- 方法侧完全不接触见证或构造分配。

非目标

- 不开启正式 810 全量、线上 B1、D7。
- 不改生产算法、业务规则、目标函数、原文、已验收的配置与产物，也不改试点脚本。
- 不放宽原 E2 的单设备事件、强度阈值、方法定义、指标、配对。
- 不扩大兼容设备广度，仍沿用试点的唯一兼容与热点设备构造。恢复原生成器的多设备兼容是独立的后续决定。
- 不基于方法表现挑种子，也不替换种子。

## 2. 关键判断（直接回答你的问题）

### 2.1 80%/95% 负载与"停用后可恢复性"是否冲突

对重度事件，在唯一兼容加热点设备的构造下，很可能存在可证明的冲突。这是我的分析，不是实测，要由样本中的证书逐案验证。

设热点设备 d 的占用量为 W_d，净开放容量为 C_d，事件窗口净占用 ℓ（开放槽数）。

- 恢复的必要条件：W_d ≤ C_d − ℓ·cap_d。这是可证的。
- 重度要求：直接受影响待执行任务占比 >30%，所以窗口必须覆盖热点设备上相当比例的占用。若基础计划较密，ℓ 与 W_d 同量级。
- 后果：负载越高，余量 C_d − W_d 越小，窗口越容易吃光余量。试点在 60% 时重度可恢复，80%、95% 时同一窗口大概率不可恢复。

这与"受影响占比由基础计划决定"并不矛盾，但需要逐案给证书。不能反向调整窗口长度或事件来"凑"可恢复，那等于改变强度定义。

截止期紧度也会冲突：事件后被推迟的任务必须仍在严格截止期内。τ 越大，松弛越小。事件后用前向传播算出的最早完成下界若超过截止期，就是可证的不可行。

### 2.2 当前能证、应记缺口、需用户裁决

| 类别 | 内容 |
|---|---|
| 当前能证（证书，只证不可行） | 设备组容量不足（含准备时间的占用、净容量去重、Hall 子集）；前向传播的最早完成超过截止期；人员（技能资格与净可用）容量不足；单任务放不进任何连续开放区间 |
| 当前能证（见证，只证可行） | 对样本中具体的案例，由中性构造器给出并经独立校验器通过的排程；仅对该案例成立 |
| 应记缺口 | 无法对 810 全矩阵给出覆盖证明；通过必要条件不等于可行；中性构造器找不到见证只能记"未决"，不能记"不可行"；基础计划来自 8 线程 CP-SAT 且不保证逐次一致，所以严重度分类必须以记录的基础计划为准；兼容结构仍是受控的；样本只有 3 个种子，只能描述不能推断 |
| 需用户裁决 | U1：重度事件在 80%、95% 被证不可恢复时的处理；U2：是否允许用 CP-SAT 作为"见证搜索工具"；U3：采用"参考排程"定义校准族的截止期（见第 7 节） |

## 3. 契约 CB-CAL

### 3.1 度量定义（含准备时间与净容量去重）

```text
记号：任务 i 的需求 q_i，工期 p_i，类型 τ_i；K_i = 兼容且 capacity ≥ q_i 的设备集合；u_{d,t} = SetupRule(d,t).slots（缺省 0，同 (设备,类型) 冲突取较大并报告）。
处理量   W_proc = Σ q_i·p_i                         （不含准备时间）
占用量下界 W_occ_min = Σ q_i·(p_i + min_{d∈K_i} u_{d,τ_i})    唯一兼容时即精确占用量
实际占用量 W_occ(A) = Σ q_i·(p_i + u_{A(i),τ_i})    对给定分配 A；与校验器的设备占用（准备时间加执行时长，按 demand）一致
净开放容量 C_net(H) = Σ_d cap_d·|[0,H) \ ∪B_d|      B_d = 设备 d 的全部阻塞窗口（CLOSED、MAINT、FAULT、RUNNING 未绑定、事件停用窗口）截断到 [0,H] 后先求并集；
                                                    重叠窗口只扣一次（不得双重扣减）
测得占用利用率 ρ_occ = W_occ_min / C_net(H)；同时记录 ρ_proc = W_proc / C_net(H)。
校准：H = 满足 ρ_occ ≤ 目标 ρ* 的最小整数 H（Fraction 精确比较）。H 不因参考排程放不下而增大，放不下该次尝试失败。
设备利用率与组利用率同法计算；所有量用整数槽与 Fraction，不用浮点。
```

### 3.2 必要条件证书（只证不可行，均可由独立函数重算）

```text
N1 设备组容量：二部图 任务→K_i，任务量 w_i = q_i·(p_i + min u)，设备容量 = cap_d·|开放槽|；最大流小于 Σ w_i 即有证书：
   记录违反的设备子集 S 与 load(S) = Σ w_i·[K_i ⊆ S] > C(S)。
N2 前向传播：EF_i = 满足 release、前驱完成加 lag_min、唯一兼容设备的开放窗口（占用区间不得跨阻塞）的最早完成；EF_i > min(H, deadline_i) 即有证书（记录任务与链）。
   事件后实例须计入停用窗口。
N3 人员：对需要人员的任务，二部图 任务→合格人员（技能 ⊇ 要求），任务量 p_i（不含准备时间），人员容量 = 净可用槽数；
   最大流不足、或无合格人员，即有证书。
N4 单任务：p_i + 最小准备时间 超过任一兼容设备的最长连续开放区间 → 证书。
证书不完备：通过全部必要条件不代表可行。
```

### 3.3 参考排程、截止期与"参考完成量"

```text
参考排程（中性、与被比较方法无关）：串行排程生成方案（SGS），优先级为与先后关系一致的种子随机序；
  每次尝试取 R=20 个序，取通过独立 validate 且完工跨度最小者；无合格者 → 该次尝试失败（REJECTED_NO_REFERENCE，未决，不是不可行）。
  选择只依据参考排程自身的有效性与完工跨度，不依据任何被比较方法的结果。
参考完成偏移 ρ_i = ref_end_i − r_e（r_e 为任务所属实验的释放时刻）。
截止期 deadline_i = min(H, r_e + ceil(m(τ)·ρ_i))，m(τ) = 1 + (1−τ)·K，K 沿用 C2 的常数（先读 generation/timing.py 确认），全程 Fraction。
  τ=1 时截止期即参考完成时刻；m ≥ 1，所以参考排程天然满足全部截止期，并用独立 validate 复核。
  deadline_level 仍为 NEGOTIABLE，无授权按硬；weight 沿用现有"三位小数"规则（WEIGHT_SCALE=1000）。
本定义只用于校准族，不修改 generation/timing.py；释放时刻与 H 的处理沿用试点构造，并由 R0 复现证明一致。
```

### 3.4 恢复见证与防泄露

```text
见证 = 对"事件后实例"（含停用窗口）的一个可行排程，由中性构造器给出，并经独立 validate 通过。构造策略按固定顺序：
  (a) 按截止期序的 SGS；(b) 按参考排程开始序的 SGS；(c) 至多 30 个种子随机序的 SGS（种子由 derive_seed 派生）。找不到 → WITNESS_NOT_FOUND（未决）。
  搜索只受尝试次数限制，不受墙钟限制。
若用户批准 CP-SAT 作见证工具（U2）：仅在中性构造器全部失败后使用，使用独立种子与独立预算，结果标注 witness_tool=cpsat，且分析另报"仅由中性构造器接受"的敏感性子集。未批准则不使用。
见证与构造分配只用于验证输入可行性：
  存放在 methods 运行的 witness/ 子目录并有独立哈希；不写入任何方法输入，不作为 hint，不作为基础计划。
  方法只拿到 (事件后实例, CP-SAT 初排得到的基础计划, 事件, 参数)；基础计划来自既有 solve_initial 并通过独立校验。
  参考排程与证书存放在 cases 运行中，方法侧代码不得 import 也不得读取它们（AST 与运行时测试各一）。
```

### 3.5 预注册样本、种子与候选规则

```text
预注册样本（写入配置并在每次运行的 manifest 记录 config_sha256；首次执行后不得修改，修改须新建版本并说明）：
  规模 S/M/L；目标 ρ_occ ∈ {0.60, 0.80, 0.95}；截止期紧度 τ ∈ {0.25, 0.50, 0.75}；种子 {0,1,2}；严重度 {light, medium, heavy}；
  B1 为 NOT_RUN；方法沿用 P8：E1 的 EDD 与 M，E2 的 B2、B3、M。
案例身份 = (阶段, 规模, ρ*, τ, 种子)；instance 的结构种子沿用 P8 的 derive_seed（purpose instance），构造阶段的随机性另取 purpose 子流（只追加）。
候选尝试：每个案例至多 A=3 次尝试，尝试号只改变"参考排程的随机序批次"；接受规则只用输入侧标准：
  证书未触发、参考排程已构造并经独立校验、(事件阶段)见证存在、严重度命中。接受首个满足者；全部尝试失败则案例记为 REJECTED_*，不换种子，不增补案例。
禁止：基于方法表现（目标、耗时、状态、胜负）选择、跳过、替换种子或尝试；禁止读取方法结果后回头改样本。
构造与审计只用纯函数与尝试计数，不依赖墙钟；audit 必须能从预注册配置重新推导出同一案例集合与同一哈希。
```

### 3.6 事件、严重度与候选枚举

```text
事件：单次单设备 DEVICE_OUTAGE，now=0 的已知未来窗口（沿用 P8 E2）。
严重度分类：沿用既有实现与定义（experiments/events.py 与 P4 的 analyze_impact 对直接受影响任务的口径），只依据"记录的基础计划"：
  直接受影响的待执行任务占比 轻 >0 且 <10%，中 10%–30%，重 >30%（边界以既有实现为准，先读并记录）。
候选枚举（字典序固定）：设备按基础计划上任务数降序、id 升序；起点取 H 的 1/40 的整数倍（向下取整到槽）；
  长度取 H 的 {1/50,1/25,1/12,1/8,1/6,1/4,1/3}，至少 1 槽并为槽整数倍。每个严重度取第一个同时满足：
  (a) 分类命中；(b) 事件后实例的必要条件证书均未触发；(c) 恢复见证存在。
某严重度无候选 → 该 (案例, 严重度) 记 SEVERITY_NOT_REALIZED（附各类拒绝原因计数），不改窗口规则，不换种子。
```

### 3.7 结果类别与分母

```text
输入侧（每个预注册案例的最终状态，分母 = 预注册案例数）：
  ACCEPTED；REJECTED_PROVEN_INFEASIBLE（有证书，列出证书种类）；REJECTED_NO_REFERENCE（未决）；REJECTED_NO_WITNESS（未决）；SEVERITY_NOT_REALIZED（逐严重度）。
  "未决"一律不得写成不可行；只有证书才可称"证明不可行"。
方法侧：沿用 P8 的 outcome 与分母（OK_VALID、INVALID_PLAN、NO_PLAN_INFEASIBLE、NO_PLAN_UNKNOWN、ERROR；NOT_RUN、SKIPPED、BASE_UNAVAILABLE 不入分母但计数）。
  UNKNOWN 或超时绝不计入不可行；配对统计只用 B2–M 都 OK_VALID 的完整配对，并报告被排除数与原因分布。
```

### 3.8 阶段梯度、预算与停线

```text
阶段（均为预注册；每阶段有墙钟上限 max_wall_minutes，用尽则标 incomplete 并如实报告）：
  S0 复现与资源梯度：ρ*=0.60，τ=0.25，种子 {0,1,2}，规模 S/M/L；资源梯度 R0 试点原样（受控日历、唯一兼容、无人员、无准备时间）→ R1 +准备时间 → R2 +日历（原生成器的 CLOSED 与 MAINT 窗口替换受控日历）→ R3 +人员（技能、可用窗口、互斥）。
      构造与证书、参考排程对 R0–R3 全做；方法运行只对 R3。R0 须与试点对应实例逐字节一致（哈希）。
  S1 负载梯度：R3，τ=0.25，ρ* ∈ {0.80, 0.95}；
  S2 紧度梯度：R3，τ ∈ {0.50, 0.75}，ρ* 取 0.60 与"S1 中三个规模各至少接受一个案例"的负载档（该条件只含输入侧接受结果）。
S0 的审计通过后才进入 S1，S1 之后才进入 S2。求解设置沿用试点：10 秒、8 线程，显式参数值，不新增 profile 字段。
停线：见第 6 节。
```

### 3.9 可追溯重放（audit，不调用求解器与 LLM）

```text
从 artifacts 重算并核对：预注册配置哈希与案例集合；实例的完整性与哈希；必要条件证书；参考排程的独立 validate 与截止期公式；
  H 与 ρ_occ（含净容量去重）；基础计划的独立 validate；严重度分类；事件与窗口；见证的独立 validate；
  方法计划的独立 validate 与指标（沿用 P8 的指标函数）；方法运行与 cases 运行之间的输入哈希关联；方法输入中不含见证的证据；
  与试点的 R0 逐字节比较，以及试点已记录的九个事件在记录的基础计划上的分类复现。
任何不一致 → 非零退出，并列出首个差异。
```

### 3.10 记录与产物（均经 ArtifactStore）

```text
三类运行（kind=experiment，各自 manifest；inputs 记录依赖运行的安全相对路径；metadata 记录 evidence_kind="calibration_ext"，不使用 formal）：
  p8_calib_cases_<阶段>：instances/、reference/、certificates/、attempts.csv（含全部拒绝原因）、cases.csv、config.yaml（原字节）。
  p8_calib_methods_<阶段>：raw/E1.csv 与 raw/E2.csv（沿用 P8 的 schema，不加列）、base_plans/、events/、witness/（单独哈希，方法侧不读）、
      case_link.csv（unit_id 与案例身份的映射、cases 运行的 run_id 与 manifest 哈希、案例集合哈希）。
  p8_calib_audit_<阶段>：audit.json（逐项重算结果）、summary.csv/.md（各阶段的接受、拒绝、严重度实现、方法侧 outcome 分母）。
方法脚本必须通过 --cases-run 显式接收 cases 运行路径，核对 manifest（completed、名称、哈希），不得写死路径；记录 manifest 输入关联与哈希。
生成物留在 artifacts，不写 docs/results，不入库。
```

## 4. 最小执行顺序

1. 预检：读本机源码与 ADR 0008，核对试点路径；复现 R0 的构造路径。
2. 纯分析模块与 oracle：占用与净容量、最大流证书、前向传播。
3. 中性构造器：SGS，参考排程，截止期，资源梯度 R1–R3。
4. 预注册配置、案例与尝试规则；build CLI；S0 的 cases 运行。
5. 事件选择与见证；methods CLI（防泄露与输入关联）。
6. audit CLI：全量重算与试点对照。
7. 执行 S0，通过后依次执行 S1、S2（各有墙钟上限）。
8. 写交接。

## 5. 写入白名单（互斥）

| 角色 | 精确路径 |
|---|---|
| 实施（新建源码） | experiments/calibration/__init__.py、config.py、occupancy.py、flow.py、propagation.py、sgs.py、reference.py、construct.py、candidates.py、outage_select.py、records.py、build.py、methods_run.py、audit.py |
| 实施（配置） | experiments/configs/calibration/ext_v1.yaml（新建；预注册样本须与本提示词一致） |
| 实施（测试） | tests/experiments/calibration/：test_config.py、test_occupancy.py、test_flow.py、test_propagation.py、test_sgs.py、test_reference.py、test_construct.py、test_candidates.py、test_outage_select.py、test_records.py、test_build_cli.py、test_methods_run.py、test_audit.py、test_leakage.py；助手 calib_oracle.py、flow_oracle.py、tiny_cases.py（独立 oracle，不 import 被测模块） |
| 实施（文档） | docs/work-packages/p8-calibration-ext.md、docs/agents/handoffs/p8-calibration-ext.md |
| 审查只写 | docs/agents/handoffs/p8-calibration-ext-review.md |
| root 单写 | ADR（含用户裁决）、进度、registry、RESUME、CHANGELOG、提示词归档、最终统一检查、Git |

只读（禁止修改）：experiments/cases.py、events.py、run.py 及其他已验收的 experiments/*；docs/work-packages/p8-calibration.md；docs/decisions/0008-e1-e2-calibration.md；src/**（含 generation/timing.py、validator、P2、P4、P5、P6）；试点脚本与全部既有 artifacts；已验收的配置；tools/*；docs/source；docs/results。若检查器拒绝新文件，或必须改动上述任一项，则停线并报告，不得自行修改。

## 6. 验收命令与成功、停线条件

命令

```text
uv run --python 3.11 --group dev python -m pytest tests/experiments/calibration -q -p no:cacheprovider
uv run --python 3.11 --group dev python -m ruff check experiments/calibration tests/experiments/calibration
uv run --python 3.11 --group dev python -m ruff format --check experiments/calibration tests/experiments/calibration
uv run --python 3.11 --group dev python -m mypy experiments/calibration tests/experiments/calibration     （先读 tools/check.py 确认现有 mypy 入口）
uv run --python 3.11 --group dev python -m experiments.calibration.build   --config experiments/configs/calibration/ext_v1.yaml --stage S0 --dry-run
uv run --python 3.11 --group dev python -m experiments.calibration.build   --config experiments/configs/calibration/ext_v1.yaml --stage S0
uv run --python 3.11 --group dev python -m experiments.calibration.methods --cases-run <S0 cases 运行目录> --config experiments/configs/calibration/ext_v1.yaml --stage S0
uv run --python 3.11 --group dev python -m experiments.calibration.audit   --cases-run <…> --methods-run <…> --pilot-cases-run <PILOT_CASES_RUN>
（S0 审计通过后，对 S1、S2 重复 build、methods、audit）
uv run --python 3.11 --group dev python tools/check_repo_layout.py ；tools/verify_source.py ；git diff --check

root 在最后另跑一次统一检查。
```

成功条件

- K1：全部新增测试通过，基线不降，无新增 skip 或 xfail。
- K2：audit 的 R0 对试点逐字节一致，试点九个事件在记录的基础计划上分类复现。
- K3：净容量去重、最大流证书、前向传播、SGS、截止期公式都有独立 oracle 对照通过。
- K4：S0 端到端执行，审计退出码 0；每个阶段产出完整的接受、拒绝、严重度实现与分母表。
- K5：防泄露测试通过：见证与参考排程不可被方法侧读取，并有静态与运行时双重断言。
- K6："预注册重推导"通过：从配置重新推导的案例集合与哈希与运行一致；构造与选择在求解函数被替换为抛错时仍成功。
- K7：未决与不可行区分正确；UNKNOWN 不计入不可行；配对只用完整配对。
- K8：S1、S2 在各自上限内执行并如实报告；若重度在 80%、95% 被证不可恢复，如实记录就是成功结果，不要求"凑出"接受。

停线条件（出现任一即停止该阶段，写 NEEDS-DECISION 或报告）

- 无法复现试点 R0 的哈希。
- 任一必要条件实现未通过独立 oracle。
- 发现见证或构造分配可被方法侧获得。
- 需要改动生产代码、已验收的配置或产物、试点脚本。
- 选择、尝试、种子的任一环节依赖了方法表现。
- 预注册配置在首次方法运行后被改动。
- UNKNOWN 或超时被计入不可行。
- 需要凭据或联网（B1 live）才能继续。
- 墙钟上限用尽（标 incomplete，如实报告，不得放宽上限）。
- Terra/high 不可用：写"不可用报告"，不得替换模型。

## 7. 待用户裁决（均有推荐，回复"按推荐"即可）

| 编号 | 问题 | 推荐 |
|---|---|---|
| U1 | 重度事件在 80%、95% 被证"不可恢复"时怎么办。选项：(a) 如实记为被证不可恢复，该档不进入 E2 比较；(b) 把负载档重定义为"事件后可恢复的负载"；(c) 允许事件后延长视野；(d) 允许事件后不可行并把 INFEASIBLE 当作合法结果 | (a)。(b)(c)(d) 都会改变 E2 或负载的含义，应单独裁决 |
| U2 | 是否允许 CP-SAT 作为"见证搜索工具" | 允许，但仅在中性构造器失败后，使用独立种子与预算，并标注 witness_tool、另报仅由中性构造器接受的敏感性子集。否则高负载档几乎全是"未决" |
| U3 | 校准族的截止期以"参考排程完成时刻"为基础，而不是 C2 的关键路径 | 采用。仅用于校准族，不修改 C2 生成器；理由是关键路径忽略资源争用，在高负载下不能保证初排可行 |

不需要现在问用户：基础计划与严重度的口径（沿用既有）、阶段预算、证书算法、候选枚举顺序。


## 8. 实施提示词全文

```text
[附公共前言、增量 v002、契约 CB-CAL（本文件第三节原样）] 运行配置：gpt-6.1-terra，推理 high，fork_turns=none。若该配置不可用，输出"不可用报告"并停止，不得替换模型。
你没有先前上下文，以下为全部背景。按顺序一步一步做，不要跳步。你不提交、不推送、不改 Git。代码简单完整，职责分文件，函数约 20–60 行、文件约 150–300 行（仅参考）；完整类型与 docstring；Python 3.11；Pydantic v2。
派发时由 root 填写： PILOT_CASES_RUN=<试点 cases 运行目录>   PILOT_METHODS_RUN=<试点方法运行目录>   U2=<approved|not_approved>

# 背景（来自用户，你需自行核对本机文件，不得当作已验证）
P8 离线实验框架已验收（基线 6ee89a6）。原矩阵 3 规模×3 利用率×3 紧度×30 种子=810 初排实例，其中 565 个可由设备开放窗口或兼容设备组容量证明初排不可行；
大规模 270 个中 243 个连单设备兼容任务数上界都达不到重度阈值。E2 每个案例始终为单次设备停用，按实际基础计划中"直接受影响的待执行任务占比"判级：
轻 >0 且 <10%，中 10%–30%，重 >30%。用户已批准校准研究实例与停用窗口。
受控试点：种子 0、测得处理利用率 60%、紧度 0.25、10 秒、8 线程；S/M/L=20/60/150 任务、5/10/20 设备、6/15/35 个 DAG；处理量与净开放容量 150/250、480/800、1200/2000；
重度实际命中 14/20、40/60、100/150；九档事件各有独立校验通过的恢复见证；33 份 E1/E2 方法计划均通过独立校验，B2–M 有效配对 9/9。
试点使用受控日历与两个可恢复窗口、唯一设备兼容，并隔离了人员与准备时长；其方法脚本固定读取该构造运行。
恢复见证与构造分配只用于验证输入可行性，比较方法不得获得它们作为 hint 或基础计划；正式 E2 基础计划采用既有 CP-SAT 并经独立校验。
权重沿用实验现有的"三位小数"规则。

# 目标
在预注册的固定小样本上，把试点逐级恢复为带资源限制的研究实例（准备时间、日历、人员技能与可用性），并交付：构造与证书、参考排程与截止期、事件选择与见证、方法运行、可独立重算的审计。

# 文件权限
只能写：experiments/calibration/{__init__,config,occupancy,flow,propagation,sgs,reference,construct,candidates,outage_select,records,build,methods_run,audit}.py；
experiments/configs/calibration/ext_v1.yaml；tests/experiments/calibration/ 下的 test_config、test_occupancy、test_flow、test_propagation、test_sgs、test_reference、test_construct、test_candidates、
test_outage_select、test_records、test_build_cli、test_methods_run、test_audit、test_leakage 及助手 calib_oracle、flow_oracle、tiny_cases（均 .py）；
docs/work-packages/p8-calibration-ext.md；docs/agents/handoffs/p8-calibration-ext.md。
绝对只读：experiments/cases.py、events.py、run.py 及其他已验收 experiments/*；docs/work-packages/p8-calibration.md；docs/decisions/0008-e1-e2-calibration.md；src/**（含 generation/timing.py、validator、P2、P4、P5、P6）；
试点脚本与全部既有 artifacts；已验收配置；tools/*；docs/source；docs/results。
禁止：新依赖；联网；B1 live；D7；正式 810 全量；基于方法表现选择种子、尝试或案例；把见证、构造分配或参考排程传给方法；把 UNKNOWN 或超时写成不可行；
创建或改绑 DeadlineAuthorization；改变 E2 的单设备事件、强度阈值、方法定义、指标、配对；新增 skip 或 xfail；弱化旧断言；提交 artifacts。
所有生成证据通过 ArtifactStore（kind=experiment），测试只在 tmp_path。若需要修改只读文件才能继续，立即停线并写 NEEDS-DECISION。

# 阶段 0：预检（结果写入交接单；不得跳过）
0.1 uv run python tools/verify_source.py。
0.2 读并记录：docs/work-packages/p8-calibration.md、docs/decisions/0008-e1-e2-calibration.md、experiments/cases.py、events.py、run.py、generation/timing.py（释放时刻、H、截止期公式与常数 K）；
    P8 的 methods/*、metrics、outcomes、records、seeds（derive_seed 与 purpose 子流）、统计与输出 schema；P4 的 analyze_impact 与事件应用语义；
    P2 的 solve_initial_detailed；ArtifactStore 的 new_run、path、write_json、finish；tools/check.py 的 mypy 入口；找到试点方法脚本及其固定读取的路径。
0.3 确认 PILOT_CASES_RUN 与 PILOT_METHODS_RUN 可读；确认试点已记录的基础计划、事件、见证与分类；记录它们的 manifest 与哈希。
0.4 若试点的构造函数可 import 复用，则复用；否则复制其逻辑到 experiments/calibration/construct.py 并在测试与 audit 中证明与试点 R0 实例逐字节一致。

# 阶段 1：纯分析模块（occupancy、flow、propagation）及 oracle
按 CB-CAL 3.1、3.2。
- occupancy：W_proc、W_occ_min、W_occ(A)、净开放容量（先对设备全部阻塞窗口求并集，截断到 [0,H]，重叠窗口只扣一次）、H 的最小整数搜索（Fraction 精确）。
- flow：纯 Python 最大流（Dinic 或等价）与 Hall 证书提取；证书可由独立函数重算。
- propagation：前向最早完成下界（release、前驱与 lag_min、唯一兼容设备的开放窗口与阻塞窗口、事件停用窗口）。
- 测试与 oracle：净容量对"逐槽位图"独立实现；含重叠与相接窗口、窗口越界、空窗口；
  最大流对微型实例的"全量整数分配枚举"：枚举有可行分配则流必须可行；流判不可行时证书的 Hall 子集可独立重算且 load>capacity；
  前向传播对微型实例的"逐槽最早完成"暴力实现；准备时间占用与校验器占用口径一致（用 validate 对构造的排程交叉核对）。

# 阶段 2：中性构造器与校准族（sgs、reference、construct、candidates、config）
按 3.3、3.5、3.8。
- sgs：串行排程生成方案：与先后关系一致的随机序；设备含准备时间与容量、阻塞窗口、先后与 lag、release、人员技能与可用窗口与互斥；输出必须经 validate。
  内部可行性判定与校验器可能有细微差异，一律以 validate 为准；不通过则该序判失败。
- reference：每次尝试 20 个序，取通过 validate 且完工跨度最小者；无合格者报 REJECTED_NO_REFERENCE（未决）。截止期按 3.3（Fraction）；参考排程对全部 τ 都须通过 validate。
- construct：资源梯度 R0（试点）→R1 +准备时间→R2 +日历（原生成器的 CLOSED 与 MAINT 替换受控日历）→R3 +人员；H 按 3.1 的最小整数规则，放不下参考排程时该次尝试失败，不得增大 H。
- candidates + config：预注册样本（见下）、案例身份、尝试规则（至多 3 次，只改变参考排程的随机序批次）、接受规则只用输入侧标准；配置哈希。
  预注册样本（原样写入 ext_v1.yaml，不得更改）：规模 S、M、L；ρ* ∈ {0.60, 0.80, 0.95}；τ ∈ {0.25, 0.50, 0.75}；种子 {0,1,2}；严重度 light、medium、heavy；
  阶段 S0（ρ*=0.60，τ=0.25，R0–R3 的构造，方法运行仅 R3）、S1（R3，τ=0.25，ρ*∈{0.80,0.95}）、S2（R3，τ∈{0.50,0.75}，
  ρ* 取 0.60 与"S1 中三个规模各至少接受一个案例"的负载档）；每阶段 max_wall_minutes：S0 60、S1 90、S2 150；方法求解设置 10 秒、8 线程；b1.mode=not_run。
- 测试：截止期公式对 Fraction oracle；参考排程对所有 τ∈{0,0.25,0.5,0.75,1} 通过 validate；R0 对试点逐字节一致（用 tiny 合成"试点"夹具验证比较逻辑；真实路径比较在 audit 中做）；
  预注册重推导确定性；改变任一求解函数（monkeypatch 为抛错）构造结果不变；尝试规则只依赖输入侧；权重为三位小数的整数倍。

# 阶段 3：build CLI 与 cases 运行
python -m experiments.calibration.build --config <yaml> --stage <S0|S1|S2> [--dry-run]。dry-run 只打印案例数（S0 构造 36 个：3 规模×3 种子×4 梯度；方法运行 9 个）、尝试上限与墙钟上限，不建运行目录。
正式运行写入 cases 运行（instances、reference、certificates、attempts.csv、cases.csv、config.yaml 原字节）；每个案例的最终状态按 3.7；输出各状态计数与证书种类计数。
测试：tiny_cases 上端到端；断言落盘只经 ArtifactStore；dry-run 不创建任何文件；拒绝路径各有用例。

# 阶段 4：事件选择、见证与 methods CLI

按 3.4、3.6。
- outage_select：沿用既有分类函数（先读 experiments/events.py；若不可 import，则用 P4 的 analyze_impact 并证明与试点已记录分类一致）；候选枚举按 3.6 的固定字典序；
  对每个严重度取首个满足"分类命中、证书未触发、见证存在"的候选；无则 SEVERITY_NOT_REALIZED。
- 见证：中性构造器的三种策略；U2=approved 时才允许 CP-SAT 见证工具并标注 witness_tool；见证只写入 witness/，不得经任何参数传给方法。
- methods_run：--cases-run <目录> 必须显式给出；核对 cases 运行的 manifest（completed、名称、哈希）；记录 inputs 与 metadata（cases_run_id、cases_manifest_sha256、案例集合哈希）；
  基础计划 = 既有 solve_initial 的结果，并经独立校验后记录；方法沿用 P8 的 E1（EDD、M）与 E2（B2、B3、M），B1 记 NOT_RUN；raw 行沿用 P8 schema，不加列；case_link.csv 联结案例身份。
- 防泄露：方法包装函数的输入是不可变快照（事件后实例、基础计划、事件、参数），不含见证与参考排程；methods_run 不得 import reference、witness 读取代码；测试同时做 AST 扫描和运行时断言
  （令见证读取函数抛错，方法运行仍成功；构造含独特标记的见证，确认标记不出现在任何方法输入的序列化中）。
- 测试：严重度边界（恰 10%、30% 的构造基础计划）；候选顺序；见证三策略各有用例；SEVERITY_NOT_REALIZED；NO_PLAN_UNKNOWN 不计入不可行；B2–M 配对只用完整配对；输入关联与哈希被拒绝篡改。

# 阶段 5：audit CLI
按 3.9。python -m experiments.calibration.audit --cases-run <> --methods-run <> --pilot-cases-run <PILOT_CASES_RUN>。不得调用求解器、仿真器或 LLM（测试中令其抛错仍应成功）。
逐项重算并核对；R0 对试点逐字节比较；试点已记录的九个事件在其记录的基础计划上的分类复现；任何不一致非零退出并列出首个差异。
测试：每类篡改（改实例一个字节、改基础计划、改事件、改见证、改证书、改配置哈希、方法输入含见证）各被检出。

# 阶段 6：执行与报告
6.1 S0：build → methods → audit，审计须通过，否则停线。
6.2 S0 通过后依次执行 S1、S2（各自 build、methods、audit）；在各自 max_wall_minutes 内；用尽则标 incomplete 并如实报告，不得放宽。
6.3 若重度事件在 80%、95% 被证不可恢复，这是合法结果，如实报告证书与计数，不改变窗口规则，不换种子，不增补案例。
6.4 交接单列出：每阶段的案例状态表（接受、各类拒绝、严重度实现）、证书种类计数、方法侧 outcome 与分母、配对数与被排除数、墙钟、run_id 与哈希；不得使用"正式结果"字样，横幅写"CALIBRATION-EXT：预注册有界样本，非正式结果"。

# 检查（真实输出写入交接单；不跑全量 check，由 root 最后一次完成）
uv run --python 3.11 --group dev python -m pytest tests/experiments/calibration -q -p no:cacheprovider
被改动模块的 ruff check、ruff format --check、mypy
build、methods、audit 的各阶段命令（见第六节）；uv run python tools/check_repo_layout.py；tools/verify_source.py；git diff --check

# 停线条件
无法复现 R0 哈希；必要条件实现未通过独立 oracle；发现见证或构造分配可被方法侧获得；需改动只读文件；选择依赖方法表现；预注册配置被改动；
UNKNOWN 或超时被计入不可行；需要凭据或联网；墙钟上限用尽（只标 incomplete）；配置不可用。出现即停止该阶段并写 NEEDS-DECISION 或不可用报告。

# 验收标准
K1–K8 全部有真实证据（测试名、命令、结果）；diff 只含白名单；artifacts 未入库；基线不降；无新增 skip 或 xfail。

# 交接
公共前言 H 格式，另附：阶段 0 读取结论（含试点路径与 R0 复用或复制的判断）；K1–K8 对照表；各阶段运行记录；已知缺口（覆盖证明、未决案例、基础计划不确定性、兼容结构仍受控）；
需用户裁决事项的证据（U1 的证书统计、U2 敏感性对比若适用、U3 的影响）；行数表；模型、推理档、fork 模式。
```

## 9. 独立 G3 提示词全文

```text
[附公共前言、增量 v002、契约 CB-CAL（本文件第三节原样）] 运行配置：gpt-6.1-terra，推理 high，fork_turns=none。若不可用，输出"不可用报告"，不得替换模型。
角色：P8-CAL-EXT 独立 G3 审查。只读，只写 docs/agents/handoffs/p8-calibration-ext-review.md；探针与临时运行放在仓库之外的系统临时目录，生成证据同样走 ArtifactStore 的临时根。不读作者会话。
派发时由 root 填写： PILOT_CASES_RUN=<>  PILOT_METHODS_RUN=<>  CASES_RUN_S0=<>  METHODS_RUN_S0=<>（以及 S1、S2 如已执行）
只做针对性复核，不重复 root 的统一检查。必要返工由你定向复验。

审查项
1 范围：diff 只含白名单；experiments/cases.py、events.py、run.py 与其他已验收 experiments/*、src/**、试点脚本与既有 artifacts、已验收配置、tools/*、docs/source、docs/results、ADR 文件未变；
  无新依赖；无新增 skip 或 xfail；无 artifacts 入库；E2 的单设备事件、强度阈值、方法定义、指标、配对未变。
2 预注册与选择：对比 ext_v1.yaml 与派发提示词中的预注册样本；确认各运行 manifest 的 config_sha256 一致；
  自行从配置重新推导案例集合与哈希，与运行一致；确认构造与选择在求解函数被替换为抛错时仍成功；
  逐个检查尝试日志（attempts.csv），确认拒绝原因均为输入侧标准，不存在任何依赖方法表现的选择、跳过、替换或增补。
3 度量与净容量：用你自己的"逐槽位图"重算若干案例的 C_net（含重叠与相接窗口）、W_proc、W_occ_min、ρ_occ，核对 H 是最小整数且未被参考排程抬高。
4 证书：自写独立实现重算 N1（Hall 子集与 load>capacity）、N2、N3、N4，对 ≥60 个微型实例对照整数分配枚举与逐槽暴力；对所有 REJECTED_PROVEN_INFEASIBLE 案例重算证书；
  确认"未决"（NO_REFERENCE、NO_WITNESS）没有被写成不可行。
5 参考排程与截止期：对每个接受案例重跑 validate；用 Fraction 重算截止期并核对；对 τ∈{0,0.25,0.5,0.75,1} 核对参考排程满足全部截止期；确认 generation/timing.py 未被修改且常数 K 与其一致。
6 R0 复现：用 PILOT_CASES_RUN 逐字节比较 R0 实例；用试点记录的基础计划与事件复现九个事件的分类；任何不一致即为阻断项。
7 防泄露：静态检查方法侧代码不 import reference 与见证读取代码；运行时用带独特标记的见证做探针，确认标记不出现在任何方法输入（事件后实例、基础计划、事件、参数）的序列化中；
  确认基础计划来自既有 solve_initial 并经独立校验；确认见证与构造分配未作为 hint 或基础计划；U2 未批准时不存在 CP-SAT 见证工具的调用。
8 事件与严重度：重跑分类函数核对每个事件的严重度；核对边界（10%、30%）；核对候选枚举的字典序与"首个满足"规则；SEVERITY_NOT_REALIZED 的计数与原因；
  确认事件为单设备 DEVICE_OUTAGE，now=0。
9 方法侧与分母：核对 raw 行沿用 P8 schema、无新增列；NO_PLAN_UNKNOWN 不计入不可行；配对只用 B2–M 完整配对且报告排除数；B1 为 NOT_RUN；重算部分方法计划的独立校验与指标。
10 audit：运行 audit（不联网、求解器与 LLM 被替换为抛错），核对其逐项重算；对你自己的篡改探针（改实例一个字节、改基础计划、改事件、改见证、改证书、改配置哈希、构造方法输入含见证）各验证非零退出并指出首个差异。
11 可追溯与关联：methods 运行由 --cases-run 显式传入；manifest 的 inputs 与 metadata（cases_run_id、cases_manifest_sha256、案例集合哈希）与实际一致；无写死路径。
12 结果如实性：交接单与摘要对未决、不可行、incomplete 的区分；对 80%、95% 重度是否被证不可恢复的陈述是否有证书支持；有无"正式结果"字样；横幅是否为 CALIBRATION-EXT；
  样本仅 3 个种子，是否只作描述而无推断结论。
结论 ACCEPT / REWORK / ESCALATE；发现列表（严重度、文件:行、证据、复现步骤）；探针与重算的真实输出；未能核实项；模型、推理档、fork 模式。
```

## 10. 流程与限制

流程：root 先审 G1，并在派发时填入试点路径与 U2 的取值。随后派发实施，再派一次独立 G3（返工由同一审查者定向复验）。最后 root 运行一次统一检查，核对阶段证据，写 ADR 记录用户对 U1–U3 的裁决，再提交并核验远端同步。

真实限制（写入交接）：

- 样本只有 3 个种子，只作描述，不作推断。
- 证书只证不可行，见证只证具体案例可行，所以无法给出 810 全矩阵的覆盖证明。
- 基础计划来自 8 线程 CP-SAT，逐次可能不同；严重度分类和后续评估都以记录的基础计划为准。
- 兼容结构仍是受控的，原生成器的多设备兼容没有恢复。
- 本计划里的阶段预算、候选长度网格等都是我提议的工程默认值，尚未被任何本机运行验证。

提醒：本包最大的风险是"为了让高负载档好看而不知不觉依赖方法结果"。所以我把预注册样本写进提示词、让 audit 从配置重新推导案例集合、并要求构造与选择在求解函数被替换为抛错时仍能成功，这三道机制请 G3 重点复核。
