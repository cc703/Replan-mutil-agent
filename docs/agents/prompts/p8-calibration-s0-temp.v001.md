# P8 60% 约束恢复 S0 临时规划 v001

2026-11-30。基线 `4f3bacc`。规划者 `/root/s0_temp`，实际 `gpt-6-astra/high/fork_turns=none`。本文件是临时规划，不是 Claude 原文。root 报告亲自查看原 Claude 会话，页面显示免费消息额度至 Asia/Shanghai 20:00 恢复，故按 AGENTS 的临时替代授权派发。Claude 第 108 条原回复保留在 [原方案](p8-calibration-ext-claude.v001.md)，其历史来源不改写。本文件须由 root 通过 G1 后才实施。

## 事实、目标与尚未验证的推导

已读取 AGENTS、[工作包](../../work-packages/p8-calibration-ext.md)、[批准范围](../../decisions/0008-e1-e2-calibration.md)、[试点派发](e1-e2-calibration-pilot.v001.md)、工程规范、review-gates，以及当前 construct、occupancy、propagation、records、events、methods、cases、contracts 和生成器 timing/resources/rng。`python tools/verify_source.py` 本次退出 0，三个原文全部通过。当前 construct.reconstruct 仅重建 seed 0；旧测试与历史审计保留。

工作包已记载历史三规模 R0、9 事件、33 方法计划、9 个有效配对。这里不声称重新运行该历史审计。root 只读预检报告：直接加 setup 导致三参考失效；原窗口直接替换且保持试点 H 时处理负载约 8.1%/4.4%/2.2%；以处理目标求最小 H 又使中大热点设备容量不足。这些是 root 提供的预检，实施者应重算并保存证据。

源码已确认：原日历子流在 timing.assign_times 中首次调用 selected，夜间 CLOSED 首次从槽 144 开始、周期 288、关闭 144 槽。原 H 短于 144 时，实例中没有 CLOSED 不等于设备未选择周期日历。MAINT 与人员禁用窗由另一个子流在原 H 上抽取；恢复时保留实际生成的那些窗口，不为扩大的 H 重新抽维护和缺勤。

本轮目的：在 S/M/L、seed 0/1/2、处理利用率 60% ±1 个百分点、紧度 0.25 的固定小样本上恢复 setup、设备日历、人员，逐级保存初排可行见证、真实 CP-SAT 初排、单设备三档停用及中性恢复验证。仅 R3 做 E1/E2 方法比较。每个预登记格子都记录，不能替换种子。仍是离线工程校准，不能称为正式结果、原分布恢复完成或对正式矩阵的覆盖证明。

下面的双区域受控构造是本规划的工程方案，尚未实跑。root 提供的九案容量余量和技能检查支持可尝试，不替代最终独立 validate。设备能力、唯一兼容和热点结构仍受控，恢复的是指定资源约束而非原生成器全部分布。

## 冻结的共同契约

1. 不改生产调度、Validator、方法定义、指标、E2 单设备阈值、截止授权、原设计和既有配置。禁止 CP-SAT 搜索构造/恢复见证、禁止把构造见证作 hint 或初排。方法基准仅来自既有 CP-SAT，10 秒、8 workers、案例 seed；允许结果不确定，保存真实结果，不反复求解挑更好基准。
2. 唯一目标为 `W_proc / C_net`；W_proc 含 demand 不含 setup；另列 setup 工作量、W_occ、W_occ/C_net。设备禁用窗先合并后扣容量，事件后容量另列，不能要求停用后还保持 60%。三位小数权重沿用现有规则。
3. 截止严格为任务自身 `release_i + ceil(Fraction(13,4)*(ref_end_i-release_i))`，不改成实验 release、不裁剪到 H；H 至少 max(deadline)+1。不存在本轮的“最小 H 校准”规则。不得靠增大开放容量降低处理目标或改变 duration、需求、setup、缺勤以让方法成功。
4. 初排可行仅由独立 validate 通过的见证证明；不可行仅由可重算证书或明确 solver INFEASIBLE 证明；无参考、无恢复见证、UNKNOWN、预算耗尽均为不同的未决状态。证书检查通过本身不是可行。
5. 原始生成器输入和校准差异都落盘。每份产物由 ArtifactStore 新建 kind=experiment 运行，不覆盖已完成目录；manifest 保存配置原字节/hash、代码/Git 状态、来源输入与关联文件 hash。产物不入库，测试只写 tmp_path。
6. 本轮仅 S0。U1 正式纳入规则、U2 CP-SAT 见证 fallback、U3 新截止公式与占用目标不采用；S1/S2/810 全矩阵/线上 B1/D7 不开启。真实新业务决策只暂停依赖部分。

## A：构造与约束恢复

先保留“直接替换”的独立诊断分支，随后执行明确命名 `controlled_overlay_v1` 的主分支。不得把叠加开放限额写成“原日历完全替换”。

### A1 直接替换诊断

对历史 seed0 三例，分别记录原受控实例直接加原 setup、将受控 blocked 替为原生成器 blocked、再恢复原人员与任务 requires_person/required_skills 的结果。保留 H、任务和截止，重验旧参考并运行现有容量/传播证书；报处理/占用负载、参考失效原因、证书或未决。不据此筛除主分支案例，不要求求解器，也不扩成搜索最小 H 的新框架。

### A2 固定构造规则

每个 scale/seed 生成一次原始 `generate_instance(scale, .6, .25, seed)`。确定性拓扑序每次选字典序最小 ready task；k=ceil(2N/3)，前 k 任务固定 d01、duration=3，其余按拓扑序轮派非首设备、duration=18；容量和 demand 都为 1，DAG/lag/任务类型/原权重保留。任务全部 PENDING、now=0。R0 seed0 调现有 reconstruct 原样；seed1/2 在新模块按相同公式泛化，明确是新生成 R0，不做历史逐字节声明，也不改旧 reconstruct。

R1 使用原 setups，关闭人员与原日历；R2 在 R1 上恢复原 MAINT 和周期 CLOSED；R3 再恢复原 persons（技能与原禁用窗）、每任务原 required_skills/requires_person。R1–R3 使用相同确定性构造算法和固定参数，各级可以重建参考与开放限额，故报告明确：这是逐级可行校准族，不是只有一个字段不同的因果消融。

周期日历按 `streams(seed)["calendars"]` 的首次 selected 调用和原 GeneratorParams 重放设备集合，调用现有 closed_windows 扩至最终 H。对原 H 范围与原 blocked 的 CLOSED 必须一致。记录 closed 设备集合、子流名与规则、原 H、扩展 H；扩展部分标 `replayed_periodic_closed`。维护窗与人员窗保持原实例的值；不得重新按扩大 H 抽取。日历来源与限额来源分别保存，实例可按 Validator 既有语义保留重叠，容量计算去重。

构造采用简单串行放置，不需要通用 SGS 搜索框架：

- 在固定拓扑顺序上构造两份热点排程，第一份在区域 A，第二份在其后区域 B；两个区域不相交且至少隔 1 槽。每个处理区间前含实际 setup 的设备占用区间，放置遵守设备原日历、前驱 end+lag、release，R3 还选择合格且处理区间可用的 person；相同可开工时取 person ID 最小者。全局串行处理便于保证人员互斥，但设备 setup 与人员占用按 Validator 各自口径处理。
- 区域边界包住本区域全部热点设备占用。非热点任务在两区域结束之后串行排，前驱下界取两份热点计划中较晚完成的值，产生两见证共享的同一尾部。尾部 release=该参考处理 start，热点 release=0。第一份为 ref，第二份为 alternate。尾部 setup 可位于其 release 前，须以现有 Validator 实际规则核验。
- 先以 `sum(critical duration+setup) + k*max_lag`（至少1）作区域 A 起点；如 alternate 不满足按 ref 算的截止，起点依次翻倍，最多 16 次。每次从输入重新确定性放置两区域和尾部，记录起点、失败任务/规则和输出 hash。不得依据 CP-SAT 或方法表现选择起点。无可放置、H 超过生成器既有 H_MAX_SLOTS 或 16 次仍无见证就记录未决，不放宽截止。这是偏移尝试上限，不允许更改种子、任务/区域结构。
- 先只开放两见证所有设备实际占用区间的并集；不把日历间隙或等待间隙默认开放。热点设备只开放两个区域内这些区间，永不加热点空闲容量。原禁用窗口与开放占用必须无交集，遇到交集是构造缺陷。
- `C_target` 为使 `abs(W_proc/C - 3/5)` 最小的正整数 C，平局取较小；本固定处理量可精确等于 60%。若占用并集容量已超过允许范围，不继续调参数，记录 CAPACITY_TARGET_UNMET。否则按非热点 device ID、slot 的固定顺序，从原日历合法且尚未开放的槽补到 C_target；可合并连续片段，禁止逐槽永久保存巨量 JSON。H 为覆盖截止的 H，不因填充不足任意扩展；不足则记录构造未决。不得把被原 CLOSED/MAINT 禁用的槽计作填充。
- 限额 CLOSED 为设计开放集合在 [0,H) 的补集，再叠加原资源窗口。计算净开放容量，必须在 [59%,61%]。两份完整计划均以最终实例独立 validate；保存完整报告。未通过不得标 accepted。

双区域为何有用：每份热点完整见证都能独立放入一个区域；热点设备仅在两区域开放，所以任何合法 CP-SAT 基准的 k 个热点任务必落在这两区域之一，至少一区包含 ceil(k/2) 个，S/M/L 均超过全任务的 30%。停用该整个区域时另一完整见证理论上仍可用。轻中档还须在实际基准上找端点并重验，不能以该计数论证代替实测。这个论证不保证 CP-SAT 在 10 秒内产出初排，也不保证 B2/M 表现。

## 冻结的并行交接接口

A 独占 `s0_schema.py`。B 按本节先用小型字典 fixture 实施，A 模块落地后接入；B 不写 schema。允许类型实现的工程细化，但字段含义与依赖方向不变。JSON 用项目既有 Instance/Plan 的 model_dump(mode="json")，整数槽不改单位。

`S0CaseRecord` 必含：schema_version=1、case_id（family/gradient/scale/seed）、family、gradient、scale、seed、status、reason、instance（失败可空）、source_instance_sha256、instance_sha256、reference（可空）、alternate（可空）、regions（按A/B顺序各 device_id/start/end；R0也给出）、provenance、metrics、validation、attempts。provenance 保留原始输入文件关联、周期日历来源、限额窗口和改变字段；metrics 保留整数 W_proc、W_setup、W_occ、C_net 及比例分子分母。证书和参考按记录路径/hash关联存储，不放进 Case.metadata。

A 的公共纯函数 `build_s0_case(scale, seed, gradient, config) -> S0CaseRecord` 不 IO、不调用求解器。`s0_build` 显式输出 run 内 `cases/index.json`，索引含所有预登记 36 格（R0–R3 ×3×3）及每格状态/文件相对路径/hash，直接替换诊断另外登记。B 读取且验证 manifest、index、配置和各文件哈希，缺格拒绝或明确 incomplete，不能偷偷缩小分母。schema 中见证字段仅供认证进程读取。

B 的认证产出 `certified/index.json`：每 case_id 的 source 实例 hash、真实 CP-SAT 基准与状态/hash、每严重度的 event/hash、实际 hit/waiting、事件后 instance/context/hash、恢复见证/hash及校验报告、候选尝试/拒绝原因。方法专用目录 `method_inputs/` 仅含标准 Case JSON；不含 reference、alternate、regions、人员构造决策、证书、来源见证路径。Case.metadata 只含常规实验元数据和 source case_id/hash。

方法进程只读取该干净输入目录及 manifest，调用 `execute_method`、`measure`，不 import 构造/认证模块、不接受完整 S0CaseRecord。输出既有 `{case,result,row}`，ResultRow 列不变；梯度关联放独立 link 索引。认证前后保存 hash，方法结束审计再比对。见证虽然与方法同属受控实例，只作为可行性证明；不得人为消除输入本来就可推知的结构，防泄露指显式数据和代码通路隔离。

## B：实际初排、停用认证、方法与审计

每个 accepted 格仅调用一次初排 CP-SAT；保存 plan/status/reasons/gap/elapsed。独立 validate 成功才能后续。R0/R1/R2 只做初排与三档认证；R3 才执行原 E1 cp_sat/edd 与 E2 b2/b3/m。E1 cp_sat 用该格已记录的首次初排结果，不再求一次冒充同一基准。B1 NOT_RUN。

事件固定 DEVICE_OUTAGE、now=0、单设备 d01、范围限制在单一区域。对每区构建端点集合：区域边界、实际热点 processing start/end，以及每个 start+1（裁剪在该区域），去重；枚举所有 start<end 对，排序 `(end-start, device_id, start, end)`。按 light/medium/heavy 各自扫描同一排序表，每档最多 50,000 唯一候选；规则用现有 direct_affected 的整数计数：0<hit 且100hit<10waiting；10waiting≤100hit≤30waiting；100hit>30waiting。区域整窗也是候选，不依赖方法表现。

命中后用原 `prepare_raw` 和 snapshot/context 路径得到真实方法实例；按 reference、alternate 固定顺序验证恢复计划，必须调用独立 Validator 并传正确 base/context/events，不能仅在无停用原实例上验证。首个分类且恢复验证均通过者即冻结该档事件。全部失败记录 SEVERITY_NOT_REALIZED / WITNESS_NOT_FOUND、已扫描数和每类原因；这不是不可行。无需另造 CP-SAT/EDD/SGS fallback。如果两份见证不能适配正常 context，应报告工程缺口并定向修复认证，不修改生产上下文语义。

将 R1→R3 ×S/M/L 的覆盖表逐格展示：预登记数、构造可行、初排有计划、三档事件/恢复成功；表内保留种子。目标每级每规模至少一例完整初排和三档可恢复，同时完整记录全部9例尝试；若不足，工程诊断仍可交付但该资源级覆盖未验收，不能称为 S0 覆盖完成。R1 可单独先交付，不等待 R3；执行顺序固定 R0/R1/R2/R3，再 S/M/L、seed0/1/2。

方法不得因失败回头换事件、基准、实例或偏移。R3 所有满足认证条件的 E1/E2 尝试都留行，B2–M 有效配对仅两者均独立校验成功且输入/事件 hash 一致；分别报告计划产出、有效率、配对分母及被排除原因。允许配对为零，如实列缺口；本轮没有“为了配对必须调构造”的验收要求。

`s0_audit` 离线读取显式 cases/certified/methods 路径，重算配置预登记集合、所有字节/hash与关联、处理与占用量、逐窗净容量、来源日历与未变人员字段、截止公式、每参考/恢复/正式计划 validate、实际严重度、所有方法行和完整配对。audit 不调用任何求解器、方法、仿真或 LLM。查出不一致非零退出，列首个差异；配置/实例合法空白的字节变动也必须被文件 hash 检出。

## 执行有界性与命令

新增配置 `experiments/configs/calibration/s0_v1.yaml`：固定 scale=[S,M,L]、seeds=[0,1,2]、gradients=[R0,R1,R2,R3]、target_processing=0.60、tolerance=0.01、tightness=0.25、offset_attempts=16、candidate_limit=50000、solver_seconds=10、workers=8、max_wall_minutes=60。严格校验，不允许 CLI 临时覆盖改变预登记；所有随机性若确需使用，只能项目稳定子流且记录目的，本算法本身不需随机顺序。

入口：`python -m experiments.calibration.s0_build --config experiments/configs/calibration/s0_v1.yaml [--dry-run]`；`python -m experiments.calibration.s0_certify --cases-run <path>`；`python -m experiments.calibration.s0_methods --certified-run <path>`；`python -m experiments.calibration.s0_audit --cases-run <path> --certified-run <path> [--methods-run <path>]`。dry-run 报36格、不落盘。真实运行启动时记录总截止时间，阶段完成或耗尽时显式结束 manifest；预算耗尽记 incomplete，不能重开预算无限续跑。允许在同一总预算内按已完成案例从只读运行另建 continuation 运行，关联父运行并拒绝重复已完成格；非必需，优先简单顺序运行。所有命令使用项目 Python3.11，路径通过显式 CLI，不写死历史 artifacts。

## 自包含实施派发 A 全文

你在 `D:\Default\Replan-mutil agent`，基线4f3bacc，是 S0 构造专项，实际配置必须 `gpt-6.1-terra/high/fork_turns=none`；不可用报告，不替换。你不提交/推送/改Git/派人。先读 AGENTS、工程规范、工作包、ADR0008、历史试点派发、本文件全部正文，并运行 verify_source。以本文件冻结共同契约、A1/A2、并行接口、预算为全部实施规范；Claude原文只提供背景，有冲突以本冻结派发为准。

独占写入：`experiments/calibration/s0_schema.py`、`s0_config.py`、`s0_calendar.py`、`s0_reference.py`、`s0_construct.py`、`s0_build.py`；`experiments/configs/calibration/s0_v1.yaml`；`tests/experiments/calibration/test_s0_config.py`、`test_s0_calendar.py`、`test_s0_reference.py`、`test_s0_construct.py`、`test_s0_build.py`；`docs/agents/handoffs/p8-calibration-s0-construct.md`。可在 artifacts/tmp/p8-calibration-s0-construct/ 经 ArtifactStore 做探针。B 的文件与所有旧模块只读；不改旧 construct/reconstruct、旧测试或 __init__，不改 src/tools/原配置/原文/ADR/进度/工作包。若需更多文件先报 root，不擅自扩范围。

先把 schema 的公共签名和 JSON 字段通知 root/B，再实施构造。新增测试须不依赖任何历史 artifacts checkout：R0 seed0 与旧 reconstruct 做内存等值，seed1/2只验证确定性和规则；R1/R2/R3 固定九案覆盖构造与两份计划 validate；日历子流选择和原 H 截断匹配，跨144/288边界、MAINT重叠、人员资格/缺勤、setup占用、截止13/4精确计算、原输入不变、并集与填充的逐槽小型 oracle、目标不足与无技能的失败状态。把初排/各方法 monkeypatch 为抛错后构造仍成功。不要把 full-size CP-SAT 放进单元测试；真实求解由B跑并留档。生成CLI/manifest使用临时ArtifactStore测试，dry-run无文件。保留诊断失败而非删案例。

执行本专项测试、改动范围 ruff/format/mypy、layout、verify_source、diff --check，记录实际命令与结果，不跑全仓check（root统一）。交接列文件用途、确定性策略、来源、未验证推导、每格状态、负载、两份参考验证、run路径/hash、失败和模型配置。不能为达到覆盖调整 frozen 参数；失败报 root。交付后保持可定向返工。

## 自包含实施派发 B 全文

你在同一工作目录/基线，是 S0 认证/方法/审计专项，实际 `gpt-6.1-terra/high/fork_turns=none`；不可用报告，不替换。不提交/推送/改Git/派人。先读上述共同阅读资料及 experiments/contracts、cases、events、methods、metrics、outcomes、run、现有 calibration records/audit 和 ArtifactStore。遵循本文件全部共同契约、接口及B章。A模块未落地时用纯合成fixture实施，不写A文件，不等待历史artifacts。

独占写入：`experiments/calibration/s0_events.py`、`s0_certify.py`、`s0_methods.py`、`s0_audit.py`、`s0_report.py`；`tests/experiments/calibration/test_s0_events.py`、`test_s0_certify.py`、`test_s0_methods.py`、`test_s0_audit.py`、`test_s0_leakage.py`；`docs/agents/handoffs/p8-calibration-s0-certify.md`。可在 artifacts/tmp/p8-calibration-s0-certify/ 经 ArtifactStore 做探针。A文件与全部现有源码只读；root拥有工作包、进度、来源和Git。不得新增依赖。

新增测试：实际分类的0/10/30边界与候选字典序、区域整窗和setup-only碰撞（不能把setup碰撞算处理直接命中）、正确prepare_raw/context下恢复计划、见证失败与UNKNOWN/INFEASIBLE分离、首个合法事件冻结后方法失败不重选、同格只调用一次初排、所有预登记格和缺失分母、零配对与部分配对。方法函数/求解器以小型stub测编排，不用stub声称真实实验通过；运行认证时用真实CP-SAT。方法侧AST检查不能import构造/认证/见证模块，运行时将这些读取入口改为抛错，独立方法运行仍成功；给见证注入独特标记，断言干净Case序列化不含该标记与见证路径。审计测试将求解器、方法和LLM改为抛错仍成功；独立篡改配置、合法空白字节、来源关联、基准、事件、见证、方法行、配对集合均被拒绝。全部fixture在tmp_path通过ArtifactStore生成，不读本机历史路径。

A交付后按固定顺序做实际build/certify/methods/audit，总预算60分钟；每梯度至少保留可读状态，R1结果不因R3失败被丢弃。记录实跑命令、状态/耗时/真实solver结果、所有验证和摘要、比例分母、case/event/input/hash、完整配对与失败，明确哪些是单元stub哪些是真实调用。执行专项tests、改动范围静态、layout、verify_source、diff --check；全仓check由root统一。不得把缺少初排或方法计划填为参考见证，不能把未执行写通过。

## 独立 G3 派发全文

你在同一工作目录，实际 `gpt-6.1-terra/high/fork_turns=none`，不可用报告、不替换。独立于A/B，只读全部实现/证据，不读作者会话，不提交、不改代码、不派人。只写 `docs/agents/handoffs/p8-calibration-s0-review.md`；独立探针经ArtifactStore放 artifacts/tmp/p8-calibration-s0-review/，测试可用临时根。root提供基线/实现diff与实际cases/certified/methods运行路径。本文件、AGENTS、ADR0008、工作包构成审查合同。

审查范围与不变项、全部预登记格与无挑种子/方法反馈路径、日历子流重放来源及原窗口未改变、处理目标/含setup占用分别记录、任务自身release截止、H不裁剪、双区域实际占用而非间隙计容、非热点填充合法。自己写小型逐槽oracle重算净容量；对全部接受案例逐个validate两参考，抽查人员资格/禁用窗与原输入逐字段一致。核对初排10s/8 workers且只一次、UNKNOWN不是不可行，复验全部实际事件分类与post/context下恢复，整区域论证成立与轻中实际证据。不得仅因代码给出数学论证就声称实际三档覆盖。

核对防泄露的静态和独立运行时探针、方法专用输入边界、没有参考hint/CP-SAT fallback、每条真实方法计划validate并重算指标/配对分母。独立篡改来源运行声明与合法JSON空白，确认均拒绝。以无历史artifact环境生成最小fixture，跑s0审计（求解器与方法调用禁用）和针对测试，确认测试不依赖作者机器路径；旧历史回放保持不变。检查预算/incomplete、阶段覆盖与结论措辞，R1/R2/R3缺口逐项披露，U1/U2/U3/S1未被暗中采用。

输出 ACCEPT/REWORK/ESCALATE、按文件:行定位的发现、复现步骤、实际命令和证据、未核实项、模型/推理/fork。分别写“代码工程验收”和“资源级覆盖验收”；缺乏某规模实际初排/三档恢复则对应覆盖未达，不可把工程诊断通过等同S0完整成功。无需重复全仓check；返工由同一reviewer定向复验。root最终统一check、更新进度并按既有Git授权普通提交推送、核对远端SHA。

## 本轮决策边界

受控叠加开放限额、保留原任务需求技能/禁用窗、重放周期日历及确定性偏移属于用户已批准研究样本构造中的工程细化，root须在G1明确接受；不是批准高负载正式纳入、改变利用率目标或截止语义。如未来要求“原日历替换后禁止任何额外限额且仍保留固定唯一热点、60%、原H”，应携直接替换证据向用户裁决，不伪造可行性。本轮独立可执行的R1与受控叠加校准不依赖该未来裁决。
