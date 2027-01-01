# P9 恢复候选独立审查

结论：**REWORK；恢复不等于功能验收**。审查对象是 `artifacts/tmp/recovered-p9` 的 07de9d5 隔离基线及其中候选，原合同为 `docs/work-packages/p9-vlab.md` 和 `docs/agents/prompts/p9-vlab-claude.v001.md`，后者有截断，按已存项目批注核对。工作区 `artifacts/tmp/p9-recovery-v1/` 有 patch、索引和哈希清单；本审查未独立重算 40 文件的全部来源哈希，也不能证明原 G1/G3 已完成。主审告知已核验 33 文件恢复及 OpenAPI、六样例本机重建，不能把后七项描述为原始找回。未读取或复制原始对话，未联网、改源码、执行数据库或 Git 写操作。

## 优先返工项

1. **高：失败作业可永久冻结会话。** `apps/backend/src/main/java/io/replan/backend/Jobs.java:124` 将执行错误置 FAILED；`Writes.java:154` 的 discard 仅允许 SUCCEEDED，只有该路径才追加 DECLINE_PLAN。重放仍有未决回调，状态冻结；FAILED 无此解冻路径。对调度服务错误、重启恢复和取消场景设计可审计的终态与解冻行为，并用真实事务验证；不能仅把错误当作 INFEASIBLE。
2. **高：自定义预算预览无法可靠复算确认。** `Vlab.java:107` 接受 `budget_s`，但 `previewPayload` 仅用 event 重新调用 whatif（第 66–73 行），确认载荷没有预算；`operations.py:197` 的哈希包含求解结果及 `solver.budget_s`。冲突预览预算非默认时重算可产生不同哈希，导致 PREVIEW_STALE，即使事实未变。应冻结并绑定同一预算及完整预览身份；同时检验重复求解不同结果、超时与并发事实更新，不应为消除 stale 弱化 L1。
3. **高：时钟未满足单调验收。** `Vlab.java:55–62` 仅拒绝早于最后输入的槽；例如无输入时已保存 10 可保存 2。V4 要求时钟单调。应验证已保存时钟、输入末时刻及待决策三者边界，并用事务/并发测试确保无法绕过；状态查询历史槽与修改会话时钟应分别定义。
4. **高：正式提交三元组绑定尚不充分。** `Jobs.java:187–196` 的 VLAB 分支核对候选 instance、base、revision，却未显式比较 candidate evidence.context 与保存的 request_snapshot.context，也未核对候选 free 与捕获上下文的关系；`Plans.java:52–59` 另外做 replay adopt-check。两条验证有实际作用，但现状不能仅据此证明保存三元组完整绑定。必须用被篡改的 context/free、父计划、哈希和 snapshot 负例，证明独立校验和试采纳都无法落库，并按合同确定合法派生 context 的绑定规则。此项是审查风险，未做真实 DB 利用复现。
5. **中：故障状态与日历状态冲突未解决。** `facts.py:44–62` 以引擎 device_status 给 state，单独列 active_windows；P9 工作包 S0 已复现已有 FAULT [2,6) 在 c=4 时显示 IDLE。当前 UI `sim.vue` 同时呈现引擎状态和日历阻塞，避免了隐藏差异，但机器是否应显示故障仍未按原机器面板目标验收。不要为通过测试修改受保护的 P3；先明确事实语义并覆盖边界、重叠窗口及容量场景。
6. **中：受影响关系和不可行证据不足。** `operations.py:171–184` 对涉及其他任务的违规一律标 `OTHER`，未实现 NEXT_ON_DEVICE、SUCCESSOR 等实际归因，且排除只归因于原任务的截止期等违规；`operations.py:63–67` 预算耗尽或诊断无核时 INFEASIBLE 仍可返回空核。V8/V9 要求独立 oracle 和冲突核；先补独立反例，再确定预算不足时的诚实表达，不能将未知称不可行或将非最小核称不可约。
7. **中：遥测隔离与 UI 验收证据不足。** UI 的模拟标识和分区存在，当前扫描可见 `src/vlab/model.ts` 的遥测计算和 `src/api.ts` 的 fetch 分离；尚未看到满足原合同的请求体全局拦截及禁导入规则证明。检查所有请求及存储、后端 schema/DTO，并补真实四种结果、L1/L2、时钟冻结及多任务设备测试。`sim.vue` 的分钟输入未实时检查槽对齐和仅增加，服务端有拒绝逻辑。

## 恢复集成边界

主工作区 P7 视觉包已修改 `apps/frontend/src/pages/sim.vue`、`workbench.vue`、`app.vue`、`components/confirmation.vue`、`diff.vue`、`job-result.vue`、`types.ts`、样式等。恢复候选的同名文件基于旧基线；直接应用整份 patch 会覆盖用户当前视觉工作。应逐文件三方集成，保留现有预览/工作台和无关 dirty 改动，并单独比较 P7 后端 `Jobs`、`Plans`、`Writes`、`Reads`、`Approval`、控制器等加法与回归。主工作区还有 `scheduler_core` 和 simulator 的未提交研究改动；候选测试基于隔离基线，不能证明与这些改动兼容，不能整树覆盖或把它们混入 P9。

候选存在 L1 确认、消费、预览重算，L2 版本和试采纳入口；存在 NO_IMPACT 不建版本和 vlab 版本后阻断 P7 普通事件的代码。这是静态检查结果，不是授权协议、幂等或事务安全通过证明。`V003__vlab.sql` 已新增迁移；未运行迁移或验证唯一索引、并发、作业认领及重启恢复。禁止创建或改绑 DeadlineAuthorization 的要求仍需完整调用路径及负例审计；未发现不等于证明不存在。

## 证据与未完成验收

本审查以源码静态核对为主，没有执行测试。主审提供的结果是 52 项 Python service、15 项前端单测、build 和模拟浏览器通过；不是本人复跑，不能替代真实栈。原候选 Python 尚有 mypy 与测试格式问题，Maven、PostgreSQL 未验证。`tests/service/vlab/test_vlab.py:127` 的 20 参数仅改变单任务工期；第 146 行另 20 参数以 `variant % 4` 重复四种工期，不足以证明原合同要求的 ≥20 个具 setup、容量大于 1、多任务、注入和采纳的不同脚本场景及每个十时钟点的事实 DTO 差分。未证明完整 P-a–P-h S0 go、V1–V20、P7/P3–P5 回归、真实浏览器与重启、真实落库独立重验、模拟遥测全路径隔离或来源/原 G3 状态。

`tools/e2e_vlab.py` 包含针对本地栈的 L1、L2 和读取数据库后独立重验代码，但脚本存在不代表执行成功；真实数据库、重启、并发、状态恢复和完整负例均须另提供实际运行证据。对本审查所列候选路径的重现可先阅读相应行与既有测试；后续返工应补上述反例，重新执行原合同适用检查并记录环境、真实命令与结果。用户未授权真实数据库操作给本审查，故未运行。

本审查运行身份：独立审查子任务；模型与推理档由 root 根据运行元数据登记，本文件不猜测。候选是否集成及后续门禁由 root 决定。
