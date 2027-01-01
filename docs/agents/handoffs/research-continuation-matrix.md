# 研究续作：矩阵构造交接

## 状态

C0–C3 注册、构造驱动初版和证据输出已实现；完整工程验收及独立审计尚未通过。本专项没有执行任何真实大批构造或正式方法对照；真实 C0 由主控独占启动。预算中断后的跨运行续作增量见文末；partial/failed 必须封存，禁止直接重跑以挑选结果。总墙钟包括构造、初排和事件；四源只读审计在创建运行之前单独发生，实际测试约三分钟，应计入整体成本。

## 输入与调用

`experiments/configs/calibration/matrix_sources.yaml` 明确登记本机 `artifacts/tmp/clean-p8/artifacts` 下 S0 构造、S0 认证、S1 和 S2 四个归档；启动时调用原审计核验。来源相对路径以仓库根为工作目录解析。每个新运行 manifest 的扁平 metadata 保存四源完整路径、manifest SHA-256 与 sources YAML SHA-256。任何归档替换须重新审计，不得沿用旧哈希。

```powershell
$env:PYTHONPATH='src;.'
.\.venv\Scripts\python.exe -m experiments.calibration.matrix_build --config experiments/configs/calibration/matrix_c0.yaml --sources experiments/configs/calibration/matrix_sources.yaml --dry-run
.\.venv\Scripts\python.exe -m experiments.calibration.matrix_build --config experiments/configs/calibration/matrix_c0.yaml --sources experiments/configs/calibration/matrix_sources.yaml
```

实际命令末行是新的 ArtifactStore 目录；先检查 manifest，不将 partial 当作完成。`matrix_c1.yaml`、`matrix_c2.yaml` 分别固定 seed 3、4–5；`matrix_c3_<scale>_<first-seed>.yaml` 固定一个规模及连续三个种子。C0/C1/C2 审计和成本更新通过前不得推进下一批。每次最大 180 分钟，实际固定 10 秒、8 线程、16 偏移、6 容量、50000 候选、±1 百分点。原先 S0/S1/S2 配置和代码未修改；参数由独立固定的新配置传入原纯构造器，不使用 `model_construct` 或绕过原配置校验的 `model_copy`。S2 身份硬锁旧 36 格，新驱动显式核对 13/4 供体公式及严格小于 horizon 的前提后调用原 deadline transform。

## 归档约定

`coverage/registry.json` 固定 810 格与每格 light/medium/heavy 三个占位，63 格链接四源对应原始 index 条目并提供真实状态，其余先为 PENDING。`coverage/index.json` 链接本片每个 cell/outcome 的路径和字节哈希，`coverage/rows.json` 含本片逐严重度行；它们是构造审计证据，含参考和恢复见证，绝不是方法输入。新种子 S0 供体保存在 `coverage/donors/` 并经 cell 的 source_link 和 manifest 登记。旧 seed 的 C0 source_link 指向 S1 95% 供体。无实例的容量证明保留 source_cell 和明确原因；UNKNOWN 与已证初排不可行分别保留。

每个 outcome 保留初排、事件、总 CPU/墙钟、初排墙钟、每事件墙钟和求解调用数；事件本身的 scanned 等计数按原函数输出。当前没有完整峰值内存或所有内部计划校验计数；这些不是零，不能作为已测值。续作增量见文末。完成和覆盖缺口应由独立审计重新核算，不根据本交接宣称研究覆盖通过。

## 实际验证

- `matrix_build --help` 成功；C0 `--dry-run` 实际完成四源审计，输出 `810 registered cells, 2430 event placeholders; C0 shard: 18 cells; four sources audited`。
- `.venv\Scripts\python.exe -m pytest tests/experiments/calibration/test_matrix_build_registry.py --basetemp artifacts/tmp/matrix-build-tests-20261230-0848 -o cache_dir=artifacts/tmp/matrix-build-cache`：6 passed。测试模拟 C0 的 UNKNOWN 与预算耗尽，不调用求解器；验证完整 registry/分片、旧 S/0 S0 和 S1 精确差分、95% 证明不造实例、截止变换，以及 partial 状态。全部旧三种子/三规模的语义差分仍需补测。
- 另对 seed 3 三规模运行纯构造烟测，三规模供体均 ACCEPTED；27 派生格中 M 95% 三格为已证初排不可行，其余 24 格 CONSTRUCTED。未认证求解、事件或对照，因此不能用作研究覆盖或运行结果。
- `ruff check` 针对本专项 Python 文件通过；尚未做全仓检查或独立审计。测试时发现并修复 ArtifactStore metadata 必须为标量。

## 主要未完成

分片间的完整 810 状态合并和可核验冻结索引、实际大批运行/成本估计、候选扫描与见证逐项复验、方法无见证泄漏导出均未完成；对应工作需在真实证据与独立审计完成后继续。候选生成原函数先物化全部候选再截断，可能使一次调用越过预算时刻；已按原规则保留，必须观察并报告实际超时。若无法满足合同，应保持 BLOCKED，不改写为通过。

## 2026-12-30 续作专项增量

新增可选 `--resume-run <同一 ArtifactStore 中的旧 partial 路径>`。续作前重新执行旧运行完整独立审计，严格要求同一配置字节和四源路径及 manifest 哈希；只接受具有完整索引的 partial，拒绝 completed、failed、缺失或篡改的证据。不能安全恢复没有完整索引的 failed；此类归档保留原样，须由主控判定处理方式。新建独立 manifest 和 180 分钟预算，复制已冻结构造、初排与所有非预算事件，只对预算耗尽项继续；旧档不改写。新 manifest 的 `resume_run_path`、`resume_manifest_sha256`、`resume_index_sha256` 与 `coverage/resume.json` 绑定旧 manifest、索引及逐格哈希；允许多级续作，由独立审计递归检查。新运行的 certification 总墙钟与 CPU 为本次工作；初排与事件分项保留/累加，跨运行成本须读取各代原始证据，不能把新一代汇总字段当全链成本。

调用示例（旧路径必须取真实归档，不能填历史占位）：

```powershell
.\.venv\Scripts\python.exe -m experiments.calibration.matrix_build --config experiments/configs/calibration/matrix_c0.yaml --sources experiments/configs/calibration/matrix_sources.yaml --resume-run <partial-run>
.\.venv\Scripts\python.exe -m experiments.calibration.matrix_audit --coverage-run <new-run>
```

验证：`test_matrix_build_resume.py` 与原 `test_matrix_build_registry.py` 定向测试 16 passed（45.81 秒）；包含全部三规模 × 旧种子 0–2 的 S0 R3 及 S1 80/95 构造差分、冻结初排和非预算事件、旧证据篡改、拒绝 completed。另两项测试 2 passed（54.54 秒）：拒绝非整数坐标，以及两代预算耗尽 partial 经实际矩阵审计和递归续作链；该测试用真实来源索引但替代重复四源审计，未执行求解。`ruff check` 和三项构造源码 mypy（`--follow-imports=silent`）通过，CLI `--help` 已显示续作参数。以上均为测试证据，不代表正式覆盖；实际 C0 由主控独立运行。本专项未执行真实大批次。
