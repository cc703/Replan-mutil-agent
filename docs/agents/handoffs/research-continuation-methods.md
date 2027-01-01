# 研究续作：正式方法输入与三次离线尝试交接

## 范围与状态

本包实现版本化冻结导出及方法入口；未执行真实研究分片，尚无可报告的真实输入数、尝试行数、开销或预算外推。尚需独立 G3 对来源与导出逐坐标复核及方法结果审计。不得依据工程测试声称研究覆盖通过。C0 是否可消费以独立来源审计最终结果为准。

- `matrix_inputs.py` 在提供扩展分片时通过 `audited_matrix_inputs` 共享一次完整四源审计，从捕获的相同内容重建 63 个旧坐标并独立复核各扩展分片。每个输入及三档事件都需具备真实来源状态。不同来源不可重叠，续作请只选最终版本。
- 经审计的构造实例即产生 E1 输入，即使首次认证未知或失败；初排不可构造/未执行保留缺口。E2 只使用认证成功的首次基准及独立恢复验证接受的实际事件。只保存方法所需 Case：实例、基准、事件、时钟和上下文；不保存构造/恢复见证及备用计划。首次认证结果不作为方法尝试。
- 冻结运行 manifest 的 `input_index_sha256` 绑定 `inputs/index.json`；index 的每个输入链接含字节哈希，列出所有来源 manifest 哈希。读取器核验索引、链接、全 registry、参数与资格。独立审计仍须从源归档重算每个 Case 和事件上下文，不能只核对这些自报哈希。
- `matrix_methods.py` 使用 `expand_repeats`，相同物理输入固定三次、每次种子 `(case.seed + repeat) % 2**31`，E1 CP-SAT 实际各跑一次；E2 固定首次认证基准及已冻结事件。每行含 Case、MethodResult、独立验证与度量。方法失败及异常保留；validation 失败须读取 `row.valid`，不能仅凭 `result.status` 判断成功。整个 810 初排和 2430 事件登记中任一行仍为 PENDING 时拒绝正式冻结和方法运行（含续作），不只检查选定分片；实际预算耗尽、不可构造或未知等经审计状态仍可如实保留。
- 完整尝试预计为 `6I + 9R`，其中 I 是审计后可用的构造实例数（含初排认证未知/失败），R 是认证基准且具有独立恢复见证的实际事件数。只有实际运行后才能填写数量。

## 入口与产物

```powershell
$env:PYTHONPATH='src;.'
$py = '.\.venv\Scripts\python.exe'
& $py -m experiments.calibration.matrix_inputs --sources <已审计源索引.yaml> --coverage-run <最终分片路径> [--coverage-run <其他最终分片路径> ...]
& $py -m experiments.calibration.matrix_methods --inputs-run <上一条输出的冻结运行路径> --config experiments/configs/calibration/matrix_methods_seed3.yaml
```

方括号表示可重复选项而非 PowerShell 字面参数；调用前必须独立审计来源并完成覆盖及成本门禁。seed 3 配置固定三规模；后续固定每个规模的种子 [0,1,2]、[4,5] 和 [6,7,8] 至 [27,28,29] 的连续三种子片；配置已逐片提供。禁止单规模 seed 3 或 [3,4,5]，避免与首片重复。原次数、方法、10 秒/8 线程与 180 分钟不得改动。输入和方法运行均经 ArtifactStore 写入，manifest 记录真实代码/dirty 状态。

冻结 index schema_version=1：`sources` 为 run/manifest_sha256；`cells` 保留坐标、`initial_status`、`initial` 链接及三档 `events.{level}.status/input`。方法 `methods/index.json` 包含 `rows` 和逐项 `pending`，尝试文件 `methods/rows/<case_id>-r<repeat>-<method>.json`；每完成一项更新 checkpoint。索引行含 `source_case_id`、`case_id`、`repeat`、`method`、`status`、路径、哈希、input/event 哈希与 `cost`。

`cost.wall_seconds`、`cpu_seconds` 为单次方法函数执行测量，`solver_calls` 为对实际 OR-Tools `CpSolver.solve` 的调用计数，`configured_workers` 是配置值而非实际线程占用。`sampled_peak_working_set_bytes` 是 Windows 下每 20ms 采样的整个进程工作集最大值，含进程基线、原生内存；是采样下界而非瞬时真实峰值。非 Windows 或读取失败为 null。指标不包含输出持久化与独立度量耗时，也不替代构造、认证、审计及报告成本。采样线程存在少量测量扰动。

分片期限是运行前剩余至少 10 秒的准入检查，已开始的调用不会强制中断，10 秒不是方法墙钟或分片墙钟的硬保证。进程异常时已 checkpoint 的索引保留未完成尝试，但强制杀进程可留下 running manifest；不可将其当 completed。独立审计应核实每个预算、调用、失败和完整配对分母，另行分析输入间与输入内方差。此包未实现统计报告。

## 验证

在仓库根目录执行：

```powershell
$env:PYTHONPATH='src;.'
.\.venv\Scripts\python.exe -m pytest tests/experiments/calibration/test_matrix_inputs.py tests/experiments/calibration/test_matrix_methods.py --basetemp=artifacts/tmp/methods-20261230h -o cache_dir=artifacts/tmp/methods-cache -q
.\.venv\Scripts\ruff.exe check experiments/calibration/matrix_inputs.py experiments/calibration/matrix_methods.py tests/experiments/calibration/test_matrix_inputs.py tests/experiments/calibration/test_matrix_methods.py
.\.venv\Scripts\python.exe -m experiments.calibration.matrix_inputs --help
.\.venv\Scripts\python.exe -m experiments.calibration.matrix_methods --help
```

结果：7 passed；ruff All checks passed；两个 help 成功。测试包括认证 UNKNOWN 的 E1 分母、三次实际微型 CP-SAT 调用、固定 E2 基准及重复配对、hash 篡改、异常分母和预算 pending；实际源档及正式分片未在本包运行。未修改旧方法、求解器、验证器及协议，未执行 Git 写或联网。


## G2 续作与分片收口

seed 3 三规模首片及其后每个规模的 [0,1,2]、[4,5]、[6,7,8]…[27,28,29] 配置均已提供；测试核实每个规模×种子组合恰好一次。

```powershell
& $py -m experiments.calibration.matrix_methods --inputs-run <原冻结输入运行> --config <原分片配置> --resume-run <partial方法运行>
```

续作只接受 partial，重新核验旧配置、冻结输入 manifest/index 哈希、完整尝试集合、每条旧结果哈希、Case、度量和独立验证；新 manifest 绑定旧 manifest 和 index 的哈希，旧行在新运行中原路径原字节继承，仅执行旧 pending，不覆盖旧运行。failed/running 不得续作，需独立审查恢复或重新决策。审计应递归核验每个祖先及其来源；新 run 绑定的旧 index 哈希不能代替对旧归档真实性的独立审计。进程中断若未能完成 partial 归档则保持 failed/running，不能把它冒充 partial。

G2 复核：`ruff format` 四个 Python 文件；`ruff check` 通过；`mypy --explicit-package-bases --follow-imports=silent` 对两个模块及两个测试通过；定向 pytest 使用 `--basetemp=artifacts/tmp/methods-resume-d -o cache_dir=artifacts/tmp/methods-cache`，9 passed。包括 90 个规模/种子恰好一次及 partial 续作只执行 pending，未执行真实分片。


## D 工程返工：完整矩阵准入

正式 `matrix_inputs.export` 要求审计来源恰好覆盖全部 810 坐标，并且每个坐标及三个事件状态均已获得审核且非 PENDING；拒绝缺项、重叠和额外坐标。正式 `matrix_methods.jobs_for` 在筛选分片前再次逐项检查 810/2430 的非 PENDING，包括没有初排实例的事件；续作也通过相同门禁。此检查不将已审计的预算耗尽、不可构造、证书或未知状态改成成功，也不代替独立来源审计和预算门禁。诊断覆盖及方法审计/报告接口未修改。旧的不完整冻结档不可用于正式方法，但诊断仍可用于查找缺口。

定向验证：`PYTHONPATH=src;.`，`.venv/Scripts/python.exe -m pytest tests/experiments/calibration/test_matrix_inputs.py tests/experiments/calibration/test_matrix_methods.py tests/experiments/calibration/test_matrix_method_audit.py tests/experiments/calibration/test_matrix_method_report.py --basetemp=artifacts/tmp/close-methods-20261230l -o cache_dir=artifacts/tmp/close-methods-cache -q`：20 passed。包含遗漏末格、非选中分片初排或事件 PENDING、初次运行及续作拒绝、不同 Python hash seed 进程的固定输入哈希一致、31 个配置对 90 个规模/种子恰好一次、partial 续作只运行 pending。四个修改的 Python 文件 `ruff check`、`ruff format` 通过；同四文件 `mypy --explicit-package-bases --follow-imports=silent` 通过。这些是受控测试而非真实矩阵覆盖证明；未运行真实研究分片，实际预算评估由主控另行完成。
