# 研究续作 C3/D 等价提速临时计划 v001

## 来源与结论

本文为 Claude 不可用期间 root 委派的 temp 规划，补充已过 G1 的 `research-continuation-temp.v001.md`，待 root 对本增量 G1。不是 Claude 输出，不改写原计划来源、历史审计或运行。实际模型由 root 据运行元数据登记。本次只写本文；没有改源码、联网、Git 写操作、求解、派发其他 agent 或执行大批审计。

结论：固定输入、固定枚举前缀下，可以严格保留事件重放结果及原归档字节，同时减少重复验证和来源审计。带真实墙钟截止的生成，只能承诺相同候选/证书/判定语义、相同预算和真实求解；提速可能使同一截止前处理更多候选，不能承诺 `BUDGET_EXHAUSTED` 的扫描前缀、时间字段、新运行字节或八线程求解结果与旧运行相同。优先做只读审计与批处理，再在新 C3 入口启用经过差分的 S1/S2 路径。D 的真实三次方法执行不使用任何求解结果缓存。

### 已实查及小探针

已读 AGENTS、工程规范、门禁、原 v001、研究续作工作包、matrix/matrix-audit/method-audit 交接及相关源码。`python tools/verify_source.py` 本次全文、分块、字节及 SHA-256 全部 PASS。C2 的 1123 秒构造/1153 秒审计来自 root 本轮测量，本规划未重新测量其全流程。

实际只读 C2 归档为 `artifacts/runs/experiment/matrix-calibration/20261230-155938_07de9d5_build`，manifest SHA-256 为 `9c95ac130e7652b6f7faa259194713ac8918d7e8af432d0dc3973600eb1e6f28`。对全部 14 个 CONSTRUCTED 的 t75 格各调用一次原 `validate(instance, alternate)`：13 个失败且仅含 V5，`m-4-u95-t75` 通过。不能根据紧度直接淘汰备用。

**实查修正：这些超期任务是 NEGOTIABLE，不是 HARD。** 无授权上下文中，它们的截止仍是固定有效截止。例：`l-4-u60-t75` 和 `l-5-u60-t75` 各有 68 条 V5；前者 `e001-t01` 备用结束 1281，截止 1022。`s-4-u60-t75` 有 7 条 V5，`m-4-u60-t75` 有 26 条。不能把“固定截止”写成“数据全部 HARD”。

另从真实基准枚举候选，取 light 且备用不与故障/准备区间相交的第一个窗口，实际执行原 `_post` 和原 `validate(post.instance, alternate-with-parent, base, context)`：S/M/L seed4 u60 t75 均为候选序号 1，分别仍有 7/26/68 条 V5；三个 post 的 tasks 与原 tasks 相等，snapshot.records 与 deadline_authorizations 均为空。有效反例 `m-4-u95-t75` 的候选 44 实际通过。此为四次局部探针，不是全片审计或新实现验收。探针曾误读取不存在的 `Violation.reason` 而退出，改为读取 `code/detail` 后完成；没有据失败命令报 PASS。

源码依据：`s1_classify.replay_event` 对失败报告只消费 `passed`，不保存失败报告；`s0_events.certify_event` 则保存每次完整失败报告及 attempts/rejections。`_post` 新建空记录的 ExecutionSnapshot 和无授权 ValidationContext；纯 DeviceOutage 在此域只增加 blocked，不改任务。`validation/task_rules.check_deadlines` 对任务/assignment 逐项检查；NEGOTIABLE 仅在有效授权存在时改用 relaxed_deadline。

批处理现状：`matrix_audit.audit_many` 已在一次调用中共享四源顶层审计；`matrix_inputs.export` 和 `matrix_method_audit.audit_inputs` 又先调用 `audited_reconstructed`，再调用 `audited_inputs_many`，两者各自 `load_sources`，仍重复整套来源审计。单独每片执行 CLI 会重复全部四源及扩展片重放。`s2_records.load_sources` 内部还会调用旧 S1 审计；本包不改旧审计调用图，所谓“一次”指每个批入口仅调用一次完整四源加载/审计，不能谎称旧函数内部验证次数也只有一次。

## 不变边界与精确白名单

保留 controlled_overlay_v1、810/2430 注册、所有失败分母、所有预登记参数、10 秒/8 线程/16 偏移/6 容量/50000 候选/180 分钟和三次真实重复。不能改变源配置、完成归档、候选集合与顺序、负载/紧度/截止公式、见证来源、证书前提、正式方法输入或有效配对统计。

实施只允许以下源码和对应明确测试；按职责控制规模，新增文件不要变成框架：

| 文件 | 唯一允许目的 |
| --- | --- |
| 新 `experiments/calibration/matrix_replay.py` | 原 S1 重放的有界等价实现；逐窗口和证书逻辑保持；只消除已证失败见证的重复完整 validate |
| 新 `experiments/calibration/matrix_source_session.py` | 一次顶层调用拥有的来源快照、完整性绑定、四源审计与只读已审计读取；不提供外部可构造的“已通过”凭据 |
| 新 `experiments/calibration/matrix_batch.py` | C3 顺序分片及覆盖批审计入口，固定配置列表；每片仍独立 ArtifactStore run/预算，禁止线程并行求解 |
| `matrix_records.py` | 原 load_sources 公共入口保留完整审计；内部向上述 session 委托，禁止公开 skip_audit |
| `matrix_audit.py`, `matrix_audit_evidence.py`, `matrix_audit_inputs.py` | 接入有边界的私有会话、候选列表复用和等价重放；保留单片 API 可信边界、接受见证完整校验及所有祖先检查 |
| `matrix_build.py`, `matrix_build_resume.py`, `matrix_events.py` | 仅新 C3 路由接入、批次共享四源、续作共享私有会话；旧 C0–C2 单入口和旧函数行为保持 |
| `matrix_inputs.py`, `matrix_report.py`, `matrix_method_audit.py`, `matrix_method_report.py` | 一个公开调用内，重建63格、扩展片、冻结输入、结果审计和报告共享同一已绑定源会话；不改统计和结果规则 |
| `tests/experiments/calibration/test_matrix_replay.py`, `test_matrix_source_session.py`, `test_matrix_batch.py` | 本增量差分、完整性与批处理测试 |
| 既有 `test_matrix_audit_replay.py`, `test_matrix_audit.py`, `test_matrix_inputs.py`, `test_matrix_build_resume.py`, `test_matrix_method_audit.py`, `test_matrix_method_report.py` | 只补相关回归，不删原断言/用例/覆盖 |
| `docs/agents/handoffs/research-continuation-efficiency.md` | 作者交接与真实测量 |
| `docs/agents/handoffs/research-continuation-efficiency-review.md` | 独立 reviewer 独写 |

表中省略目录的源码均在 `experiments/calibration/`。禁止修改 `s0_*.py`、`s1_*.py`、`s2_*.py`、`experiments/cases.py`、`experiments/events.py`、`matrix_cells.py`、`matrix_config.py`、`matrix_methods.py`、任何 `src/**`、非白名单旧测试、依赖、配置、进度或原提示词。新增性能证据只进 ArtifactStore 管理的 artifacts。未列文件先回 root，不自行扩展。root 独占集成、G1/G5、工作包/模型登记和 Git。

## A：固定失效见证的窄证明

1. 保留原候选函数 `s0_events.candidates`，排序键 `(width, device_id, start, end)`、去重、完整总数及前 50000 截取完全一致。允许每个 cell/base/regions 在私有调用内只物化一次，并供三个严重度及 check_scanned 使用；绑定全部真实内容，不能只按 plan ID/seed 缓存。不能仅生成“有希望”的窗口，不能用 heap/近似排序替换本包中的候选生成。
2. 新重放逐个按原顺序执行 deadline 检查、scanned、direct_affected、matches、matched、实际容量损失、条件证明矛盾检查、capacity_rejected、reference/alternate 路由顺序和含 setup 的相交排除。已经容量拒绝或相交拒绝的路线，不新增 post/validate；不提前返回整类 NO_WITNESS。原 proved 类仍扫描全部需要的窗口，不能省掉与实际 loss 的一致性检查。
3. 只在原本即将 validate 的路线建立证明；第一次实际 `_post` 后仍调用原完整 `validate`。从该真实报告确认具体任务 `V5/DEADLINE_EXCEEDED`，并独立检查唯一任务 ID、assignment key/task_id 对齐、非空截止、固定 assignment.end > task.deadline。不能信任归档的 alternate_validation，也不能仅凭任意 passed=False 推断稳定失败。
4. 证明域只限本入口建立的 Case、单个 DeviceOutage、同一不可变 instance/base/witness 内容、只更改 candidate.parent_id 为 base.id；snapshot records 空，deadline_authorizations 空，post 中相关任务及截止/level 与原输入一致，candidate assignment 不变。HARD 可满足；NEGOTIABLE 仅因空授权才满足。禁止推广到有授权、执行记录、overrun、urgent insert、任务中断/替换或任意外部 context。
5. 后续仍在原路线位置真实执行 `_post` 并检查上述前提，再用已验证的固定 V5 证明省去完整 validate。这样保留 `_post` 本来可能抛出的错误，例如重复 FAULT、未知设备，不能因提前 skip 掩盖异常。可以在同一事件的两条路线间复用完全相同的 post，前提为实测无输入变异；不得跨事件复用 post。若前提不成立，回退该路线原完整 validate，不能强判失败。禁止返回伪造 ValidationReport 或把一次失败报告当作所有窗口的完整报告。
6. 一个固定超期就足以证明该固定见证的 passed 永远为 false；不能据此证明实例、窗口或全类不可恢复。ACCEPTED 路线仍完整 validate，保留全量报告、父计划、event、hit/waiting、witness_route；审计 check_accepted 再独立完整 validate，不能因为生成已验证而省略。
7. S0 60/25 始终使用原 certify_event，因为它输出全部失败 attempts。不能把上述布尔捷径用于它，更不能裁剪 attempts、rejections、case/context。候选列表的共享若无法在不修改旧函数的情况下接入 S0，可不优化该分支。

此阶段选择保留每个有效候选的真实 `_post`，即使它仍占一些成本。移除重复 `_post`、复用 validator 索引或增量校验均不在本包。

### 生成与审计不同的时钟保证

审计无真实 deadline：对完整搜索或已归档预算前缀，结果（含全部计数和证书）必须等价。保存的 BUDGET_EXHAUSTED 行先用原 check_scanned 验证 scanned 合法，对同一前缀重放；若前缀中已有接受见证仍拒绝“预算掩盖接受”，不得只改 status 后放行。

真实 C3 可接入同一实现，但 datetime 截止检查位置、单次180分钟起点及范围保持，不补虚拟耗时、不跳过检查、不重置剩余时间。不能保证旧/新真实墙钟下扫描数相同。测试用可控时钟在相同候选边界给相同过期序列，以验证预算协议不变；另报告真实耗时变化。已完成 C0–C2/C3 文件只读；已有 partial 仅按原续作规约新建运行，冻结行不重算、不挑结果。

## B：一次调用共享来源，绝不共享信任声明

公开入口仍只接受路径与固定配置，调用时自行审计。允许以下批入口：

- `matrix_batch`：按显式列出的、互不重叠的原 C3 YAML 顺序构造/审计；每片独立 manifest、180分钟预算及终态。默认不自动启动全部剩余片；主控提供预登记片列表。旧 build 参数及单片行为保持。
- `matrix_audit.audit_many`/`audited_inputs_many`：升级内部绑定，原返回数据兼容；单片 audit 仍自行建立完整会话。
- `matrix_inputs.export`：同一次会话取得63旧格及全部扩展片，无二次完整四源审计。
- `matrix_report`：一个会话完成四源、全部提供片及账本。
- `matrix_method_audit.audit`/`matrix_method_report`：一次审计冻结输入，所有指定方法片及其祖先共享该已绑定输入检查；报告直接消费本次审计结果，不再额外重放全部来源。保留当前多 `--methods-run` 入口，不新增接受调用者“trusted=True”的入口。

会话只存活于一轮公开批调用，不能跨进程/跨命令持久化 PASS 缓存，不能基于 mtime、长度、manifest hash 或路径相同就复用。公开 API 不接收调用者构造的 source_cache、已审计字典、布尔凭据。原私有 `_sources` 简单 `(paths,indexes)` 缓存不得成为新的公开信任入口。

完整绑定内容必须含：sources YAML 原字节、规范化且通过 containment 的 root/四源路径、四个 manifest/config 原字节、完整 outputs 文件清单及每个文件的字节 SHA-256、所有实际读取的索引/实例/计划/事件/证书/报告；同样绑定每个扩展片、冻结输入、方法片和递归祖先的全部消费文件。检查未知新增文件、缺文件、重复条目、JSON重复键、NaN、路径逃逸/链接替换；保留既有类型及字段严格检查。manifest 不变但其某个 output 改变，必须失败。相同 ID 不同内容不允许命中。

优先采用私有、只读的已捕获字节快照，并保证真正被完整审计的就是被后续消费的相同字节；只返回深拷贝/不可变数据，防止 `_audit` 的 pop 或调用者修改污染共享对象。旧审计为路径 API；若使用 ArtifactStore 内私有镜像运行旧审计，镜像按原相对层次原字节复制，路径映射仅作内部读取，不修改原 manifest/config/provenance，所有对外身份和 source_link 仍绑定原路径。复制前后复核输入完整清单与字节；镜像不成为可复用的 PASS 缓存或业务输入。实施须先用真实四源证明原审计在镜像的等价性；若不能保持路径/来源语义，就停在未接入状态报告，不 monkeypatch 全局 Path/read/validate 规避检查。

在每个片开始、输出发布及批调用结束复核原来源当前清单/字节仍匹配绑定，变化立即终止依赖部分并保留失败状态；所有消费使用同一已审计快照，避免校验一个版本后重新读另一个版本。不能仅“审计前后检查 manifest”后随意读取活文件。无需防范有权限者同时重写所有信任根并伪造全历史；哈希不是签名。安全声明必须准确描述本地绑定/输入冻结边界，不声称对恶意管理员的绝对不可篡改。

共享祖先可按本次已验证完整内容复用语义重放，但每条子→父链接、config完全相等、冻结行不变、partial状态及环检测仍逐边检查。active recursion stack 与已完成集合分离；不能把缓存命中当作循环不存在。任何不同来源、不同文件字节或不同规则版本均拒绝复用。

源审计耗时在片预算外的既有位置保持并单列；批次仅分摊实测总成本，不能把它丢弃或虚报到每片为零。新构造/求解/事件仍使用原片内预算。方法进程只读原 witness-free 冻结输入；来源审计会话不得注入 Case.metadata、提示或初始解，不修改 matrix_methods 的调用、种子、尝试集合或求解计数。

## 差分、性能与门禁

G2 先做小型确定性差分，再由 root 有控制地运行真实只读差分；不为本提速包重新求解 C0–C2，不预跑全 C3/D。

1. 旧函数保持不动作 oracle。对相同输入/完整 limit 或预算前缀比较完整事件 JSON、所有状态、scanned/matched/capacity_rejected、首个接受序号、route、witness/parent、validation 及证书。错误比较类型和消息，输入比较前后内容不变。候选完整列表顺序和集合必须相等，不能只比较最终 status。
2. 使用既存 C0、C1、C2、已封存 C3 行覆盖规模/负载/紧度和全部已出现状态；先 S/M 小样，再至少一个真实 L t75 的完整旧/新重放。最终接入前做已有 C0–C2 全事件差分；同一固定数据只做必要一次，保留逐格散列/差异清单供 G3，而非反复跑全片性能测试。未终态 C3 不当已审计样本，不能干扰正在运行的进程。
3. 必须有独立小反例：HARD超期、NEGOTIABLE空授权超期、有效授权使超期见证恢复、无截止、刚好等于截止、无迟到但其他动态失败、备用有效的 m-4-u95-t75、reference先接受、alternate后接受、重叠/准备边界、0/中途/末尾预算前缀、候选>50000、类证明与实际loss矛盾、重复FAULT抛错、非法ID及任务更改。超出窄域回退，不允许伪造通过。
4. 来源/缓存篡改：manifest未变而cell/outcome/索引改变，配置改变，相同plan ID不同内容，源路径变更，增加/删除output，部分审计后换文件，返回对象被修改，祖先循环/错哈希/冻结行被改，输入freeze及方法行改变，都应拒绝或安全重新完整审计。单入口无外部cache绕过路径。测试真实来源审计调用次数；微型替身只能测调用次数，不能据此声明真实四源已认证。
5. 在相同归档记录原/新墙钟、CPU、候选总数、扫描数、实际 `_post` 次数、完整 validate 次数、固定失败证明命中数、实际求解调用数。逻辑见证尝试和物理 validate 调用分列；后者减少不能伪填旧调用数。审计求解调用数必须0；所有新生成的初排认证、D的三次尝试和内部求解仍真实执行并原样统计。新增性能数据放独立 ArtifactStore 侧记录，不向旧 outcome 塞入破坏严格schema的字段。
6. 归档原文件逐字节不改；相同过程内重放业务输出用同序列化器比较字节。跨进程仅允许既有三个集合字段的明确规范化（skills/required_skills/capabilities）；其余列表顺序、数字、空值、状态/计数不能归一化掩盖差异。新 run 时间/成本/运行身份必须真实，不能为“字节相等”复制历史计时；8线程新求解无结果相等保证。
7. 运行相关 pytest、Ruff、mypy，保留旧测试清单和全部断言。root 按项目规则做统一检查。差分不符、无完整性保护或出现语义变化即 REWORK；不以速度提升抵销错误。性能收益以实测为准，无最低倍数或推测保证。

## 实施与独立审查提示词

### 实施

你负责本文白名单内的工程提速。先确认 root 已通过本增量 G1，并保存旧函数/输入的来源哈希。本次先实现 matrix_replay 的窄证明与小型差分，再完成一次调用内来源绑定与批入口，最后仅新 C3 接入。13/14 的 C2 t75 备用失效是无授权下 NEGOTIABLE 截止超期，不能说都是HARD或按tightness跳过。每条可能接受的见证完整validate，所有候选/证书/计数及_post异常保持。旧 s0/s1/s2、生产validate/_post/求解器、方法真实三次、配置及预算不可改。不要开展全 C3/D 或重算历史基准。所有缓存私有、短命、全内容绑定，拒绝公开跳审开关；审计与消费同一份已冻结字节。完成白名单测试、真实小样差分/测量，给出文件清单、命令、结果、剩余真实全片验证和安全边界，写指定handoff。不修改他人文件、Git、联网或自行派发agent。

### 独立 G3

你只读代码、原计划、本增量和运行证据，只写 efficiency-review。不得根据作者声称证明等价。检查固定V5证明仅是固定见证失效、无授权前提真实成立；用有效NEGOTIABLE授权、备用有效和动态错误反例尝试击穿。逐项核对候选排序/limit、所有scanned/matched/capacity_rejected、证书矛盾检查、首接受及预算前缀。确认S0完整attempts未删，接受见证仍由独立validate核验，_post异常未隐藏，生产模块未改。检查每个公开入口的source cache无法由调用者伪造、审计字节与消费字节同一、manifest不变的output篡改能被拒绝、祖先链完整、输出见证不泄漏方法输入。独立复算小反例并复核已有真实差分清单，抽样至少真实L t75；不要无理由再次跑全部源/全片。核验真实求解次数、预算起点、调用计数和性能声明。结论ACCEPT/REWORK/ESCALATE，工程等价、数据覆盖及性能分别下结论；未验证内容明确列出，不把本包通过等同正式研究完成。
