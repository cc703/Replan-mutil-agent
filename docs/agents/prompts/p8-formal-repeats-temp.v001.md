# P8 正式输入三次重复：独立工程小包 v001

2026-12-04 · 临时 planner `/root/s2_temp` · 工作目录 `D:\Default\Replan-mutil agent`。

来源为 root 的明确规划任务与 ADR0008 末段用户裁决：每个正式输入运行三次，分别报告输入间差异与同一输入重复方差；实例、初排、事件和时钟固定，逐次保留失败。仅本文件是本次规划写入；尚未实施或运行正式研究。实际模型由 root 派发记录核实，不修改历史来源。本包可独立于正式校准构造落地，但不替代校准输入验收。

## 一、已核实的问题

已读最新 ADR0008、`experiments/cases.py`、`contracts.py`、`reporting.py`、`rolling.py`、正式配置及现有案例/统计测试。当前 `research.yaml` 为 30 seeds、repeats=1。`build_cases` 把 repeat 放在最外层交叉积中，每次重新生成实例、以 `(seed+repeat)%2**31` 求初排，再按该初排选择事件；E5 时间槽基准也在各重复内重新求解。相同生成种子的原始实例可以相同，但基准及事件并未冻结。

本轮只读 Python mock 探针：读取 smoke-e1-e2.yaml，仅内存改为 seed22、repeats3，将 `_initial_plan` 替换为返回 None，遍历 `build_cases`。实际 `_initial_plan` 被调用 3 次，seed 为 22、23、24；E1 实例 hash 去重后为 1，现 `input_hash` 去重为 3，repeat 为 0/1/2。没有真实求解或文件产物。此探针证实重复构造和 seed 差异，不声称实测三个计划已经不同。

`input_hash` 包含 instance、base assignments、context、params；params.seed 随 repeat 改变，因此完整执行 hash 不同本身正常。不能把它直接当跨重复固定输入 hash，也不能删除 params 来让已有执行身份变弱。现有 `comparisons` 按同 repeat 的相同 input/event hash 配对，然后对同 case/seed 的差值求均值再检验，已避免把三个重复直接当三个独立输入；但尚未校验同 case 的重复是否来自固定基准/事件、会合并重复行，也没有同输入样本方差和完整缺失计数。

## 二、范围与不依赖项

本包只完成：正式配置设三次；通用案例入口先冻结输入后展开重复；严格重复身份核查；从保存的 CSV 分别生成重复内与输入间描述统计；保持按独立输入配对检验。配置和合成探针、一次极小离线真实运行即可验收，不要求等 810 格校准构造，不执行全矩阵，不调用付费服务。

不修改 S0/S1/S2 校准源码、配置、产物或方法；S2 三种子覆盖诊断维持原预算。不得在校准方法包上并发写文件。以后校准输入导出/方法执行模块须复用本包的纯重复展开和报告契约，另由其 G1 适配；本包不能声称通用 `experiments.run` 已能加载校准输入。原生成器既定分布保持不变。

正式配置保持 30 seeds、全部规模/负载/紧度、方法与所有预算，只把 repeats 从 1 改 3；付费保持关闭。计划计数成为 E1=2430、E2/E3/E4 各7290、E5=87480，均为“含重复的案例数”；独立物理坐标仍为 E1=810、其余原场景数量不变。报告两种数，不能写成新增独立样本。

## 三、冻结与重复的精确定义

1. 每个 `(scale, utilization, tightness, seed)` 只生成一次原始实例和权重量化实例。用于构造 E2/E3/E4/E5 的实际初排仅求一次，构造 seed 固定为原 seed（等价旧 repeat0）；各严重度的事件或滚动外生序列仅选择一次。失败也冻结：首次无基准不能在 repeat1/2 偷偷重求到成功后换输入。构造失败属于输入侧缺口，仍保留三个未执行记录及共同原因。
2. E5 每个因子值形成一个独立的固定 Case 模板；10分钟转换所需的基准每个实际转换模板只求一次，再复制三次，不能把三次粗粒度求解当同一个固定输入。不同因子/粒度的 frozen hash 本就可以不同；保留跨参数的 physical_sha256。不得修改既定舍入、时域或事件语义。
3. 一个模板包含 instance、完整基准、event顺序、context、now/axis、全部求解参数和元数据。使用深复制展开 repeat=0/1/2，仅修改 repeat 与方法运行的 params.seed，沿用已有工程映射 `(input_seed+repeat)%2**31`。同一 repeat 所有方法拿同样 seed；input seed 保持不变。这测量固定物理输入下随已登记运行 seed 与多线程执行变化的重复差异，不称作“固定 solver seed 的纯线程噪声实验”。原用户要求固定的是输入/初排/事件/时钟；本映射由 G1 明示冻结，不再暗中变化。
4. E1 三次 CP-SAT 是被比较方法的三个真实尝试，其输出不能更新 E2 等实验的冻结基准。用于输入构造的那一次 CP 初排不是三次方法尝试之一，也不能复制原 CP 结果三次凑数。EDD/B3 即使确定性，也执行三次并保留实际时间。
5. E3 的外生事件和仿真起点固定，现 `run_rolling` 使用 case.seed 的仿真随机流保持不变，以隔离输入扰动；各重复执行状态可以因方案变化而不同，不能强制不同方法的内生触发时间相同。不要改仿真器。
6. 增加 `frozen_input_sha256` 和 `run_solver_seed` 到 Case metadata，并经 runner 的 case_metadata 进入 ResultRow.extra_json。frozen hash 由完整实例、完整基准、context、事件、全部参数（仅排除 params.seed）、必要固定条件计算；不包含 repeat、运行耗时、这项 hash 自身或方法输出。用于不同物理样本的身份还须带规模/负载/紧度/input seed/因子/严重度，不仅依赖内容碰巧相同。现 `input_hash` 和 `event_hash` 算法原样保留，用于同 repeat 的严格执行配对。
7. 编排可流式按一个物理坐标冻结小组模板后逐 repeat 输出，不缓存全矩阵；repeat1 的方法不得原地污染 repeat0 或模板。只有一个 repeat 的旧 smoke 配置仍可用，不能全局强制所有 ExperimentConfig.repeats=3。

## 四、报告与统计的精确定义

以条件分层，不把同 seed 的不同负载/紧度/严重度池化当独立输入。沿用既有统计方法和 Holm 比较族，不改算法或新增检验。

- 逐输入、逐方法、逐指标保存 expected repeats、实际 repeat ID、attempted、valid、missing/invalid/timeout/error 原因。重复 ID 超范围、同 method/condition/input/repeat 重复行、或同输入 frozen hash 漂移属于审计错误；不得平均重复行消除冲突。旧报告不具备新 hash 时保持显式 legacy 状态，不宣称验证了冻结，不更改旧 CSV。
- 质量指标（延期、改动、换设备、偏移、E1 makespan 等）只用独立有效计划；运行耗时作为效率描述可用实际已执行的失败尝试，单独记录其 n 与状态，不能用 skipped 的零值补齐。现有“有效配对上的 elapsed_s 比较”保持原语义，另列全部尝试耗时，不偷偷更换检验样本。
- 同输入重复样本均值 `mean(x)`，样本方差 `sum((x-mean)^2)/(n-1)`；n<2 则方差 null 并解释，三次确定值相同才为0。时间先换算成统一分钟/秒再算方差，方差单位相应为分钟平方/秒平方。n=2 是两次可用结果方差，不标成三次完整方差。
- 输入间差异由同一条件/方法下各独立输入的均值计算，另报输入均值的样本方差、输入数、每个输入有效重复数。不能把90个运行混在一起算一个方差冒称输入间差异；输入间方差不宣称是扣除运行噪声后的随机效应方差分量。
- 两方法在同输入同 repeat 内，只有双方有效、input hash 和 event hash 相同才形成完整配对差值。每个输入对可用配对重复差值求平均后，才进入 Wilcoxon/效应量/bootstrap；独立单位为输入，最大30个每条件而不是90个。缺失重复显式报 `paired_repeats=0..3`、排除原因；有1/2个有效配对时按既有可用配对语义保留该输入并披露，不能补零或重试选优。测试的 n 不得超过独立输入数。
- E5 同 physical identity 的因子水平对照也先折叠重复；不同因子值各自要通过冻结审计，不能要求不同粒度之间的执行 hash 相同。现有 parameter_comparisons 的配对语义保持。

追加 `reports/<experiment>-repeat-summary.json`（逐输入）和 `reports/<experiment>-between-input-summary.json`（条件分层），coverage 写明独立输入数/尝试数/完整三次输入数。权威数据仍为已存 raw/results.csv，新文件须纳入 manifest。现有图可保留“逐次尝试分布”，但标签需明确样本单位为运行次数，不能标独立输入数；不要求新增图表框架。

## 五、实施与文件范围

实施提示词：在上述绝对目录，读 AGENTS、ADR0008、P8 工作包、工程规范和本计划，先核验原文及实际工作树。只能写以下白名单，采用当前适用模型配置，不能提交/推送、添加依赖、改生产求解/校验行为或触碰并行 S2。纯 helper 放独立小模块，避免把 reporting/cases 膨胀成巨型文件。实现前 root 完成 G1；接口或写入范围实质变化先反馈。

- `experiments/configs/experiments/research.yaml`：仅 repeats=3。
- `experiments/repeats.py`（新增）：冻结身份和深复制展开；不依赖校准归档。
- `experiments/cases.py`：按物理坐标构造模板后展开重复；保持 repeat1 旧行为及 E5 物理转换。
- `experiments/repeat_reporting.py`（新增）：重复身份验证、方差/输入间汇总；读 ResultRow，不求解。
- `experiments/reporting.py`：调用新验证/汇总、显式计数；保留检验算法和既有比较族。
- `experiments/plots.py`：仅必要的运行次数样本标签，不改图表选择/数值。
- `tests/experiments/test_cases.py`：更新正式计数预期，保留原断言。
- `tests/experiments/test_repeats.py`、`test_repeat_reporting.py`（新增）；`tests/experiments/test_reporting.py` 仅补必要重复计数/兼容断言。
- `docs/agents/handoffs/p8-formal-repeats-implementation.md`，及 ArtifactStore 创建的新极小验证运行。

不改 contracts.py 的已有 hash 定义、stats.py 数学实现、原 smoke YAML、S0/S1/S2、正式校准 methods 包。若 runner 已有 metadata 传递不足，先向 root 展示缺口和最小追加范围；当前 run._capture 已把 case.metadata 放入 extras，不预先扩大范围。root 独占工作包/ADR/进度/派发/Git。

## 六、最小验证与独立 G3

1. 合成 mock 输入让 `_initial_plan` 每调用一次返回不同合法基准，事件选择也能标识调用序号；三次最终 Case 的基准/事件/frozen hash 必须相同，构造调用次数不随 repeat 增长。验证 E5 粗粒度模板和缺基准模板同样只构造一次。不能只用恒等返回替身掩盖重复求解。
2. 验证 repeat0/1/2 的 params.seed、现执行 hash 与 frozen hash，变动任一 deadline/base/event/context/clock 应被跨重复校验拒绝；深复制后改单个 repeat 不影响另两次。不同方法同 repeat 配对 hash 相同。单 repeat 的旧 smoke 行为及失败类别保持。
3. 手算同输入 `[1,2,3]` 均值2、样本方差1，第二输入 `[4,5,6]` 均值5、样本方差1；输入均值 `[2,5]` 样本方差4.5，不能混用六行方差。缺一条质量结果时 n=2 并明示；一条/全失败方差null；三次相同方差0。测试时间单位平方缩放、重复行拒绝、失败耗时与有效配对耗时分开。
4. 两个输入各三个重复的配对测试，Wilcoxon/bootstrap 独立样本数为2；注入一个失败重复后只减少配对重复数，不把输入数变成5。不同负载/紧度同seed不能错误池化。保留现有 hash mismatch 和 E5 参数配对测试。
5. 正式 `--plan-only` 输出验证2430/7290/7290/7290/87480，另从配置算独立810/2430/2430/2430/29160。只计划，不运行正式矩阵。
6. 用 ArtifactStore 保存一份极小离线配置（一个既有可行 smoke 物理种子、E1/E2、一个严重度、repeats3、原10秒8线程、无线上），真实跑通并逐次独立验证；不要修改旧 smoke 配置文件。这是输入冻结/报告验收，不是研究效果证据。运行前核对预计仅 E1六条+E2九条方法尝试及一次构造初排；失败也保留。从其 CSV 重算两层统计，不重复求解复验。

定向运行 `pytest tests/experiments/test_cases.py tests/experiments/test_repeats.py tests/experiments/test_repeat_reporting.py tests/experiments/test_reporting.py -q`，其余必要 regression 由实际依赖选择；root 最后统一检查。每个命令记录实际结果，未执行不填PASS。

独立 reviewer 未参与实施，只写 `docs/agents/handoffs/p8-formal-repeats-review.md`。查原始模板与三次实际输入同一性、构造初排和方法初排分离、全部失败行、CSV方差手算与独立单位、实际配置和模型记录。独立探针验证拒绝漂移和重复行；给 ACCEPT/REWORK/ESCALATE，不重跑大实验、不修改被审源码。

## 七、完成后可说什么

工程通过后可称“正式三次重复配置、输入冻结及分层统计已实现并用极小离线实测验证”。不能称810个正式输入已构造、正式对照已跑完或论文结论已成立。正式 E1/E2 离线方法最大结果槽位由8910变26730，10秒名义方法预算约74.25小时，另加输入构造基准/认证/建模/审计。三次方法初排都是真实尝试，不再把单次认证 CP 结果复用三份；这也覆盖上轮方法规划的一次运行/复用估算。正式完整输入和实际 eligible 计数就绪后重新冻结运行预算与分片。

本小包无新增研究问题需要用户重复裁决；重复数已定，方差与身份检查是落地细化。若实施试图改变原样本分布、统计比较族、预算/线程或三次缺失处理的已有语义，则停相关变化并回 G1，不以此包为授权扩张。
