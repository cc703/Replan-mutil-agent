# 研究续作矩阵独立 G3

结论：**REWORK**（包 C 工程验收及提速增量 B 的来源/批处理边界）。本次不评定未接入的 matrix_replay、D、P9 或 A；工程结论不等于数据覆盖结论。

## 阻断问题

1. **高：公开批审计和消费未绑定同一份内容。** `experiments/calibration/matrix_audit.py:397` 的 `audit_many` 调用 `load_sources` 后从活路径读取索引，传递 `(paths, indexes)`；`_sources` 在缓存命中时仅再核四个 manifest 哈希（同文件 21–48 行），不再校验 output 全部字节。`audited_inputs_many`（481 行）在审计后用 `_read_inputs` 再读活分片；`matrix_audit_inputs.py:20–28` 同样在审计后从活路径读四源和分片。若审计后输入及其关联索引发生变化，消费和审计并非同一字节，也没有最终清单复核；无法满足 B 明确的捕获内容、检查后变化即终止和审计/消费同一快照要求。此结论依据实际调用路径，并非声称现有归档已被篡改。
2. **高：新 batch 会话只绑定四源，审计仍读取活扩展片/祖先。** `matrix_batch.py:64–68` 将 session 传入 `_audit`；但 `matrix_audit.py:139–188, 330–385` 直接通过 `Run/read_evidence` 读取覆盖片和祖先，未捕获全清单或在调用结束复核其所有字节。`matrix_source_session.py:48–62` 在捕获前后检查活四源，但实际 `load_sources` 审计活文件而非捕获字节；两次检查之间替换并恢复的内容不能证明审计到捕获的字节。增量明确要求同一已审计快照、扩展片和祖先绑定，单纯前后比较不满足该保证。现有测试中的来源审计被 monkeypatch，无法证明真实四源快照审计。
3. **中：异常窗口的运行状态不能完全兑现失败保留。** `matrix_build.py:293–294` 内复核后即将 run 标为 completed/partial；`matrix_batch.py:62–68` 随后再次复核和审计，若此时失败则另建 failure run，原 run 已完成，不能据此认定其已审计或将它当覆盖通过。建议消费端只接受显式审计成功的绑定结果，并明确此窗口的状态处理；本项并不表示已经发生此故障。

修复后需覆盖真实四源的捕获字节审计和消费一致性，manifest 不变的 output 增删改、审计后与片间变化、祖先变更、返回对象污染等反例，并确认各公开入口及续作的共同会话。无需改写已完成归档。

## 已核对事实

- 独立调用 `registry()`：810 行、810 个唯一 ID、2430 事件占位；分组 `RECONSTRUCTED=63, C0=18, C1=27, C2=54, C3=648`。这是注册结构检查，不代表已执行覆盖。
- `matrix_events.py` 实际分支：60/25 用原 `s0_events.certify_event`，其余使用原 `s1_classify.replay_event`；`matrix_audit_evidence.py` 对接受事件重建 post 并独立 validate，预算前缀先 check_scanned。此次不声明所有见证已独立复验。
- `matrix_build.py` 以新 run 的 manifest started_at 加 180 分钟为期限，完成与 partial 不覆盖；`matrix_build_resume.py` 要求先审计 partial、配置相同并冻结非预算结果。旧单入口和续作仍读取活路径，不能据此满足增量 B 的快照要求。
- 日志 `artifacts/tmp/batch-20270101-161655.jsonl` 显示已有分片逐片 build/audited 和共享来源墙钟；它是当时的执行日志，不是本次独立重审的替代。C0–C2 及 C3 归档只读，其他批次继续运行，未重新求解或整片重放。
- 命令（PowerShell，`PYTHONPATH=src;.`、`PYTHONUTF8=1`、`PYTHONDONTWRITEBYTECODE=1`）：`.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp=artifacts/tmp/matrixgate-pytest tests/experiments/calibration/test_matrix_build_registry.py tests/experiments/calibration/test_matrix_source_session.py tests/experiments/calibration/test_matrix_batch.py`，10 passed，1 warning（pytest 配置的 cache_dir 因禁用 cacheprovider 未识别），25.72 秒。session/batch 测试主要使用替身，不能证明真实来源审计或完整性边界。

## 限制

未对全部已接受基准/事件/见证进行独立逐份审计，未做全片重放、全部新种子容量证明的独立算术、真实来源快照篡改试验、真实性能与求解次数复核，亦未核验全部 C3 终态或总覆盖。不能给数据覆盖、完整工程等价或性能通过。未改源码、归档或 Git；只写本交接文件。

## 复审记录（修复后）

针对上文第 1、2 项及 C3 续作绑定复审：改后 `matrix_source_session.py` 捕获四源并对只读镜像执行完整原审计，实际消费捕获字节；`matrix_audit.py` 将扩展片与递归祖先快照后在镜像内审计和消费，会话结束重新比较已绑定片。`audit_many`、物理输入组合入口、报告和 batch 的所查调用路径均已接入。`artifacts/tmp/verify-bound.py` 与 `verify-bound.log` 记录真实四源加 C0/C1、108 个唯一输入（81 certified、18 初排已证不足、9 未构造，193 个事件），实测 175.75 秒；这是该次运行证据，不是本复审重跑或全覆盖认证。

复审期间发现 C3 单片续作发布前仅 verify 四源而不检查已绑定祖先。独立小探针显示：绑定对象变更后 `verify()` 正常返回而 `finish()` 抛 `coverage archive changed between reads`。主控随后修复 `matrix_build.py`：C3 续作发布前调用 `session.finish()`，dry-run 返回前也调用。独立 mock 续作 dry-run 经 `_build` 检查输出 `C3 resume dry-run: changed ancestor rejected`；发布分支已读代码确认调用顺序，未另做耗时完整续作。此具体阻断已关闭。探针只操作 `artifacts/tmp/matrixgate-resume-check`，不改真实归档。

原第 3 项仍是使用边界：分片构造 manifest 在后续批审计前已终态；batch 后续失败会产生独立 failed run，必须依据完整 batch 的成功返回及后续独立审计判断，不能仅凭构造 completed 或中途 audited 日志宣布批次通过。此复审不改写原 REWORK 历史；就本次修复后的来源与批量绑定所审查路径，未再发现可证实阻断。此结论不覆盖运行中的旧代码进程、完整 810、D、性能或全量见证审计，亦未模拟所有并发修改及真实续作故障。

## 未接入重放探针的同步审查

结论：**可作为未接入的工程探针同步**，不构成提速接入 G3、完整等价或性能验收。`rg -n 'matrix_replay' experiments src tests -g '*.py'` 仅命中该探针测试；生产、批构造与审计代码无导入。源码本身无文件/网络 I/O 或持久化，未见密钥或实际实例泄漏；重放输出可含见证，不能当作 witness-free 方法输入。源码 docstring 中“same inputs and result”应视为待证明目标，不能作全域等价声明。

定向命令：设置 `PYTHONPATH=src;.`、`PYTHONUTF8=1`、`PYTHONDONTWRITEBYTECODE=1`，执行 `.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp=artifacts/tmp/probe-gate-pytest tests/experiments/calibration/test_matrix_replay.py`，8 passed、1 条关闭缓存插件导致的 cache_dir 配置警告。仅小型合成样例，包含超期证明、授权回退、变化任务和异常；未执行真实 L t75、C0–C2 全事件差分、全部预算边界或性能测量。未来接入前仍须按效率计划完整独立 G3，不得以本次同步审查替代。
