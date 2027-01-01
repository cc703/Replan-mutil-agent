# 研究续作临时计划 v001

## 来源、实查与权限

本次用户要求按前述建议制定计划并执行。root 委派 temp 在外部 Claude 不可用时完成规划；本文为 temp 输出，待 root G1，不冒称 Claude 输出。实际模型与推理配置由 root 按运行元数据记录。temp 只写本文，不修改源码、不执行研究求解、不调用其他智能体、不进行 Git 写操作或外部请求。

已只读检查 AGENTS.md、P8 S0/S1/S2、方法与正式重复工作包、两个同号 ADR 0008、早期 constructive_v1 的 G1 方案、实际校准/重复代码与配置。`python tools/verify_source.py` 全部 PASS。当前 HEAD 为 `07de9d5`，工作区有前端视觉包与早期 constructive_v1 未提交改动。现有 `artifacts/runs/experiment` 下未见文档指向的 S0/S1/S2 归档；不能根据历史工作包中的数量伪造本机证据，也不能把新求解当作历史运行重放。

优先级：隔离旧包 → 重建 63 坐标 → 新坐标注册及覆盖扩展 → 复核覆盖和预算 → 正式三次对照。P9 旧对话代码恢复与恢复见证审查另包进行，不改变实验口径。

## 不变口径与数据族隔离

1. 新主线以 `docs/decisions/0008-e1-e2-calibration.md` 为准，沿用 `controlled_overlay_v1` 受控校准家族与任务级参考跨度公式：`r + ceil((1 + 3 * (1 - τ)) * (e - r))`，三档为 13/4、5/2、7/4。只改截止期时不改资源、视野或负载分母。
2. 早期 `docs/decisions/0008-research-feasible-baselines.md` 与 `research-baselines-temp-plan.v001.md` 是另一个历史来源；其 `constructive_v1` 工期、日历和截止公式不同。按它已有 G1 整理与验证，保留历史身份，不将该族纳入本轮校准分母，不将两个 ADR 覆写成同一决定。root 用完整路径区分同号文件。
3. 保留全部预登记坐标及结构性缺口；初排率分母为全部坐标，事件恢复率分母为初排有效且实际构造了相应事件的场景，另报未构造事件和原因。已有工作包按有效初排格展示的诊断计数可保留，但需明确其分母，不能混成正式恢复率。
4. 条件性全类不可恢复证书、已枚举窗口不可恢复、构造失败、未找到见证、限时未知、方法失败分别报告。枚举中的窗口均失败不等于所有窗口不可恢复；固定参考/备用见证失败不等于实例无解。
5. 性能比较只消费预先独立验证并冻结的共同输入。构造见证/备用/恢复证明不能泄漏到方法输入、求解提示或比较方法的初始解中。所有方法尝试与失败逐次计数；质量只在同输入、同重复、双方独立校验通过的完整配对统计，明确排除数量。
6. 正式每输入三次，复用已验收 `experiments/repeats.py`：物理输入不随 repeat 改变，求解种子按既有 `(case.seed + repeat) % 2**31`，同一重复内各方法一致。输入间差异与输入内重复方差分开。不得把三次旧 CP-SAT 结果复制当三次运行。
7. 不修改生产求解器、校验器、业务确认、目标函数、单设备事件定义、人员/准备/日历语义。无 DeepSeek 付费调用、联网取数、D7 正式评测、论文发布或 P9 新功能开发。

## 实际代码限制

- `s0_config.py` 硬锁三规模、种子 0/1/2、R0–R3、60%/0.25、16 次偏移、50,000 候选、10 秒/8 线程、60 分钟共享预算。
- `s1_config.py` 硬锁种子 0/1/2、80/95%、0.25、六个容量候选、50,000 事件候选、10 秒/8 线程、180 分钟。
- `s2_config.py` 和 `s2_records.py`/审计硬锁 60/80%、0.50/0.75、种子 0/1/2，共 36 格；不能仅编辑 YAML 扩展。
- `s1_cells.build_cell` 先按 `calculate_bounds` 排除初排容量不足，再在确定性容量顺序中保留参考和热点后缀备用。新种子必须重算界限和全部尝试，不能引用旧九格结论。
- `s1_bounds.calculate_bounds` 明确要求单位容量/需求、now=0、PENDING、唯一已知兼容设备、工期至少三槽；初排条件为占用下界大于容差容量上界。严重度证书须逐台核对兼容任务数及损失下界。前提不满足时不得套证书。
- `s2_cells.transform` 当前有 `min(H, ...)`，但 `make_cell` 强制供体旧截止满足 13/4 且严格小于 H，较紧倍率下该截断不生效。新扩展要显式证明相同前提或用无截断公式，不悄悄扩展该 helper 的域，也不重写已验收历史行为。
- `method_inputs.py`、`method_run.jobs_for` 和 `method_audit.py` 固定 54 格，方法配置 repeats=1，CP-SAT 初排复用认证首次结果。它们是已验收小样本工具，不是正式三次入口。
- `s0_events.candidates` 先生成全部候选再截取 50,000；时间与内存并非仅受截取条数控制。覆盖预算必须实测候选生成、验证、落盘耗时，不能只乘求解时限。

## 包 A：清理旧 constructive_v1 工作包

目的为保留与可审查，不重新选择研究口径。实施前 root 保存完整 dirty 文件清单和差异快照，登记旧包、前端包与本次新包所有权。禁止 `reset --hard`、`clean`、整树覆盖或删除未提交文件。

继续按已有 G1 白名单核查 `experiments/feasible*.py`、`baseline_audit.py`、`baseline_store.py`、旧配置及对 `cases.py/config.py/run.py/slots.py` 的接入改动。先确认未改默认自然生成路径及已验收校准/重复接口；具体修复和测试继续受原计划约束。交接记录哪些验收已做、哪些尚未做，不用本轮 63/810 校准运行代替旧包验收。耗时大的旧包全矩阵未做时保留其未完成状态，不让其阻塞已隔离的校准主线。

优先由 root 建立来自 HEAD 的独立校准工作树并迁入本轮授权新文件，或完成旧包审查后形成干净边界。任何运行 manifest 必须记录真实代码版本和 dirty 状态，不标注不存在的干净提交。前端改动不得混入旧包清理。

实施提示词：只按 research-baselines-temp-plan.v001.md 的原 G1 处理 constructive_v1；审查 dirty 接入对现有默认行为的影响，保存现状和来源，做必要回归，提出精确文件清单与真实验证。不得改用校准族填补旧包验收，不改已接受 ADR，不运行正式大批方法。只写原白名单及 `docs/agents/handoffs/research-continuation-legacy.md`。Git 与进度由 root 独写。

## 包 B：重建可重建的 63 坐标

63 个唯一主线坐标为：S0 的 R3 九格（60%/0.25）+ S1 十八格（80/95%/0.25）+ S2 三十六格（60/80%/0.50/0.75）。S0 R0–R2 另有 27 个资源诊断格，不能再次计入 63。登记 189 个主线严重度占位行，缺初排/事件也保留。

按现有命令新建 S0 构造与认证、S1、S2 归档。不需要为“覆盖恢复”提前执行单次方法对照。S0 构造和认证共享原 60 分钟期限，须连续执行；预算结束时保留失败/partial 并另建获准新运行，不续写 completed 目录或重置旧期限。S1/S2 各用原 180 分钟期限。目录名和报告标记 reconstructed，记录本次来源及历史参考路径缺失。

审计逐层执行，只消费各阶段实际返回的新路径。独立校验参考、真实 CP-SAT 初排、实际事件、恢复见证父计划和上下文；重算利用率、严重度及证书。8 线程求解不承诺新初排、事件哈希及恢复计数与历史相同；构造语义复现与求解结果重建分开说明。历史数量仅作核对线索，不作为必须达成的成功率。

实施提示词：运行已验收脚本重建缺失输入，不改 s0/s1/s2 代码以追求历史计数。先检查阶段源 manifest/hash，按下文命令执行并登记新运行身份，及时报告总预算及失败。只写 ArtifactStore 产物和 `docs/agents/handoffs/research-continuation-rebuild.md`；若发现现有代码缺陷停止依赖阶段并给复现，不自行修订合同。

### 当前即可运行的命令

以下均在已隔离的仓库根执行，Python 路径按本机可用环境调整；路径变量取命令真实标准输出的末行，不使用历史目录名代填。Git 只读使用 `git -c safe.directory="$PWD" ...`。本次 temp 没有执行这些求解命令。

```powershell
$env:PYTHONPATH='src;.'
$researchPython = '.\.venv\Scripts\python.exe'
& $researchPython tools/verify_source.py
& $researchPython -m experiments.calibration.s0_build --config experiments/configs/calibration/s0_v1.yaml --dry-run
$s0Run = (& $researchPython -m experiments.calibration.s0_build --config experiments/configs/calibration/s0_v1.yaml | Select-Object -Last 1).Trim()
if ($LASTEXITCODE -ne 0) { throw 'S0 build failed' }
$s0CertifiedRun = (& $researchPython -m experiments.calibration.s0_certify --cases-run $s0Run | Select-Object -Last 1).Trim()
if ($LASTEXITCODE -ne 0) { throw 'S0 certification failed' }
& $researchPython -m experiments.calibration.s0_audit --cases-run $s0Run --certified-run $s0CertifiedRun
if ($LASTEXITCODE -ne 0) { throw 'S0 audit failed' }
$s1Run = (& $researchPython -m experiments.calibration.s1_build --s0-cases-run $s0Run --config experiments/configs/calibration/s1_v1.yaml | Select-Object -Last 1).Trim()
if ($LASTEXITCODE -ne 0) { throw 'S1 build failed' }
& $researchPython -m experiments.calibration.s1_audit --s0-cases-run $s0Run --coverage-run $s1Run
if ($LASTEXITCODE -ne 0) { throw 'S1 audit failed' }
$s2Run = (& $researchPython -m experiments.calibration.s2_build --s0-cases-run $s0Run --s1-coverage-run $s1Run --config experiments/configs/calibration/s2_v1.yaml | Select-Object -Last 1).Trim()
if ($LASTEXITCODE -ne 0) { throw 'S2 build failed' }
& $researchPython -m experiments.calibration.s2_audit --s0-cases-run $s0Run --s1-coverage-run $s1Run --coverage-run $s2Run
if ($LASTEXITCODE -ne 0) { throw 'S2 audit failed' }
```

每次 `build` 退出 0 仍须检查 manifest 和实际覆盖，不能把 partial 当覆盖通过。执行者可将命令拆开逐步监控，不要求使用阻塞式整段批处理。

## 包 C：扩展注册与覆盖驱动

完整坐标为三规模 × 三负载 × 三紧度 × 种子 0–29 = 810。恢复 63 后剩 747，必须先冻结完整 registry，再运行。扩展不松绑原 S0/S1/S2 的校验，新增版本化入口与审计，保持旧命令/旧归档可读。

建议新模块在 `experiments/calibration/` 下按职责组织：`matrix_config.py`、`matrix_build.py`、`matrix_records.py`、`matrix_audit.py`、`matrix_report.py`；必要纯 helper 亦限制为 `matrix_*.py`。配置限 `experiments/configs/calibration/matrix_*.yaml`，测试限 `tests/experiments/calibration/test_matrix_*.py`。若复用构造器需抽出参数化内核，可最小修改 `s0_construct.py`/`s1_cells.py`/`s2_cells.py`，旧 public API 与旧校验器保持原样，必须提供旧三种子语义差分。不得用 `model_construct` 或未验证 `model_copy` 绕过原冻结配置校验。

扩展入口预先指定 family、完整坐标、批次、10 秒/8 线程、16 次偏移、六容量、50,000 候选、容差 ±1 个百分点。新种子从相同原生成器取得原日历/人员/准备数据，用 S0 R3 相同规则造 60%/0.25 供体，再按同样 S1 规则造 80/95%/0.25，最后依参考计划派生 0.50/0.75。每步冻结输入再认证。不得用方法结果选择新 seed、换供体、改兼容关系或调整容量使成功率提高。

95% 新紧度包括两类：供体有实例/参考时只替换截止期并重新认证；供体因占用下界已证初排不足时，保留源条件和可继承的容量证明，派生行标明未构造/不适用，不捏造实例。仅改截止期不会使总容量不足消失；但不能将“未找到备用”升级为不可恢复。所有条件证明逐格核对前提并链接证据。

按以下固定批次完成 747，不把内部资源诊断格算主坐标：

| 阶段 | 范围 | 新坐标数 | 目的 |
| --- | --- | ---: | --- |
| C0 | 旧种子 0–2，95%，紧度 0.50/0.75，三规模 | 18 | 验证高负载派生、继承证明和缺口链 |
| C1 | 新种子 3，全部负载/紧度/规模 | 27 | 新种子端到端与运行成本首测 |
| C2 | 新种子 4–5，全部负载/紧度/规模 | 54 | 检查种子差异与高负载分层成本 |
| C3 | 新种子 6–29，全部负载/紧度/规模 | 648 | 按规模及连续三个种子分片完成剩余覆盖 |
| 合计 | 不与重建 63 重叠 | 747 | 总计 810/2430 占位登记 |

C0/C1/C2 后各做只读审计和成本更新再进入下一批。建议每运行分片总墙钟封顶 180 分钟，预算对构造、认证、事件搜索共享，开始前冻结；截止时标记未完成项并保存完整 registry。恢复以新 manifest 引用前次不可变输出，不覆盖 completed/failed，不重算已经冻结的可用初排来挑更好事件。最终未完成也必须保留为覆盖缺口，不能缺行。

提供待实现 CLI 契约（当前不存在，必须 G2 先实现并 `--help` 验证后才能执行）：`python -m experiments.calibration.matrix_build --config <matrix yaml> --sources <已审计源索引> --dry-run`；实际运行去掉 `--dry-run`。配置冻结 batch 坐标及预算，不以临时命令行任意增删种子。审计为 `python -m experiments.calibration.matrix_audit --coverage-run <新运行>`。root G1 可调整具体模块名，但必须同步提示词与执行记录，不能宣称上述已可用。

实施提示词：实现与运行 C0–C3 分批覆盖，严格复用本计划受控构造公式与原参数，不扩展生产语义。测试覆盖注册集合/重复漏项、供体不可用、95% 证明前提、无解与未知区分、预算中断、哈希篡改、确定性构造、参考/恢复见证负例、方法输入不含见证。C0/C1 真实结果交接后继续 C2/C3；预算达到即封存而非偷偷延时。只写本节白名单和 `docs/agents/handoffs/research-continuation-matrix.md`，不要更改历史配置来适应新矩阵。

## 包 D：覆盖与成本门禁、正式三次离线对照

先交付 810 格/2430 行账本，逐格有状态和来源；统计初排有效、实际事件、独立恢复见证、条件证明、局部窗口证明、未决、预算未执行。对 95% 单列全部负载容差、占用下界、严重度兼容上界、证书前提及新种子覆盖。覆盖不足如实保留；工程验收通过不等于所有场景可恢复。

成本记录分开：构造、首次初排认证、候选枚举、恢复验证、审计、方法每次运行、报告/绘图。记录墙钟、CPU/线程、峰值内存、候选扫描量、计划校验次数、实际求解调用数与失败/预算耗尽。按规模×负载×紧度分层给均值、P95、最大值和样本量，样本不足的 P95 标描述性。用分层实测外推剩余输入；不得直接把历史 11 分钟、单机并发线程数或一行方法等同一次求解作保证。

设实际可运行 E1 初排输入数为 I，具独立恢复见证的 E2 事件数为 R，则离线正式三次的计划尝试行数为 `6I + 9R`。完整理论上界 I=810、R=2430 为 26,730 行；乘 10 秒得到 74.25 小时仅为名义方法预算加和，不是墙钟上界或全部构造成本。E3–E5 不自动混入该估算和本轮运行；其物理输入、滚动及参数轴另有原工作包。

正式扩展入口新增 `matrix_inputs.py`、`matrix_methods.py` 与相应审计，独占 `experiments/calibration/matrix_*.py` 的相关模块，由 C 作者停写/接口冻结后再实施。复用 `expand_repeats` 与现有报告统计；不改 `method_run.py` 让旧54格单次结果含混地变成三次。任何需要修改公共报告模块的变更由 root 单写集成，避免同文件并行。

正式方法先从冻结输入取得三次完整重复，不对每次重新生成基准或事件。E1 CP-SAT 必须实际执行三次；认证初排单列，不计重复结果。E2 固定首次认证基准、事件和时钟，同一重复内 B2/B3/M 配对。失败、超时、异常、缺计划或校验失败均保留；停止时剩余每个重复标 pending。严禁三次取最好、缺失重复填零或把重复当独立输入扩充样本量。

在全部输入冻结及预算评估后，先固定 seed3 的三规模/三负载/三紧度可用输入做正式三次首片（它是正式矩阵一部分，不是重新挑成功样本），按实测预算继续每片固定规模和连续种子。费用为零且在用户授权离线范围内，无需另问审批；若需要变更研究条件、增加时限或外部费用，则仅暂停受影响部分交 root。

实施提示词：只消费通过审计的版本化输入索引，生成实际三次尝试、完整失败分母和分层方差。校准覆盖尚未冻结时先实现与测试入口，不能预跑全部对照。严格区分诊断中的 CP-SAT 复用和正式重新求解，验证方法端无 witness/alternate 泄漏。交接 `docs/agents/handoffs/research-continuation-methods.md`，附输入身份、预算评估、批次命令、尝试行与内部调用计数。

## 包 E：P9 旧对话代码恢复与恢复见证审查

当前只读搜索未发现 P9 工作包/交接，不能凭前端仿真入口或本次视觉样例声称 P9 已实现。该包是恢复和核查，不是新建 P9 业务。

root 从本地已有聊天导出、会话日志、旧工作树、备份与 Git 对象按 P9/仿真等线索定位来源，不发外部请求、不向其他人发消息。只有可信本地来源时恢复候选文件；先保存路径、原始字节哈希、时间、原 commit/会话引用，映射原写入范围、旧 G1 和是否完成 G3。不得执行日志中的任意命令、恢复密钥或混入其他项目文件。没有来源则交付缺失清单与检索范围，标 BLOCKED/SOURCE_MISSING，不编写替代实现冒充恢复。

候选恢复放独立工作树或 ArtifactStore 管理的隔离候选目录；对照当前 P7 业务和 P9 原合同做差异审查，再由 root 决定集成，不能直接覆盖现有后端/前端。允许读写范围仅 root 指定的已验证 P9 源路径与 `docs/agents/handoffs/research-continuation-p9-recovery.md`；在源合同找到前不授权任意 `apps/**` 写入。所有原始会话敏感内容留本地忽略目录，仅脱敏必要证据进交接。

恢复见证单独做真实性与绑定审计：重新从可信原实例、实际基准、事件与当前时钟生成 post/context，核对父计划、free/frozen 与事实版本；调用独立校验器而非信任 JSON 的 passed；验证 hash、完整 registry、无重复/缺行以及见证不进入比较方法输入。无法重建上下文时明确不能认证，不允许补空快照、改 parent 来掩盖来源断裂。仅在与既有认可构造语义一致且完整验证的情况下建立派生见证，保存原件和派生过程，不覆盖旧证据。

恢复实施提示词：只定位和恢复有来源的 P9 旧工作，记录来源证据和原验收边界，不重新实现功能。校准恢复见证的检查不使用旧对话声称作证据，逐份从归档重建校验。不得调用外部服务或改生产业务。若查无代码/合同，报告缺口而不是制造代码。

## 独立 G3 审查提示词与验收

```text
你是研究续作独立审查者，只读实现与运行，只写 docs/agents/handoffs/research-continuation-review.md。按本计划与 root G1 审核，不依赖作者口头成功率。

1. 检查 constructive_v1 与 controlled_overlay_v1 来源、截止公式、分母及目录完全区分；前端旧改动未被覆盖，已验收旧命令/校验未被松绑。
2. 63=9+18+36，剩747=18+27+54+648；完整810坐标/2430事件占位无缺失重复，S0额外27诊断格不混入。所有本机新跑均标重建，不能填历史run ID。
3. 独立复算容量、处理与准备占用、截止整数公式、严重度边界、95%条件证明逐台前提；对新种子重新验证，不能外推旧九格证明。无实例的派生坐标保留上游失败及证据，不假造plan。
4. 逐份审计已接受基准/事件/见证及parent/context，拒绝篡改、漏项和错误哈希；未知、无见证、已枚举窗口证书及全类条件证书不能混同。小反例与独立算术校验不能只重复实现。
5. 核对预登记预算、真实耗时、扫描上限、跨阶段期限及中断续作。检查 completed 未被覆盖，pending 没被丢弃；同时给工程验收与数据覆盖结论。
6. 正式三次输入冻结、同重复方法种子一致、首次认证不充当重复、失败分母与方差分层正确；方法进程无构造/恢复见证读取路径。抽查报告能从原始尝试重新计算。
7. P9 恢复有原始来源和原合同，候选与当前工作隔离；无来源时如实缺失，不以本轮样例或新编代码冒充旧实现。没有外部请求、业务语义变更或新实验授权外动作。

运行与变更相匹配的定向检查，root最后执行统一检查。结论 ACCEPT/REWORK/ESCALATE，附严重度、文件/证据路径、复现命令、实际输出和未能核实项。不得修改源码、替作者修复、Git提交/推送或发布论文结果。
```

最终交付须有：旧包隔离交接、新重建来源清单、完整矩阵索引、逐格证据与缺口表、分层预算、正式输入导出和三次尝试记录（实际已执行部分）、P9 恢复/缺失报告、独立审查。每包状态按事实单独记录，未执行内容不记 PASS。root 独占进度、工作包、实际模型登记与 Git；temp 本轮只创建本文。
