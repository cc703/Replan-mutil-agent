# E2–E5 可行基准实施计划与逐字提示词 v001

日期：2026-11-29。来源：临时 planner `/root/research_baseline_plan`，实际派发 `gpt-6-astra/high/fork_turns=none`。Claude 原会话本轮 IAB 启动失败；本文不是 Claude 输出，不改写历史来源。G1 由 root 审查后生效。本规划只写本文件；其他文件只读，未执行模型、实验、源码修改或提交。用户已批准：E1 自然采样；E2–E5 构造并锁定可行基准；重扰动仍严格直接影响超过30%；主要比较可行率、稳定性、耗时。详细授权见 `docs/planning/research-execution.md`、`docs/work-packages/research-baselines.md` 及 root 登记的 ADR 0008。

## 1 范围与已有证据

已读 AGENTS.md、review-gates、coding-standards、执行计划及工作包、实际 experiments/config.py、cases.py、events.py、slots.py、run.py、reporting.py、contracts.py、rolling.py，生成器与领域模型。现状：cases 对自然实例调用初始求解器；E5 换网格再次求初始解；E3 强度目前主要是2/3/5事件数。旧路径保留不变，新口径显式启用。E1 已完成810案例，本包不重跑、不改分母。重探针和95%容量探针只说明构造可能，不是随机正式样本验收。

不修改生产求解器、校验器、目标函数、模拟器业务规则，不加依赖，不改源设计。合成见证是研究输入，所有候选仍经过原独立校验器。B1 未有费用授权，不发任何真实模型请求；D7/E6 正式标注、三次模型评测及论文结果发布在本包外。

## 2 冻结接口（并行所有权边界）

A 创建 `experiments/feasible_contracts.py`，只依赖领域模型、既有 Pydantic/typing，不导入 config/cases：

- `BaselineSettings`：`strategy: Literal['natural','constructive_v1']='natural'`；`max_attempts: int=20`（正数）；`utilization_tolerance: float=0.01`（0至0.05）；`alignment_minutes: int=10`（正整数且5的倍数）；`catalog_path: str | None=None`。catalog_path 是运行数据引用，不参与生成指纹。配置只允许既定合法类型，拒绝 bool 充当整数及非有限值。
- `BaselineResult`：`instance: Instance | None`、`base: Plan | None`、`metadata: dict[str, JsonValue]`、`rejections: list[dict[str, JsonValue]]`、`failure: str | None`。成功同时有 instance/base；失败不冒称通过。metadata 不包含墙钟时间。
- `EventBundle`：`anchor: DeviceOutage | None`、`sequence: list[DeviceOutage]`、`metadata: dict[str, JsonValue]`、`failure: str | None`。anchor 缺失与 sequence 缺失分别记录，sequence 缺失不让可用的 E2/E4/E5 锚失效。
- `construct_baseline(scale: str, utilization: float, tightness: float, seed: int, *, settings: BaselineSettings, decimals: int) -> BaselineResult` 位于 `experiments/feasible.py`；不读写文件、不求解、不修改输入。
- `build_event_bundle(instance: Instance, base: Plan, severity: str, *, search_limit: int) -> EventBundle` 位于 `experiments/feasible_events.py`；不使用方法返回值。纯确定性枚举，不调用 solver。

B 在 ExperimentConfig 增加 `baseline: BaselineSettings = Field(default_factory=BaselineSettings)`。旧 YAML、已有 smoke/research 配置继续默认 natural；新增正式 `research-feasible.yaml` 与工程 `smoke-feasible.yaml` 显式 constructive_v1。即使一个配置同时含 E1 和后续实验，E1 仍走原 generate_instance，后续另构造；不把 E1 的自然实例换成见证。自然路径既有异常/结果语义不变。

B 提供 `experiments/baseline_audit.py` 模块命令 `python -m experiments.baseline_audit --config PATH`，使用 ArtifactStore 生成基准目录；提供 `experiments/baseline_store.py` 的 `load_baseline(catalog_path, scale, utilization, tightness, seed, settings, decimals) -> tuple[BaselineResult, dict[str, EventBundle]]`。读取须核对配置生成指纹、文件哈希和语义校验；路径限制在指定 catalog 根内，不越界跟随输入路径，不覆盖完成运行。审计配置源可含 catalog_path=None，消费时允许改 catalog_path 以及实验子集/重复/方法/求解预算，但生成指纹必须匹配。生成指纹包括版本、规模条件、seed、精度、对齐、容差、尝试上限及事件搜索上限；不包括墙钟、方法、repeat、实验排序、敏感性水平。

B 提供 `convert_baseline_plan(base, source_minutes, target_minutes) -> Plan` 于 slots.py：只在所有 assignment 边界可精确表示时直接映射，否则抛 ValueError；映射后由调用者用转换后 Instance 独立校验。该 API 只服务新路径，旧 E5 再求解行为保留。

## 3 可行且随机的研究分布

采用见证优先生成，不从重规划效果反向选样。任务/设备/组数保持 S=(20,5,6)、M=(60,10,15)、L=(150,20,35)。本生成族允许与自然生成器不同的工期和日历分布，报告必须说明其条件构造性质，不能声称沿用了自然3–18槽工期分布或真实实验室负载。

1. 全部输入与见证以5分钟槽存储，物理边界落在 alignment_minutes（正式10分钟）网格。固定 UTC 起点与原生成器相同。设备容量、任务 demand 初版均为1；任务均 PENDING、now=0。任务和设备 ID 稳定，Plan ID 由生成指纹确定，不含 UUID/时间。用 NumPy Generator/PCG64、SeedSequence 显式整数种子序列，条件按稳定十进制编码，子流名称对应固定整数。禁止 Python hash()、全局 random、方法/实验次序改变抽样。
2. 每个 requested seed 的 attempt 从0起，固定上限20；资源、工期/排序、分组/边、日历、技能、释放/截止期各自独立流。记录 requested seed、attempt、流版本和失败原因；重试不换成下一个种子补位。重试只根据事前声明的合法性/利用率条件，绝不看扰动后的方法结果。同一 seed/条件在不同 repeat 和 E2–E5 得到同一物理样本；repeat 只改变求解随机种子。
3. 先随机选关键设备，使其承担 k=floor(0.3*N)+1 项（S7、M19、L46），其余任务随机平衡分到其余设备。各设备加工总工作量近似一致：关键设备任务较短，其余设备按任务数分配较长工期，均有非退化随机抖动。工期规模选得足以在95%利用率保留准备和必要空隙；不强行限制为自然工期。允许工程方固定一个足够大的基本工作量常数并记录版本，不允许逐方法调整。
4. 每台设备顺序安排其任务，使用少量非零准备时间（注意现实现为加工开始前的设备占用）、随机小空隙；确保首项准备开始>=0。分配一组可用人员，技能需求至少含非空技能案例，见证人员在该任务全加工区间可用；一设备一名基础人员可作为简单保证，额外人员和备选技能依随机流生成。每个任务至少兼容见证设备，可随机加入类型一致的备选设备；不要求扰动后一定有解。人员、准备和兼容规则必须真实进入模型而非只写 metadata。
5. 组数和每组至少一个任务固定。组内按见证时间顺序选取满足前项结束+lag<=后项开始的边，保持 DAG；记录组大小、边数、深度和实际 lag。不靠事后删掉验证失败的边保证通过。若某组没有合法可连边，如实记录；整个实例应有实际生效的先后约束。
6. 先计算含准备占用的最小设备可用空间，再确定足够大的对齐 horizon。在见证占用之外（包括准备区）分配 CLOSED/MAINT 窗口，使总可用容量 A 接近 W/u，W=sum(duration*demand)。可用容量用每台设备阻塞窗并集后乘capacity求和，不能重叠重复扣除，也不减人员窗或准备时间。优先只关闭尾部或无占用空隙，按固定随机顺序分配关闭量；保留加工和准备区。若最小可用空间>W/u容差所允许空间，拒绝本 attempt，不能伪报利用率。目标误差 abs(W/A-u)<=0.01；报告W、A、target、actual、日历关闭比例、horizon与工期分位数。通过对齐粒度扩大工作量使离散误差小于容差即可，不需复杂优化器。
7. 释放时刻取不晚于见证开始且在对齐网格的随机值（可更保守不晚于准备开始）。截止期采用固定公式 `min(horizon, end + q*floor(3*(1-tightness)*duration/q))`，q=alignment_minutes/5；level 沿用 NEGOTIABLE 默认但仍按现有校验器执行，不暗改硬约束语义。报告实际 slack/duration 分布、截断次数；tightness 高意味着额外裕量更小，不能仅改变标签。若参数网格导致条件实际等同必须报告。
8. 人员缺勤窗只选不占用的间隙；权重按既定三位精度生成，所有字段组装后 Pydantic 校验，再调用独立 validate(instance,base)。只接受报告无违规且达到利用率容差的见证。保存独立报告；失败按 reason/violation 分类保存。不能捕获所有异常伪装成采样拒绝：编程异常使运行 failed。

日历校准、关键设备集中、capacity=1、工期重分配是该构造样本族的明确限制。正式报告比较的是在该族中的方法行为，不外推为自然样本性能。用随机基准覆盖验证代替只复制已有人工探针。

## 4 单事件与 E3 序列

沿用 direct_affected 的待执行任务集合和半开加工区间。所有选样在方法运行前完成。阈值以整数交叉乘积核验：轻 0<hit 且100*hit<10*waiting；中10*waiting<=100*hit<=30*waiting；重100*hit>30*waiting。30%恰值不得进入重档；setup-only 接触不能算直接影响。

对每档在同一锁定基准上确定一个 anchor。轻取一项短窗；中优先关键设备上约20%任务的连续区间；重优先覆盖关键设备全部k项的紧区间，不优先全 horizon 停用。搜索顺序稳定，去重后最多 event_search_limit；不足保留 no_single_event_in_severity_band，不换样。不改旧 events.py 的公开 natural 行为，新函数可复用 direct_affected。保存候选计数、窗口和物理分钟、hit/waiting、精确分子分母、event hash、实例与基准 hash。

E2/E4/E5 anchor 完全相同，不能分别 select 或由参数水平重选。E3 仍固定轻2、中3、重5外生事件；首个按时间的锚不一定是列表第一项，metadata 标明 anchor_index，序列包含完全相同 anchor。额外事件从见证加工区间稳定枚举短故障，任意同设备的事件窗口必须不重叠；允许不同设备窗口相交。事件排序按(start,device,end)，事件唯一。优先留出足够额外窗口，不把关键设备全时域停用再叠加同设备故障。合法性须经实际 simulator.inject/run smoke 核验，不能假定新故障与既有 CLOSED/MAINT 的重叠一定合法；如不合法只跳过该候选并记录，不修改实例。额外事件不要求均达到 anchor 强度。

明确报告 `anchor_severity` 与 `sequence_count`；序列中每个事件都记录相对原基准的 hit/waiting，而非声称2/3/5事件每个都是轻/中/重。真实滚动状态上的实际受影响数可随方法改变，作为过程观测，不能倒用来筛选序列。原基准 waiting 分母与滚动时点 waiting 分母分开命名。相同外生哈希、scenario、工期子流/seed供全部方法，内生 overrun 时点不同不算外生配对失败。无法凑够指定序列记 sequence_unavailable，仍保留 anchor 给其他实验。

## 5 E5 与不可变证据

正式新配置全部见证、准备、日历、释放、截止期、lag、事件边界10分钟对齐，故5/10直接转换 assignment，既有 convert_slots/convert_event 负责模型转换；两种网格都独立校验。必须验证非零准备+紧邻任务的具体反例，root 已在人工探针观察到简单 ceil start/duration 会造成 V2 冲突，不能重用该近似算法。

非 slot 参数轴完全复用原 instance/base/event；slot 轴使用同一个物理输入与见证映射。`physical_sha256` 覆盖扰动前 Instance、base.assignments、anchor（不含 wall time、Plan metrics、方法参数）；另保存 physical_instance/base/event 三个 hash。转换后强度重新计数并报告是否仍在原档，禁止重选事件或初始求解来修复粗网格。任意自定义非整除网格无法精确映射或验证不通过时保留 `case_not_representable_on_grid`/`retimed_baseline_invalid`，不得偷偷删掉该参数水平。5/10正式矩阵预期应全可表示；全缺失是实施失败，不能只靠失败计数宣称支持 E5。

审计目录先固定810份扰动前 instance/base/validator报告、每份三个 EventBundle（2430锚和对应序列）以及拒绝链和索引。accepted input 是内容不可变的 ArtifactStore 产物；运行消费时核验哈希，不改完成目录。catalog 每条记录有条件键、生成参数版本、路径/哈希、接受/拒绝状态。耗时单列 run/audit timing 文件，不进入 case identity、physical hash 或构造稳定 metadata。input_hash 继续使用现有语义输入，metadata 的构造耗时不污染配对。重规划 input.json 是 prepare_raw 后实例，不能拿它替代原始证据，须保留 catalog 引用及哈希。失败样本仍有请求条件记录和失败方法行；不把失败的构造冒充自然实例成功。

## 6 验收、计数与时间

G2 必须实际完成以下层次，逐层标明实际运行与未运行，不能用 toy 宣称正式覆盖：

1. 回归/边界：旧默认配置和自然路径不变，旧E1输入hash用改动前同配置/同seed的黄金清单锁定回归，不能仅比较任务数；不同实验顺序/不同 repeat/不同 solver预算构造内容相同；改 seed 内容变化；失败/达到上限的完整拒绝链；输入不变；人员/准备/日历/先后/截止期负例被独立validator拒绝；利用率并集手算oracle；轻/中/重10%/30%边界；catalog篡改/缺失/参数错配被拒绝；source文件保护。包含E5准备冲突反例、精确映射成功、非对齐失败，E3哈希/非重叠及实际引擎接受测试。
2. 真规模全基准审计：S/M/L×u={0.6,0.8,0.95}×t={0.25,0.5,0.75}×seed0..29，即810请求、每个物理cell30 seeds、2430强度锚请求；独立校验810基准，核验每档强度、E3全序列、5/10转换，生成每条件覆盖表。逐种子保存接受/拒绝/事件缺失，未接受者不补抽隐藏。原则验收目标每cell30有效基准和三档事件；若达不到需披露真实覆盖并 REWORK 或 root 明确保留缺失的工程阶段，不允许标为正式满覆盖。只做首批验证时名称必须含 engineering/smoke，30 seed验收仍未完成。
3. 真运行接入 smoke：S/M/L各取seed0，覆盖u={0.6,0.95}、t={0.25,0.75}（12物理案例），三档强度及全部E2–E5、全部离线方法和E5参数水平。可先执行S/M两例排故，但最终不能止于两例。使用同一 catalog 子集、保留10秒/8线程正式参数；共540 cases（E2/3/4各36、E5 432），算术以 matrix_size 实际输出复核，不采用口头数作为证据。对应 E2 108、E3 108、E4 180、E5 432 = 828方法行。每个实验须证实真实进入调用；区分方法真实no_plan（研究结果）与缺少输入的skipped，不强制每个高负载重扰动可修复。预先指定S、u=0.6、tightness=0.25、seed0、轻扰动为候选成功路径验证点：至少一个实际候选经独立校验通过；若失败保留结果并调查生成/接入，不允许看结果后换seed挑成功。不足时标记验收未满足而非宣称成功率。若某实验全无有效方案需调查并报告，不能预设成功率。若耗时过长可分批，原矩阵不得静默缩减。
4. 真实重跑复现：同一配置至少独立生成一次完整810基准内容哈希清单，全部一致；真实方法解及时间不要求确定（8线程），只要求固定输入/事件。审查者独立复算样本计数、关键哈希、利用率和阈值，不以测试桩冒充真校验。
5. 基准准备秒数与方法elapsed_s分别报告。可行率提供 requested、base accepted、event eligible、method attempted、generated、valid、timeout/error/invalid计数；主要方法可行率以实际eligible attempted为分母，另保留全请求有效比例。方法配对质量/时间只取相同语义输入和事件、共同有效集合，明确N；全部尝试耗时另列描述。E3另列未完成任务、采用/拒绝/重规划次数与累计改动，不能把一次采用等同全部任务可行。延期保留描述项，不以全0当质量优胜证据。小样本统计标为工程/探索，不宣称论文推断。

正式离线方法行（1 repeat）：E2=7290；E3=7290；E4=12150；E5=29160（4+3+3+2=12水平）；合计55890。它们是方法行，不是 CP-SAT 调用总数；E3每行还有多次事件重规划，M内部还有候选求解。仅按外生2/3/5事件、每次10秒作预算粗估，E3约24300次重规划预算；非E3加E5的5/10/20秒差异，名义累计预算约741150秒（205.9小时），不是墙钟承诺；实际提前返回、无解与额外overrun/绘图IO会改变时间。必须由上述12案例实测分规模/档位耗时均值、P95、E3实际调用数与机器信息，再投影正式规模；构造审计单列，不能把55890×10秒当完整预计。正式比较按规模/实验分批，共用已锁 catalog，先完整小规模再中/大。当前包交付生成与完整基准审计、接入smoke、时间估计，不自动把全55890行写成已运行。

## 7 互斥写入白名单与顺序

A（生成/事件）唯一可写：experiments/feasible_contracts.py、feasible.py、feasible_build.py、feasible_events.py；tests/experiments/test_feasible_baseline.py、test_feasible_events.py；docs/agents/handoffs/research-baselines-generator.md。helper 只限 feasible_build.py；需新增其他文件先通知root，不能抢B文件。

B（配置/接入/证据/报告）唯一可写：experiments/config.py、cases.py、slots.py、run.py、reporting.py、baseline_store.py、baseline_audit.py、baseline_reporting.py；experiments/configs/experiments/research-feasible.yaml、smoke-feasible.yaml；tests/experiments/test_feasible_integration.py、test_baseline_audit.py、test_cases.py、test_slots.py、test_runner_contracts.py、test_reporting.py；docs/agents/handoffs/research-baselines-integration.md。原 tests 保留断言，只加兼容新路径的必要验证。artifacts 下只用ArtifactStore的新运行目录，测试临时目录按pytest规则。

C（独立审查）只写 docs/agents/handoffs/research-baselines-review.md；只读源码，真实验证产物用独立ArtifactStore运行。不得修改 A/B 文件。root 独占 AGENTS、工作包、执行计划、进度、registry、CHANGELOG、Git。A/B都不得写本计划或提交推送。

顺序：root G1 PASS→A/B按冻结API并行；B可先建壳但不得测试桩替代A真实验收；A交付→B完整审计和smoke→双方G2交接→C独立G3；REWORK交回原owner→C复审→root G4 N/A（已批准口径和工程委托，不含B1费用）→root G5。模型按当前非P7策略实施/审查 gpt-6.1-terra/high/fork_turns=none；不可用报告、不替代。文件范围/口径实质变化回root，不自行扩大。

## 8 给 A 的逐字派发提示词

你是研究可行基准生成专项，工作目录 项目仓库根目录。每条shell显式workdir。先读AGENTS.md、docs/engineering/review-gates.md、coding-standards.md、docs/work-packages/research-baselines.md，以及docs/agents/prompts/research-baselines-temp-plan.v001.md全文；本计划经root G1通过才实施。按本计划第2–4、7节实现确定性随机见证和扰动包，严格遵守A白名单。固定任务/设备/组数、10分钟对齐、关键设备k=floor(0.3N)+1，随机流与拒绝链可复现；调校日历达到目标利用率且公开构造分布，独立validator检查全部资源/先后/截止期。E3区分锚强度与序列频次，同设备窗不重叠。不得调用任何付费模型、修改生产solver/validator、业务规则或自然采样路径；不得按重规划结果筛样。先通知B冻结API已创建；完成纯模块边界测试，检查重/中/轻整数阈值、95%实际利用率、人员/准备/日历真实生效、输入不变与重复哈希。使用既有依赖，失败保留不伪造。只写你的白名单和允许的ArtifactStore验证产物；不提交、不推送、不改root文档或B文件。交接写出文件用途、实际命令/结果、未执行项、拒绝与分布限制、API偏差；完成后停写，等root反馈。

## 9 给 B 的逐字派发提示词

你是研究可行基准接入专项，工作目录 项目仓库根目录。每条shell显式workdir。先读AGENTS.md、review-gates.md、coding-standards.md、工作包与docs/agents/prompts/research-baselines-temp-plan.v001.md全文；root G1通过才实施。你唯一拥有本计划第7节B白名单。按第2节API接入A模块，保留旧配置natural默认与E1自然路径；新增明确开启constructive_v1的配置。实现ArtifactStore基准审计/不可变catalog，保存原始instance/base/validator、每档anchor/sequence、完整种子与拒绝链及哈希；运行消费校验catalog来源和内容，prep耗时不进入配对hash。E2/E4/E5严格同锚；E3共外生序列；E5只映射同见证，5/10全部边界物理对齐，非可表示保留失败，禁止重求初始解挑选结果。补充条件覆盖、真实分母、准备耗时分离及取样分布说明，不弱化已有指标/测试。实际完成810基准、2430锚的30seeds/cell全审计和复现哈希核对，再完成计划12物理案例全离线接入smoke、原回归与tools/check.py；分批执行并真实记录未完成范围，不能仅toy宣称验收。禁止B1在线调用；不改算法/validator或自然源生成器；不写A文件或root文档、不提交推送。交接须含运行路径、配置/代码来源、实际计数、有效率/失败原因、真实时长与正式规模估算。完成后停写。

## 10 给 C 的逐字派发提示词

你是独立工程审查者，未参与本次实施，工作目录项目仓库根目录，每条shell显式workdir。先读AGENTS.md、review-gates.md、工作包、docs/agents/prompts/research-baselines-temp-plan.v001.md和A/B交接，核对实际diff与证据。只可写docs/agents/handoffs/research-baselines-review.md，不能修源码；验证产物用独立ArtifactStore或测试tmp目录。复核旧配置自然路径/E1完全保留，生成器没有方法效果筛选或隐藏换seed，拒绝链和30seeds/cell真实覆盖；从独立validator、实际日历并集与加工工作量重算810基准和2430锚关键数据，检查10%/30%边界、关键设备集中与重档严格大于30%。核验构造分布公开、目标/实际util及deadline实际slack，不能把校准日历当自然分布。审查catalog完整性/篡改拒绝、prep timing与hash隔离、复现稳定性。检查E2/E4/E5同一物理基准/事件，E5准备冲突反例及5/10实际全可表示，没有重求或挑选新基准；检查E3锚强度和频次区别、同设备事件不重叠、真实注入/回放与同外生hash。核对12案例828方法行的真实运行/失败记录、可行率分母、共同有效配对及时间估计，55890方法行不得冒称solver调用数或已完成正式实验。独立运行相关pytest、必要实际矩阵/抽样与tools/check.py；只对已执行证据作结论。输出ACCEPT/REWORK/ESCALATE，按严重度列文件定位、复现和所需修复，披露未测边界。B1费用/D7/E6/论文发布仍在后续，不越界。完成后停写，不提交推送。
