# P8 临时规划与逐字派发 v001

日期：2026-11-28，Asia/Shanghai。来源为 temp，实际模型 `gpt-6-astra/high/fork_turns=none`，不是 Claude 输出。Claude 浏览器服务启动失败，未取得本包回复；依 AGENTS.md 临时替代授权规划，仍待 root G1。基线 `codex/p0-governance@7f5d4c2`，P7 ACCEPTED。所有实施及独立 G3 使用 `gpt-6.1-terra/high/fork_turns=none`；不可用报告，不自行替换。P7 临时 6.2-sol 政策仅适用于 P7。

## 1. 目标、依据与边界

交付可从已提交 YAML 一条命令运行 E1–E5、保存原始记录、计算指标/统计、生成真实 PNG 与 SVG、生成审阅报告并安全发布已批准结果的实验框架。先完成离线 E1/E2 smoke，再接通 E3/E4/E5。工程验收不等于已完成论文正式样本或证实研究假设。不能把缺失 B1、失败求解、未达到强度的事件或空图伪装成有效对照。

已读 AGENTS.md、P8 G0、review-gates、开发规格 P8/7.1、设计 §4.4/6.9/11、ADR 0002/0003/0004、layout_rules、进度与现有公共实现。`.venv/Scripts/python.exe tools/verify_source.py` 全 PASS；系统 `python` 较旧导致 is_relative_to 错误，不作为源码失败，以下统一用项目 Python 3.11。

- 不改设计原文、生产求解器/目标函数/独立校验器/仿真器行为，不改 App 或 Agent 的既有对话行为。
- 用户本轮已明确选择“按原路径实现（推荐）”：B1 保留 `scheduler_core/baselines/b1_llm.py`，通过注入回调隔离服务；核心不导入 Agent、HTTP 或服务 SDK。此位置决定已解决，不再重复确认；真实付费调用未授权。不移动 B1、不设新 solver profile。
- 默认原有 8 workers 不变；smoke YAML 可显式 workers=1。依 ADR 0003，只有同环境证得最优时比较对应的目标/排程；有限预算不声称位级确定性，墙钟另记。
- 无真实付费调用。凭证只从环境读，缺凭证/费用授权/价格依据时在线执行前拒绝。测试用明确标记的 transport stub，不把 stub 结果计入研究表。D7/E6 标注、真人实验及其他 E6–E9 均不在本包。
- 正式配置保留 S/M/L=20/60/150 任务，5/10/20 设备，6/15/35 DAG，利用率 0.6/0.8/0.95，截止期三档，轻中重，至少 30 seeds；不要为了短时完成把正式配置改成 smoke。正式全矩阵是否实际执行与工程框架是否完备分别报告。

## 2. 文件所有权与调度

只允许下列文件/目录写入；其他文件只读。所有包可通过 ArtifactStore 写自己的忽略运行目录及 artifacts/tmp/p8-* 自检目录，不准互改运行。新增模块按职责拆分，通常 150–300 行；函数保持短小，不写大一统 runner。

| 包 | 唯一写入白名单 |
|---|---|
| A 运行与实验设计 | `experiments/__init__.py`、`experiments/contracts.py`、`experiments/config.py`、`experiments/run.py`、`experiments/cases.py`、`experiments/methods.py`、`experiments/events.py`、`experiments/ablations.py`、`experiments/slots.py`、`experiments/configs/experiments/*.yaml`；`tests/experiments/test_runner*.py`、`test_methods*.py`、`test_cases*.py`、`test_ablations*.py`、`test_slots*.py`（均在 tests/experiments）；`docs/agents/handoffs/p8-runner.md` |
| B 指标统计图表 | `experiments/metrics.py`、`experiments/stats.py`、`experiments/plots.py`、`experiments/reporting.py`；`tests/experiments/test_metrics*.py`、`test_stats*.py`、`test_plots*.py`、`test_reporting*.py`；`docs/agents/handoffs/p8-analysis.md` |
| C B1与发布 | `src/scheduler_core/baselines/b1_llm.py`、`src/agent/llm.py`（仅兼容新增实验请求入口）、`experiments/online.py`、`tools/make_report.py`；`tests/experiments/test_online*.py`、`tests/unit/test_b1*.py`、`tests/unit/tools/test_make_report*.py`；`docs/agents/handoffs/p8-online-report.md` |
| 独立 G3 | 仅 `docs/agents/handoffs/p8-review.md`，可在忽略目录生成独立探针，不修改交付实现 |
| root | `experiments/rolling.py`、`tests/experiments/test_rolling.py`（独占 E3 仿真实施）；P8 工作包、registry/RESUME/实际派发记录、PROGRESS、CHANGELOG、README、`tools/check.py` 的实验目录检查覆盖、必要 pyproject/lock/依赖登记、Git 提交推送 |

临时规划者只写本文件。root G1 后先派 A，要求先实现/自检 contracts/config 并发送契约冻结消息，再派 B/C；B/C 可在冻结前只读预研，不能自行改契约。三实施并行不超过可用槽数；G2 全部停写后派唯一独立 G3。root 提供 G1 结论与本文件完整路径，逐字发送下述公共块加对应专属块；不依赖历史继承。

## 3. 冻结的跨包接口 v1

由 A 在 `experiments/contracts.py` 实现下列公开对象，Pydantic v2 严格拒绝额外字段/非有限值。增补仅可为兼容可选字段，跨包改签名先报 root。输入模型 deep copy；JSON canonical hash 使用排序键且集合排序，排程标识/墙钟不混入语义输入哈希。

`Case`：`case_id:str, experiment:str, scale:str, seed:int, repeat:int, factor:str, factor_value:str, severity:str, slot_minutes:int, instance:Instance, base:Plan|None, events:list[Event], context:ValidationContext|None, params:ReplanParams`。initial case 的 base/context 为 None，events 空；replan case 的 instance 是已应用事件的实例，context 与同一 base 绑定，所有适配器都采用 post_applied 约定。E5 附属物理来源哈希写案例证据，不用改核心模型。

`MethodResult`：`status:str, plan:Plan|None, solver_status:str|None=None, level:int|None=None, gap:float|None=None, elapsed_s:float=0, reason:str|None=None, extras:dict[str,JSON]=空`。status 只用 `ok,no_plan,timeout,invalid,error,skipped`；CP-SAT FEASIBLE 不标 OPTIMAL；B3 None 不冒称不可行证明。

`ResultRow`：字段固定为 `schema_version=1, case_id, experiment, scale, seed, repeat, factor, factor_value, severity, slot_minutes, method, source, status, solver_status, reason, input_sha256, event_sha256, elapsed_s, generated, valid, violations, tardiness, moved, switched, mean_shift, urgent_delay, level, gap, extra_json`。其中 source 为 `offline,online,stub`；generated 为 bool；valid 为 bool 或 None；violations 为整数或 None；五项质量/稳定性、耗时、gap 为可空有限浮点（moved/switched 可整数）；level 可空整数；extra_json 为 JSON 对象字符串，用于滚动指标与 token/cost。缺值 CSV 为空，绝不转 0。seed/repeat 必须整数；status 取上述枚举。实验 ID 使用 `e1`…`e5`。ResultRow 输入来源及 hash 不能由汇总阶段伪造。

公开函数：

```python
# A
load_config(path: Path) -> ExperimentConfig
build_cases(config: ExperimentConfig) -> Iterable[Case]
execute_method(case: Case, method: str, config: ExperimentConfig) -> MethodResult
# B
measure(case: Case, method: str, result: MethodResult, *, source: str = "offline") -> ResultRow
render(rows: Sequence[ResultRow], run: Run, config: ExperimentConfig) -> list[str]
# C
run_online(case: Case, method: str, config: ExperimentConfig) -> MethodResult
# root；A 的 runner 对 e3 调用此函数，其余实验直接 execute_method
run_rolling(case: Case, method: str, config: ExperimentConfig, *,
            execute: Callable[[Case, str, ExperimentConfig], MethodResult]) -> MethodResult
```

E3 的 execute 是 A.execute_method：它只做一次给定 post instance/context 的重规划，不因 case.experiment=e3 递归进入 rolling；E3 分支仅在 runner。root 创建每次调用的 Case 深拷贝并保留实际 context/end_changes。run_rolling 的 plan 为最终计划，extras 至少包含 `simulation_log`（UTF-8 字符串）、`rolling_metrics`（JSON对象）、`external_sha256`、`validation_passed`、`replan_attempts`；A 把 simulation_log 单独写 raw 下日志文件后，ResultRow.extra_json 只引用日志相对路径和 rolling_metrics。B 对 E3 使用真实调用校验与日志汇总，不拿原始 case.instance/context 去误验最终状态；每次采用方案仍由真实 snapshot/context 独立校验。

ExperimentConfig 最低固定字段：`schema_version=1, name, mode:smoke|research, experiments:list[str], scales:list[str], utilizations:list[float], deadline_tightness:list[float], severities:list[str], seeds:list[int], repeats:int, methods:dict[str,list[str]], solver:ReplanParams, online_enabled:bool=False, bootstrap_samples:int, statistics_seed:int`；另含 `e5` 显式参数网格、`scenario`、`online` 配置对象，由 A 负责校验。B 只需访问 mode/bootstrap_samples/statistics_seed/experiments；C 的 online 包含 `authorized, max_cost, currency, input_price_per_million, output_price_per_million, pricing_source, max_calls`，价格可空但不能无价格时声称费用=0。密钥不得是配置字段。A 发初版完整 schema 后 C 不得另建不兼容字段。在线具体模型读取 agent/defaults.yaml，不硬编码或修改生产默认。

runner 顺序：读取/验证配置 → ArtifactStore.new_run → 保存配置、输入/事件/各方法计划及 Validator 结果 → 逐 case/method 调用并 measure → 保存 `raw/results.csv` → B 从此 CSV 重读并 render → 保存 `summary.json` 与成本摘要 → finish。render 返回相对输出路径列表，所有输出均在 finish 前生成。汇总重算须新建 derived run 并记输入原运行，不在 completed 目录追加图表。

manifest 保留真实 git dirty、版本、config hash、seeds、command；metadata 记录 mode、schema、online_enabled、`costs_path="raw/costs.json"` 等标量，复杂来源/逐次费用写该 manifest 引用的输出。finished 状态：预期 offline 排除 B1 不算失败，但报告 coverage 明确 offline-only；选中的方法失败/请求事件无法构建产生 partial；框架异常为 failed。不能吞掉异常并返回全成功。正常 smoke 必须至少有每组有效数据，不能只完成空报表。

CLI：`python -m experiments.run --config <path>`；返回 0=配置要求的工程运行完成，2=partial，1=框架/配置错误。输出完整 run 路径、状态、有效/缺失覆盖数。指定 B1 但未启用 online 时写 skipped 并 partial，不能悄悄拿 mock 代替。smoke 配置可只列离线方法且明确 B1 excluded。

## 4. 五组实验的可执行定义

### E1/E2 优先闭环

E1 `cp_sat` 直接用 solve_initial_detailed；`edd` 是确定性的拓扑就绪、EDD、最早可行位置规则，复用 B3 的公开入口在空 base、全部未开始任务及合法 context 下工作前，必须用测试确认它确实释放/安排全部任务；若不能，实验层独立小型 EDD 放置器，不用 CP-SAT 冒充规则。所有最终计划统一 validate。初始实例不保证可行，失败保留。

E2 `b2,b3,m` 使用同一个已校验初始 base、同一 now、同一个单事件和 post instance/context。M 调用已核实 `scheduler_core.replanning.pool.replan_candidates(inst, base, events, params, context=context, post_applied=True)`，选择 label=“均衡”的候选（若去重后未保留该标签，则按既有返回顺序首项，记录选择规则），禁止为 M 单独无限预算。B2 与 B3 使用现有公开 baselines；所有方法共享总墙钟上限、线程与种子。注意 pool 的 weight_grid 内 pair[0] 覆盖 alpha、pair[1] 缩放 beta，E5 β/α 必须同步构造实际 grid 并保存实际生效权重，不能只改被覆盖的 params.alpha。初始 base 求解成本另列，不计某一方法的独有时间。保存 base 与事件 SHA，配对可审计。

轻/中/重严格按直接受影响待执行任务比例：轻 <10%，中 10%–30%，重 >30%。E2 是单事件，使用单设备停用区间的可重现搜索（包括关键设备长时间停用）满足比例，不为满足中重级别偷偷叠加多个事件，不用递归影响域的放大比例冒充直接影响。有限搜索上限固定进 config，无法达到则 `case_unavailable` 原因与 partial，保留请求/实际比例，不能挑换种子直到成功或错标。可在 smoke 中只选可构造轻级，其余强度的生成边界由测试覆盖。

### E3 滚动仿真

复用 Simulator、Scenario、日志/replay 的公开协议，使用 scheduler_with_context 保留执行冻结和 overrun end-change 证据。B2/B3/M 共享实例、base、外部事件序列与按任务/attempt 键绑定的工期样本；仅相同 seed 不能作为配对证明。先构造/保存共同外生序列，再对各方法注入/回放。若既有 replay callback 不能传 context，在实验层构造 Simulator 回调适配，不改 simulator。不可重放上一方法的决策作为新方法的结果。保存每个完整日志、外生序列哈希、真实任务启动偏差和累计 adopted 变更；失败/未完成任务单列。复用 simulator.metrics 可用字段，并从日志重算累计改动与每次平均改动，不能将最终 plan 的 metrics 当累计指标。

### E4 全部四项消融

必须实现并对照 M：`no_stability` 将三项 beta 全置零但保留 alpha/gamma；`no_expansion` 使用既有 B2s 的全释放且保留稳定性目标；`no_impact` 不做影响域的后继/设备邻近闭包，以直接受影响任务作为 L0，随后采用同一邻域扩张/预算/目标；`lexicographic` 对照 weighted。no_impact 与 B2s 不是同一个别名。所有消融仅 experiments 包装现有 analyze_impact/neighborhoods/solve_neighborhood，不 monkeypatch、不改生产实现。free 永远排除 frozen，独立校验含同一 context。

字典序依据 §6.4 的“可行 → 延期 → 改动”。硬约束由现有模型保证；对延期及稳定性整数化后，可在实验层用已证明的下级有限上界构造精确支配系数，再传现有 ReplanParams/solve_neighborhood。先读取 objective_coefficients 的整数缩放与 LIMIT，证明最小一级增量严格超过所有下级可能变化；不能以任意巨大 alpha 近似，不能把两个阶段分别选出的不同计划拼接。紧急项作为固定末级 tie-break 明确记配置与报告，不改 weighted M。有限预算时标注 lexicographic 目标的 incumbent 而非已证字典序最优。超出安全整数范围明确 error，不饶过 LIMIT。小枚举 oracle 同时验证字典序与 weighted 有区别、一级优先严格成立；若无法通过则返工该项，不整项永久 skipped 后称 E4 完成。

### E5 四个参数轴

β/α 网格共同缩放三项 beta 保持稳定性内部比例；W、总预算、时间槽粒度分别单因素变化，其余保持相同。每个点保留原实例/事件物理来源及独立配置。不能改变核心默认，也不能把切换 num_workers 当原规格中的时间槽敏感性。

时间槽至少 5/10 分钟：从同一个物理分钟案例转换 axis、horizon、now、duration、release、deadline、blocked/person calendars、setup、precedence lag、事件区间、W；不得只改 slot_minutes 标签。下界向上取整、上界向下取整、占用区间向外取整，短任务 duration 向上取整，记录量化规则和无法表示状态。每粒度在对应约束实例上重新求初始 base，而非把旧 plan 强制当可行。物理时域保持相同，5 分钟 source 无损；10 分钟舍入可造成不可行，必须保留并解释，不能悄悄放松约束。图中时间指标换算为分钟，权重目标采用原槽语义并披露，不能暗改 solver 的归一化目标。

## 5. 指标、统计、图表、发布

B 从 assignment 与独立 validate 重算指标，不信任 plan.metrics 默认值。硬违反率分母为实际生成的计划；可行比例分母为请求尝试；两者分母同时报告。无计划不是零违反方案，也不是可行。urgent_delay 按 §11.3 完成减截止期，区别于 solver 优化的紧急完成时间和；多紧急任务逐项保存，再明确聚合。平均偏移只对开始发生变化的共同任务，交换设备但不改开始不混进分母；没有改动时 0。gap 无上界证据为 None。

每表列明请求、有效、失败、排除 B1/stub、配对数；绘图仅用有证据数据，不填零。E3 另列累计延期、累计改动、重规划次数、平均改动、启动偏差、busy/available 利用率和 unfinished/interrupted。

配对键为实验、物理 case 身份、seed、repeat、除比较轴以外全部条件；不同方法和不同参数不得跨条件误配。重复运行先保存原始重复和方差，以 seed/case 为统计单位（对重复取均值）后作配对检验，避免把同一实例多次当独立种子。实施 Wilcoxon signed-rank（零差剔除、ties 平均秩、双侧；小样本精确符号枚举/DP，大样本 tie 修正近似并标注）、Holm、配对 rank-biserial 效应量、按配对 case 重采样的 bootstrap 95% CI，固定统计 RNG。全零差、单对、缺失、ties、多个比较必须有手算/枚举 oracle。校正 family 显式为同实验/条件/指标下所请求的方法对比，不把全部表任意混在一起。不足样本打印 exploratory/insufficient，不宣称显著研究结论。

统计优先 NumPy 与标准库。科学图表使用 Matplotlib Agg 和原生 savefig 导出真实 PNG+SVG，不自行实现栅格绘制器。root 已核实 Matplotlib 3.10.8 官方 Python 要求及 PSF-based 许可/两格式支持，root 独占版本/lock/传递依赖登记；B 等依赖可用再运行图表，不擅改 pyproject。输出每组至少一张有轴、单位、图例、样本数、缺失提示的 PNG+SVG。G2/G3 必须实际打开 PNG 核对可读性、无裁切与两种格式数据一致。ADR 0004 允许 SVG 或 PDF，毋须同时实现三格式。

`tools/make_report.py --run <run-dir>` 默认 dry-run，检查 completed、真实 clean git 来源、配置/manifest/output 有效性、路径无链接穿越、真实图格式。`--apply --approved-by <name>` 为操作者明确发布已获用户审核结果，不自动把任意字符串当用户授权。正式执行前 root 核对本会话用户明确审核；本包只测临时模拟目录。发布仅列白名单表/图，复制真实格式，不覆盖已有目标；登记 docs/results/INDEX.md 的完整 run_id、commit、config_sha256、command、源/目的与哈希。拒绝 dirty、partial、running、扩展名伪装、未知输出、重复目标。多文件失败回滚新文件或明确失败清单，不能留成功索引但缺图。输入运行不变。未审核的工程结果留 artifacts，不写真实 docs/results。

## 6. B1 在线支持与成本契约

保留位置，核心 b1_llm 只依赖模型/Validator 与注入 callback。B1a 一次，B1b 最多三次总生成并反馈逐条 Validator 违反，B1c 思考模式一次，固定共同模板/实例/事件/now；在线只 S/M，L 明确 excluded。失败 JSON/Pydantic、超时、违反与无计划分别保留。使用相同总墙钟预算，重试/反馈共享余额而非每次重置；计时含请求构造和实际调用，transport timeout 不能超过剩余预算。B1 不利用 CP-SAT 修复其输出。

保留原规格公开入口 `b1_llm_replan(inst, plan0, events, llm, *, feedback_rounds: int = 0) -> Plan | None`，新增 keyword-only context/budget 或 detailed helper 可兼容扩展；B1b feedback_rounds=2 表示首次加两轮，不允许三轮反馈再加首次共四次。Detailed 结果保留最后的已解析无效 plan 与每轮校验/解析结果供实验统计，兼容公开入口只返回通过校验的 plan。主方案违反率按每个方法/案例的最终生成方案统计，反馈中间轮作为附表，不悄悄扩大主表分母；所有解析失败或从未生成方案的尝试仍计可行率分母。

HTTP 仅在 src/agent/llm.py，兼容新增生成计划接口，保留既有 extract/explain/route 测试。C 负责 injected callback 返回计划 JSON 与 usage/模型版本/耗时元数据；experiments/online.py 做授权/预算检查并选择 thinking enabled/disabled。构造 DeepSeek 会调用 /models，所以离线分支连构造都禁止。模型名和支持参数以已核实本地 P6 记录为依据；若需额外官方核实报告 root，不发付费请求试探。

费用防护：总 max_calls、max_cost、每请求 max_tokens、token价格与来源/日期，发送前以保守输入与最大输出费用预留额度；usage 缺失时保留未知并停止后续在线请求，不按 0 继续。含 cached/reasoning token 时不虚构精确计价，不支持的价格结构拒绝在线或保守上界并标明 estimated。原始响应/错误/headers 不落盘，trace 只允许脱敏字段；每次 actual/estimated/unknown 与总费用写 outputs，并由 manifest 的 costs_path 引用。无授权的付费运行是实际 G4，代码支持与离线验收继续。

## 7. 验收命令与证据

以下从仓库根执行。环境 `PYTHONPATH=src` 在 shell 显式设置；不得用全局 Python。root 把 experiments 纳入 tools/check.py 的 Ruff/format/mypy，与现有覆盖一致。

```powershell
$env:PYTHONPATH = 'src'
.venv/Scripts/python.exe tools/verify_source.py
.venv/Scripts/python.exe -m pytest -q tests/experiments tests/unit/test_b1.py tests/unit/tools/test_make_report.py
.venv/Scripts/python.exe -m experiments.run --config experiments/configs/experiments/smoke-e1-e2.yaml
.venv/Scripts/python.exe -m experiments.run --config experiments/configs/experiments/smoke-e1-e5.yaml
.venv/Scripts/python.exe -m ruff check experiments
.venv/Scripts/python.exe -m ruff format --check experiments
.venv/Scripts/python.exe -m mypy --explicit-package-bases experiments
.venv/Scripts/python.exe tools/check.py
```

测试文件根名称须创建为上例 test_b1.py、test_make_report.py，其他可拆分，避免命令指向不存在文件。两个 smoke 应返回 0，五组均有有效行/表/真实图，manifest completed，B1 coverage excluded_offline，所有数据位于 ignored artifacts。如真实生成器/硬截止导致样本失败，不改规则或选择性丢行；调整明确 smoke 输入而不是假报全成功，并保留失败的首个运行及原因。research.yaml 至少能校验完整矩阵与 plan-only 列出预期规模（A 可增加 `--plan-only`，只输出清单，不伪造运行），不要求在一次 G2 跑完巨大矩阵。

需要证明：离线 monkeypatch 网络为拒绝仍通过；固定输入/事件 hash 配对；重复 run 不覆盖；失败/invalid 无法混入可行统计；四消融确实走不同分支且有数值 oracle；5/10 分钟真实变换；E3 日志配对与冻结证据；bootstrap seed 可复现；在线总预算/反馈三次上限/缺凭证/脱敏；发布安全与真实格式。已有业务测试不能删弱。root 全套通过后无新变化不反复重跑。

G2 交接列用途、真实命令/退出码/计数、输出路径、受限事项、未运行的研究矩阵/在线项、所有权差异。G3 ACCEPT 只表示工程实现及离线证据可接受；研究完整度单列。G4：常规 API/命名/模块化 N/A（用户工程委托）；付费真实调用、正式发布审核、改变研究定义才转用户，不能因“暂不在线”停整个 P8。G5 由 root 更新进度、以 chm 提交、cc703 普通推送核 SHA，不提交生成物/密钥、不强推。

## 8. 公共逐字派发块

你是 Replan-mutil-agent P8 专项。仓库绝对路径 D:/桌面/毕业设计/Replan-mutil-agent，每次 shell 明确 workdir。基线 codex/p0-governance@7f5d4c2，P7 已验收。实际模型必须 gpt-6.1-terra/high/fork_turns=none，不可用立即报告，不替代。用户要求“分发多agent 完成P8”。读取 AGENTS.md、docs/work-packages/p8.md、docs/agents/prompts/p8-temp-plan.v001.md 全文、相关设计原文/ADR 与你调用的真实 API；本计划来源 temp，不冒称 Claude。只在 root 明确 G1 PASS 后实施。按该 v001 的白名单与冻结契约执行，不依赖聊天继承；其他文件只读，不改生产算法或研究协议。用项目 .venv/Scripts/python.exe；无付费调用，不提交 Git、不推送、不改 Git 配置、不写真实 docs/results。并行工作不覆盖他人改动；需要越界先报 root。所有产物经 ArtifactStore。定期发简短进展与接口/阻塞，G2 完成写自己的 handoff 并停写，提交实际命令/结果/限制，不用“应该通过”代替运行。范围内可自主修复，争议只暂停相关部分。

### A 专属逐字派发块

你负责 A 运行与实验设计，唯一白名单见 v001 §2 的 A 行。先实现 contracts.py/config.py，发送完整可导入的字段/签名及小型序列化测试结果给 root，冻结后通知 B/C；不得让他们猜 schema。随后实现 cases、methods、E2 单事件强度、E4 四项真实消融、E5 四个参数轴、runner 和 smoke/research YAML。E3 rolling.py 与 test_rolling.py 由 root 独占，你按 §3 接 run_rolling 与单次 execute_method，并保存返回日志，不编辑 rolling.py。严格执行 §§3–4，M 读取实际候选 API 而不是自行重造策略；同时报告 B1 缺失研究覆盖。先跑 E1/E2 再全五组 smoke，与 B 的 render 和 C 的 run_online 对接。不要在 B 未完成时用占位报表宣称端到端成功。完成后写 docs/agents/handoffs/p8-runner.md，附有效与失败 case、运行目录、配对 hash、时间槽与消融 oracle，停写等待 G3。

### B 专属逐字派发块

你负责 B 指标、统计、真实 PNG/SVG 与报告，唯一白名单见 v001 §2 的 B 行。等 A 冻结 contracts 后导入，不能编辑它。实现 measure 和 render，严格执行 §§3、5；render 在运行关闭前从 raw/results.csv 重读生成，不依赖内存伪造图。先用手算/独立小枚举验证统计与分母、ties、零差、配对遗漏，再接 A 真 smoke；用 Matplotlib Agg/savefig 原生生成 PNG/SVG，root 负责已核实 3.10.8 依赖/lock/许可登记，不自行扩白名单。对 E1–E5 输出实际有数据、可读、单位明确的图表与 coverage，打开 PNG 自检。完成后写 docs/agents/handoffs/p8-analysis.md，附测试、图像绝对路径、查看结果与统计限制，停写等待 G3。

### C 专属逐字派发块

你负责 C B1 支持与结果发布，唯一白名单见 v001 §2 的 C 行。严格执行 §§3、5、6。B1 核心保持原路径并注入回调，HTTP 全在 agent/llm.py 的兼容新增方法；不修改现有 Agent 默认或输出语义。离线不构造在线 client。实现 B1a/B1b/B1c、三次总轮数、剩余墙钟传输超时、费用预留/未知费用停止、环境凭证与脱敏，以 transport stub 作明确离线测试；禁止实际模型请求。发布 CLI 默认 dry-run，实际用户论文目录不写，安全拒绝 dirty/partial/伪格式/路径穿越/覆盖，临时目录测试完整发布与回滚/失败证据。用 test_b1.py 和 test_make_report.py 作为主测试入口。完成后写 docs/agents/handoffs/p8-online-report.md，列兼容测试、在线未执行事实、费用/凭证要求、发布检验，停写等待 G3。

### 独立 G3 逐字派发块

你是唯一独立 P8 G3 reviewer，未参与实施。仓库 D:/桌面/毕业设计/Replan-mutil-agent，每次 shell 指定 workdir；实际模型 gpt-6.1-terra/high/fork_turns=none，不可用报告。读取 AGENTS.md、P8 G0/G1、docs/agents/prompts/p8-temp-plan.v001.md、三个 G2 handoff、git diff 和实际 API。只可写 docs/agents/handoffs/p8-review.md，并在 artifacts/tmp 自己的目录作探针；不修实现、不提交、不联网付费、不写真实 docs/results。审查全部所有权与来源，独立验证 raw CSV→统计→图、同实例事件配对、失败/缺值分母、真实五组覆盖、四消融实际差异/lex 优先证明、时间槽物理换算、滚动冻结/context、B1注入边界/轮数/时间费用限制/脱敏与离线零网络、ArtifactStore 不覆盖和发布安全。独立检查至少一张各实验 PNG 可读且与 SVG/表数值一致，测试手算统计/失败 case，不只复述作者自检。检查正式研究矩阵≥30 seeds 保留、smoke 未冒充结论、B1 online 未实测明确披露、D7/E6 不被算完成。报告 ACCEPT/REWORK/ESCALATE，每项含文件行/探针命令/结果与严重度；若返工，由 root 派原作者修后你复审，不自己改。G4 只列真实业务/评估协议/费用/用户发布决定，不把已委托工程细节升级；工程验收和研究实证状态必须分开。完成写报告并停写。
