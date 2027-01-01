# 历史 constructive_v1 G3 返工临时计划 v001

日期：2026-12-30。来源：temp，外部 Claude 不可用期间按既有授权代行规划；不是 Claude 输出，不追认前次未完成临时结论。实际派发模型由 root 按会话元数据登记。状态：待 root G1；本文不授权自行修改源码。temp 只写本文，不派 agent、不执行大实验、不做 Git 写或外联。

## 1. 依据、独立核查与当前结论

已读 AGENTS.md、进度、工程规范/门禁、原始设计及规格相关章节、旧 research-baselines G1、research-continuation v001、两个完整路径不同的 ADR 0008，以及 research-baselines 的 generator/integration/review 三份交接。已查 simulator 的 trigger/gate/runtime/replan_adapter、rolling、执行证据、prepare_post/prepare_raw、impact、replan/model/pool、B3 及相关现有测试。`.venv/Scripts/python.exe tools/verify_source.py` 全部 PASS。

原文依据：`docs/source/design_v2.original.md` 第3.4/3.6节状态/事实来源（250–275行）、第4.3节 TASK_END 实际结束置DONE（350行）、第4.5节超时冲突触发/冷却（397–403行）、第4.6节只替换未开始任务和当前冻结信息（406–409行）、第6.2节超时影响同设备后续及后继（583行）；`docs/source/codex_spec_v1.1.original.md` 第483行冻结设备/开始不变。现行细化依据 `docs/work-packages/p3-claude-plan.v001.md` 第54–64行精确上报、保留失败批次和已应用实例、第205行U3一次精确上报，以及 `docs/work-packages/p3.md` 对U1–U5和证据契约的批准记录。这些依据支持保留实况和影响原因，不单独授权放宽原始TaskOverrun接口。

本次仅做不写文件的小探针，使用 `.venv/Scripts/python.exe -B -`，标准输入显式 `sys.path[:0] = ['src', '.']`。首次未设置导入路径报 ModuleNotFoundError，修正后实际输出：

```text
same_id_different_instance True True
retained affected ['b'] L0 ['b']
filtered affected [] L0 []
prepare_post_current overrun requires running evidence
```

第一项为同 S/0.6/0.25/seed0、decimals=3、alignment=5 与 10 的真实构造；两份实例不同而 Plan ID 相同。后三项为独立最小反例：a 已 DONE，基准 a=[0,3)、实际完成5，b 原排[3,5)且有有效未开工证据，now=5、base_as_of=0；保留 a/new_end=5 的 TaskOverrun 时 b 在影响域，滤除时 b 消失。该探针未求解，不能计作重试修复验收。

E3 完整失败已由原接入和独立 G3 两次真实运行证实；本次不重复该实验。保留原路径 `artifacts/runs/experiment/legacy_consumer_smoke/20261230-083652_07de9d5_smoke` 和独立复现 `20261230-084518_07de9d5_smoke`，t001/new_end=161 的逐时状态来自接入交接，不冒称本次重新跟踪。

结论：旧包仍 REWORK。可以先修身份及证据适配；尚不能宣称完整 E3 接入、12 案例/828 方法行、正式性能或全仓回归完成。主线 `controlled_overlay_v1` 以 `docs/decisions/0008-e1-e2-calibration.md` 为准，参考截止倍率13/4、5/2、7/4及本轮分母均不变。旧构造族不进入主线810/2430账本。共享路径是否受影响须按调用范围和实测判断，不能由旧包失败推断主线失败，也不能凭隔离二字宣称所有共享行为已安全。

## 2. 错误归属与禁止的快捷修复

| 项目 | 归属及依据 | 处理 |
| --- | --- | --- |
| DONE 后重放旧 overrun | P3 重试历史与 P4 post-event 输入契约未衔接。P3 Claude 计划58–60行要求失败保留批次；P3卡明确异常传播与事务恢复。prepare_post 当前 RUNNING 检查对新的延长请求正确 | 新增严格的“已由完成实况涵盖的历史原因”识别，不指责 TriggerWindow.failed 或 validator 错误 |
| Plan ID 冲突 | feasible.py 生成身份遗漏 alignment/decimals 等完整指纹；不是 catalog 哈希校验失效 | 版本化生成身份，保留历史原件 |
| E1/自然回归与旧12案例验收缺口 | 旧包实施/接入交付未完成；不是方法失败率结果 | 明确残项与执行层次，不以主线运行替代 |
| 组深度/lag元数据及枚举内存风险 | 旧生成器可观测性与实现边界 | 同序惰性枚举和派生元数据，不调整分布或搜索优先级 |
| 全量检查中断 | 具体原因未归因 | root 单独采集首批错误与环境；不能写成实现失败或环境问题已确认，更不能记 PASS |

不得删除 window 内事件、跳过冷却重试、伪造 RUNNING、改 now/base/status 来过验收、返回复制基准冒充新计划、捕获异常转为成功/no_plan、放宽独立校验、强制所有方法 full=True，或改 deadline/目标/随机流/种子来追求成功。DONE 实况不等于“后续任务已恢复”，一次 adopted 也不等于全部任务已完成。

## 3. R1：保留历史原因的最小证据契约修补

### 3.1 方案及其必要范围

保留原批次和原 TaskOverrun，完整传入 analyze_impact、neighborhoods 及各方法；只在已应用事件的边界判断该事件是否已被 DONE 实况涵盖，此时不再生成 FrozenEndChange。这样保留同设备后续任务、先后后继、影响域解释及扩张顺序。禁止先滤 payload 再求解：第1节反例已否定其一般等价性。

只改 `src/simulator/replan_adapter.py` 和 `experiments/rolling.py` 不足以落地：`replanning/events.py:prepare_post` 会拒绝该事件；M 的 `replanning/pool.py:_candidate_context` 还会再次要求 RUNNING。故 root 新 G1 须明确批准下列前处理与证据组装的局部增量，不能沿用旧包白名单或将其隐称为仅适配器修复。CP-SAT 建模、候选排序/预算/邻域、独立校验器均不在修改范围。

建议在 `replanning/events.py` 内增加一个小型纯 helper，识别/校验已涵盖的 DONE overrun；签名由 root 冻结，建议 `is_completed_overrun(inst, base, event, context) -> bool`。非 DONE 路径返回 False 并继续原有 RUNNING 检查；一旦 task 或 record 声称 DONE 而证据不完整/矛盾，则抛明确 ValueError，不退化为忽略。两适配入口与 pool 复用此一致性 helper，不让 solver 与独立 validator 共用约束构建。

### 3.2 DONE 历史原因的完整前置条件

同时满足以下条件才可命中，不能只看状态或 `new_end <= now`：

1. snapshot 存在且 plan_id=base.id、as_of=inst.now；base_as_of 必须存在，0<=base_as_of<=as_of。目标 task、当前基准 assignment、唯一 execution record 全部存在；task.status=record.status=DONE。
2. record 的 task_id、device_id、person_id、start 与基准 assignment 一致；event.task_id 匹配。record.event_id 非空，actual_end 是合法实际结束值，start<actual_end<=inst.now，DONE 不携带 planned_end/remaining_estimate。仍使用现有 Pydantic 与独立校验，不能用 model_construct 绕过。
3. **actual_end 必须严格等于 event.new_end**。P3 U3 是精确上报且每任务至多一次；不能擅自以大于等于接受未知修订、提前结束或噪声估计。基准 old.end<=actual_end；若 actual_end<=base_as_of，基准 end 必须已等于 actual_end，否则属于已完成历史被不一致重写，拒绝。
4. 不接受该 DONE 任务的 FrozenEndChange；已有矛盾授权应拒绝而非悄悄删除。DONE end 从实况约束得到，绝非新授权。其他任务的有效上下文、NotStartedEvidence 与授权完整保留。
5. 在拥有 SimEvent 的适配层核对事件身份/时间一致性（kind、task_id 与 payload 一致，record.start<=event.time<actual_end<=now）；保留原 seq/time/payload，不合成新上报。通用 prepare_post 没有 SimEvent 时间，不伪造它；其信任边界仍是调用方提供的执行事实和独立一致性校验，不声称认证外部来源真实性。

### 3.3 各入口的动作

- `prepare_post`：命中严格 DONE 分支只接受这个已应用的历史原因，返回的实例内容不变；其他 TaskOverrun 原检查保留。outage/urgent 处理不变。
- `prepare_raw` 及 `replan(..., post_applied=False)`：保持拒绝针对 DONE 的新 overrun，不增加把原始新事件冒充已应用历史的捷径。
- `scheduler_with_context` 与 rolling `_callback_context`：始终保留事件列表；只对真实 RUNNING 且满足现有延长条件的任务生成 FrozenEndChange。DONE 分支不添加延长授权，也不删除原来不合法的授权以掩盖输入问题。
- `pool._candidate_context`：对同一严格 DONE 分支跳过新增延长授权，保留其余候选上下文绑定与当前 RUNNING 校验。应在按candidate_id筛选授权之前核对原context中的DONE矛盾授权，不能先筛掉不匹配授权再声称输入干净。不改求解循环、预算、权重或 Pareto。
- TriggerWindow、gate、engine、日志/replay、impact、neighborhoods、B2/B3 算法、solver model 和 validator 保持只读。gate 仍从内部事实重建采纳证据，独立决定 adopted/rejected；批次仅在真实成功或原失败上限规则下清理。
- 即使批次只剩这类历史原因，仍执行原调度回调和真实方法。合法 no_plan/timeout/invalid 保留原计数；不直接 success。M/B2 的 DONE 实际结束由现有模型固定，B3 如因其现有冻结 assignment 处理返回 None，先保留真实结果并单列归因，不能顺手改基线算法。

### 3.4 R1 白名单与验收

R1 实施唯一可写：`src/scheduler_core/replanning/events.py`（仅上述 helper/post-event 分支），`src/scheduler_core/replanning/pool.py`（仅 `_candidate_context` 的历史 DONE 证据分支），`src/simulator/replan_adapter.py`，`experiments/rolling.py`；`tests/unit/test_p4_impact.py`、`tests/simulator/test_engine_overrun.py`、`tests/simulator/test_trigger.py`、`tests/experiments/test_rolling.py`；`docs/agents/handoffs/research-baselines-retry-rework.md`。需要其他文件必须回 root，不自行扩大。本白名单不授权修改任何 validator/model/impact 文件。

先写可核对回归，再实现。最低验收：

1. 最小真实 Simulator 场景，RUNNING 回调返回 None 至任务实际 DONE，下一次重试仍含同一 overrun seq/payload；任务结束与 flush 同槽时事件优先级正确。分别走通用真实适配器及 rolling；真实求解覆盖 B2 与 M，B3 验证真实返回/拒绝而非强迫成功。记录所有回调时刻、状态、事件身份、实际方法调用及候选校验。
2. 单历史事件和混合批次（历史 DONE overrun + RUNNING overrun + outage/urgent）都保留原顺序和 payload。对第1节的 a/b 反例明确断言 b 仍在 affected/L0，跨设备 precedence 后继也保留；原始和进入方法的事件哈希一致。
3. 精确 actual_end=new_end、实际结束恰为 now、基准 end 尚旧且结束晚于 base_as_of、已采纳同 end、任务已完成后仍需移动受影响未开工任务等正边界。不得把旧计划end强行改为new_end来构造通过。
4. 缺 snapshot/base_as_of/record/assignment、错 plan/as_of、重复/错资源/错 start/错 person、未来 actual_end、actual_end 与 new_end 大于或小于不等、状态混合、已完成旧历史基准不一致、DONE 带延长授权、INTERRUPTED/CANCELLED 等负例均拒绝；raw DONE overrun 继续拒绝。可用既有模型验证构造结构负例，语义负例必须真实进入入口。
5. 失败冷却、超过失败上限、None/rejected、异常传播及事务恢复、原事件日志、回放逐字节一致、不修改调用方输入保持。现有 test_trigger/test_not_started/test_gate/test_replay/test_transaction 断言不删减。
6. 修复后 root 以原失败配置先重跑一次，不能更换 seed/工期子流/预算/方法让它通过。须到配置规定的 horizon 完成、不再抛 stale overrun 异常；实际 no_plan/未完成任务仍如实报告。另跑含 B2/B3/M 的小型真实 E3 路径，不能把单个 B2 smoke 当所有方法完成。

若完成上述契约仍有其他历史事件失败，停止该边界修补并报独立缺陷，不扩展 DONE 规则去吞掉。原始批次与当前状态相容性不是所有历史事件的一般化豁免。

## 4. R2：生成身份与旧证据兼容

版本化 Plan ID 为 `constructive_v1.plan_v2.<稳定摘要>`，摘要覆盖旧 G1 的完整生成指纹、接受 attempt、identity_version=2/stream_version；生成指纹包含族版本、scale、utilization、tightness、requested seed、decimals、alignment_minutes、utilization_tolerance、max_attempts、event_search_limit。目录路径、wall time、method/repeat/预算不进入身份。采用现有规范 JSON/哈希，不引入新依赖。

将指纹纯构造和 identity helper 放在 `experiments/feasible_contracts.py`，避免 feasible 导入 baseline_store 形成职责反向依赖。baseline_store 的现有 fingerprint/key 兼容入口保留并委托同一纯构造；标量规范化规则明确，调用处大小写一致。`construct_baseline` 增加 keyword `event_search_limit=100`（与现有配置默认一致），audit 必须显式传当前配置值。该参数只绑定身份，不影响资源/工期随机流或基准构造；现有调用省略时保持默认行为。

新 metadata 明示 plan_identity_version=2 和完整 identity 输入。保留 constructive_v1 的研究族身份，不把身份修复称为 controlled_overlay_v1 或新的构造分布。已有 catalog 的 fingerprint/key 格式和读取入口不必静默升级：新/旧 Plan 身份由版本标记区分，旧缺标记按历史 v1 读取并展示其碰撞限制；新 v2 必须重算并核对 ID。任何声称 v2 却缺字段/ID不符的内容拒绝，不能回退到v1。旧版本也须继续检查原索引、内容哈希、路径、fingerprint 和独立校验，不按碰撞 ID 跨目录缓存/串联父计划。

旧已完成目录、原始失败日志及源配置原封保留；新归档只新建 ArtifactStore 运行，登记身份版本、代码/dirty来源。旧运行仍可只读重现和审计，但不得声明已满足新身份验收。v2 将改变 base/内容/hash 链，应重新生成本次需要的证据并重新独立校验，禁止只手改旧 JSON 的 id/sidecar。差分分别报告“instance/assignments/随机流不变”和“Plan ID及依赖内容哈希预期变化”。

R2 实施唯一可写：`experiments/feasible_contracts.py`、`experiments/feasible.py`、`experiments/baseline_store.py`、`experiments/baseline_audit.py`、`experiments/feasible_events.py`；`tests/experiments/test_feasible_baseline.py`、`test_feasible_events.py`、`test_baseline_audit.py`；`docs/agents/handoffs/research-baselines-identity-rework.md`。同一 owner 串行修改共享身份接口，避免 A/B 交叉写入。

附带允许两项不改样本语义的原 G3 修补：从已有 DAG 计算逐组深度（明确深度按最长边数，单节点0）、逐边 lag_min/lag_max 汇总；事件候选改为按原循环顺序惰性生成，最多消费 search_limit，重复与原顺序保持，不改短窗 q=2、候选优先级或选锚。若想新增去重导致排序/预算内事件变化，另案回规划。用计数器证明未先构建全部候选，不靠一次小样本内存观察声称严格上界。

验收：同输入跨进程/不同方法顺序repeat预算目录 ID相同；逐项改变完整指纹得到不同ID（即使物理内容偶然相同）；alignment5/10反例修复、decimals精度变化覆盖；同参数重建 instance/assignments及event内容与修前一致；旧catalog按旧版本读取且不冒称v2、新catalogID篡改即使文件/索引侧车重算也拒绝；混合目录不串身份；5/10精确映射和自定义5对齐不能表示时真实失败；组深度/lag手算oracle、搜索顺序和上限边界。构造器接受率、分布与种子拒绝链不变。

## 5. 执行层次、回归与保留残项

R1/R2 源码互斥，可由 root 按资源安排，但最初原失败配置复验优先使用历史输入隔离身份变化；集成后再用 v2 新输入复验。root 保存修改前 dirty清单/补丁及源文件摘要，禁止覆盖其他人在途校准和前端文件。所有真实归档由 root 或获准实施者通过 ArtifactStore 新建；测试用独立 basetemp，不把产物入库。

第一层：R1/R2 定向测试、修改文件 Ruff/格式/mypy、source保护；测试命令的建议集合如下，`<唯一目录>`须替换成新的实际路径，不能覆盖运行中测试目录：

```powershell
$env:PYTHONPATH='src;.'
.venv/Scripts/python.exe -m pytest tests/unit/test_p4_impact.py tests/simulator/test_engine_overrun.py tests/simulator/test_trigger.py tests/simulator/test_not_started.py tests/simulator/test_gate.py tests/simulator/test_replay.py tests/simulator/test_transaction.py tests/experiments/test_rolling.py tests/experiments/test_feasible_baseline.py tests/experiments/test_feasible_events.py tests/experiments/test_baseline_audit.py tests/experiments/test_cases.py tests/experiments/test_slots.py --basetemp=artifacts/tmp/<唯一目录> -o cache_dir=artifacts/tmp/<独立缓存> -q
```

第二层：root 运行原 E3 缩减复现和少量有明确边界的 B2/B3/M 真路径；保留 failed/timeout/no_plan/invalid 和每次attempt。固定自然E1生成输入黄金哈希，用修改前同配置/同seed数据锁定，比较实例语义哈希而非多线程解；自然E2–E5既有入口定向回归。校准/重复入口静态依赖核对与相关已有测试须确认未改默认策略、截止公式、见证隔离和输入哈希；不追加校准大矩阵来证明共享修复。

第三层：R2 新810基准及2430锚的全审计和独立重建是旧完整G1的残项/重生成需求，须 root 明确开跑并分批登记；新v2不能沿用旧v1内容哈希称通过。原12物理案例/828方法行（matrix_size实际复核）、E1黄金与自然回归、分规模/档位耗时和正式投影仍是旧完整验收条件。本返工不自动发动这些耗时矩阵，更不发动55890正式方法行。若当前续作只收“隔离历史输入+缺陷修补”，必须标明子包通过而旧完整G1未完成，不撤销原验收或改成七行烟测达标。

第四层：root 在改动冻结后运行一次统一 `tools/check.py` 并保存实际命令/汇总。若此前Windows测试目录/setup问题重现，定位首个失败及实际影响，不删断言、跳过项目或改测试为通过。只将环境相关配置修正交给对应owner；全量中断仍为未完成。已通过检查无新变化不反复重跑。

所有报告区分：requested、base accepted、event eligible、method attempted、generated、valid、no_plan、timeout、error、invalid、未完成任务；E3记录采用/拒绝/失败与重规划次数。运行 completed 不等于任务全完成，也不等于方法有效。旧7行、两次810旧审计、v2新证据和主线账本分别列示。

## 6. G1/G3/G4 边界

root G1 必须逐项确认：R1 的两处核心包文件只是 post-event事实校验/候选证据组装白名单；完整事件继续进入影响域；独立 validator/CP-SAT建模及方法定义不改；R2身份版本和历史读取政策；本次是缺陷子包验收还是继续补齐旧完整G1。已有工程授权覆盖身份字段、API兼容、证据校验和不改语义的代码组织，不因此重复索取用户许可。

以下才进入用户G4，提出具体选项与影响，暂停对应工作而主线继续：

- 若严格 actual_end=new_end 不成立而希望允许估计修订、多次overrun、actual_end>=new_end等：会变更P3 U3精确一次上报；推荐本轮保持拒绝，另立不确定执行协议。
- 若必须删除历史影响原因、改变 affected/free集合、强制全局重排、让 B3采用新的冻结修补算法、改变重试/弃批规则才让E3通过：会改算法/基线/业务指标；推荐先保留历史批次与失败，不用烟测成功倒逼语义。
- 若希望完成时自动改旧基准、释放DONE冻结、删失效事件日志、修改gate校验以接收候选：涉及执行历史/正式计划保证；本轮不采用。
- 若减少旧12案例矩阵并宣称完整验收、把 constructive_v1纳入受控主线、换截止公式/负载/种子或用方法成功筛样：变更研究协议；推荐隔离旧包、完整披露缺口，主线按其既定协议完成。

若仅发现本计划白名单不足但保持语义的工程拆分需要更多文件，先回 root/temp扩 G1，不自动升级为用户问题。R1如无法保持上述不变量则ESCALATE，不以新增参数/事件类型绕过契约。全仓或模型不可用按当前AGENTS策略报告，不替换模型。

## 7. 可逐字派发的提示词

### R1 实施

你是历史构造包共享重试证据返工专项。目录 项目仓库根目录，每条shell显式workdir。先读AGENTS、review-gates、P3工作包及P3原Claude/契约增量计划、本文件全文、research-baselines三份交接，执行source校验；root明确通过本v001 G1及第3.4节白名单才实施。只写R1白名单，测试产物按独立tmp，真实运行按ArtifactStore。保持原TaskOverrun完整进入影响域和原批次日志，严格DONE actual_end=new_end的一致证据仅停止重复创建FrozenEndChange；不要只在两个适配器删事件。prepare_post与pool只改指定前处理分支，raw入口继续拒绝DONE新overrun。禁止改模型、目标、预算、impact、validator、gate、trigger、日志格式或B3算法。先实现RUNNING失败重试到DONE及混合批次测试，保留None/拒绝/异常和回放；再做真实B2/M及B3返回的边界验证。原E3失败配置不换seed、不缩horizon、不调参数。若需范围外修复或改变语义，保留可复现证据回root。交接实际命令、输入/事件哈希、每次回调状态、候选校验和未完成项，不把无异常当成功。不要派agent、联网、Git写或改root文档，完成后停写。

### R2 实施

你是历史构造包身份与生成可观测性返工专项。目录 项目仓库根目录，每条shell显式workdir。先读AGENTS、review-gates、旧research-baselines G1、三份交接和本文件全文；root通过新G1后只写第4节R2白名单。冻结完整fingerprint与Plan identity v2，不引入方法/repeat/墙钟/目录；构造器显式绑定event_search_limit且保持随机流和样本内容。新旧身份清楚区分，旧catalog只读保留，不更改原件、不跨目录按Plan ID复用，新ID必须核验。补组深度/逐边lag和原序惰性候选，仅工程改动，不改候选优先级、短窗、分布、截止公式或筛样标准。边界测试验证全部身份字段、旧读取/新篡改拒绝、修前后物理内容、搜索顺序/上限和5/10映射。无需自行启动810/12案例大运行；先交G2，真实归档等root调度。交接实际命令/结果和未完成旧验收，不以主线校准替代；不派agent、联网、Git写或越界改文档，完成停写。

### R3 独立审查

你是未参与R1/R2实施的独立审查者。目录 项目仓库根目录。先读AGENTS、原始相关设计/P3协议、旧G1、本返工G1与三份原交接、新R1/R2交接；核对实际diff和代码来源。只写 docs/agents/handoffs/research-baselines-rework-review.md，不能修源码或覆盖原review结论。独立构造RUNNING→DONE重试及影响域反例，检查两个适配器、prepare_post、pool证据分支和raw拒绝，确认TaskOverrun不被滤除、DONE没有延长授权、真实求解与独立gate持续生效；复核混合事件、异常/冷却/弃批/回放、证据负例。独立复算版本化ID与生成指纹，核对旧归档未改、新旧身份边界及同序枚举。不将B3真实无解包装为成功，不将工程恢复冒称正式研究。运行相关定向测试及root调度的原失败复现；未实际执行的810/828/自然全回归列残项。明确共享自然与校准路径检查范围，给ACCEPT/REWORK/ESCALATE、严重度、文件定位、复现和剩余风险；缺陷子包ACCEPT不等于旧完整G1通过。不派agent、联网、Git写。完成停写。

root 独占本计划冻结/G1、总工作包/registry/进度/CHANGELOG、统一检查与Git；R3完成且G4已解决或N/A后才安排G5。原generator/integration/review交接保留历史，新增返工交接引用它们，不覆盖原失败事实。
