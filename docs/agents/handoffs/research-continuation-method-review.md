# 研究续作包 D 独立工程审查

结论：**REWORK**。本次只审工程门禁，未运行真实研究、正式冻结或重放大归档；不能据此评价覆盖、真实性、预算或研究结果。以下缺陷不表示已发生违规正式运行。

## 阻断项

1. **高：独立方法审计接受未完成的全局冻结。** `experiments/calibration/matrix_method_audit.py:86` 只拒绝来源多余坐标，没有要求来源覆盖完整注册集合；第 96–97 行把缺失坐标视为 PENDING。`audit_shard` 第 232–237 行仅检查选中分片的初排状态，不检查全局事件 PENDING。报告入口调用该审计，因而旧的不完整冻结可以通过输入审计并产生报告；若所选坐标已完备，非选中缺口也不会被分片审计拦截。当前正式导出和方法执行的全局拦截有效，故此缺陷不等同于当前入口能直接启动不完整研究，但独立审计不能保证同一正式准入条件。可复现：`tests/experiments/calibration/test_matrix_method_audit.py:107` 的受控测试把来源替身设为空、810 格及全部事件设为 PENDING，并在第 165–166 行断言 `audit_inputs` 成功；本次该测试通过。建议正式审计要求来源恰好完整且全部 810/2430 状态非 PENDING，保留单独明确标记的诊断模式，并加非选中事件和初排缺口负例。

**运行规程：** seed 3 首片及预算复核由 root 负责。`parse_config` 验证合法分片形状，未强制分片间执行顺序；例如 L [27,28,29] 配置可独立通过解析。计划未要求额外前序分片文件凭证或分片间严格全序，不作为代码缺陷，但正式运行时须按既定规程记录和核验。

## 已核实的工程行为

- `matrix_inputs.export` 要求已审计来源坐标集合等于完整 registry、无重叠、所有初排和三个事件均非 PENDING；`jobs_for` 在分片筛选前再次遍历全局状态。定向测试覆盖非选中格及事件缺口、初次与续作拒绝。已审计的失败和未知状态不被改写为成功。
- 来源路径限制在 ArtifactStore 及声明的来源树，显式拒绝重复绑定；四个重建来源经 `matrix_records.load_sources` 的审计函数，扩展来源经 `audit_many`。冻结索引绑定来源 manifest 与每个载荷哈希。哈希是完整性关联而非真实性签名；真实归档本次未核验。
- 导出以独立审计返回的实例、认证基准、事件及重建上下文构造 Case；不将 witness/alternate 字段写进方法输入。对应定向测试检查序列化内容及 E2 固定基准；没有对全部真实来源做动态文件读取跟踪，不能将此结论扩展为真实数据已冻结通过。
- `expand_repeats` 深复制固定输入，种子按 `(case.seed + repeat) % 2**31`；E1 CP-SAT 不复用认证计划。隔离微型测试确有三次真实求解调用，每次计数为 1；这不是研究求解。E2 同重复生成 B2/B3/M 尝试。失败、异常、校验失败和未执行项按行保留。
- 续作仅接受 partial，重新检查配置、输入绑定及旧行，集合去重且完整；按原 `jobs_for` 序列过滤已完成行，仅执行 pending，旧行字节哈希检查，独立审计递归检查祖先。测试含跨进程集合序列化顺序变化；该结论不涵盖异常强杀后 running/failed 的恢复。
- 审计重算 Case、结果度量和独立校验，拒绝尝试重漏和跨片重叠；报告只把相同 Case 与 repeat 且双方状态 ok、独立校验有效者纳入配对，分别计排除、输入间与输入内方差。方法成本不包含审计、构造等成本，不能替代预算门禁。上述全局准入缺陷须先处理。

## 验证与限制

Windows PowerShell，仓库根目录，`PYTHONPATH=src;.`、`PYTHONUTF8=1`：

```powershell
.\.venv\Scripts\python.exe -m pytest tests/experiments/calibration/test_matrix_inputs.py tests/experiments/calibration/test_matrix_methods.py tests/experiments/calibration/test_matrix_method_audit.py tests/experiments/calibration/test_matrix_method_report.py --basetemp=artifacts/tmp/methodgate-pytest -o cache_dir=artifacts/tmp/methodgate-cache -q
```

实际结果：`22 passed in 17.21s`。其中来源完整性测试使用受控替身。没有联网、Git 写入、正式冻结、真实研究求解或重放大归档；运行中的 C3 未触碰。当前研究来源完整性、实际成本及正式三次结果均未验证，必须在对应工作完成后另行审查。


## 返工复审

结论：**ACCEPT（仅已复核的 D 工程入口）**。保留上方原 REWORK 及发现记录作为历史；不表示真实研究覆盖、预算或正式三次运行已验收。

- 原全局缺口问题已修复：`matrix_method_audit._audit_inputs` 要求审计来源坐标集合恰为完整 registry，并逐格拒绝初排或事件 PENDING 以及缺失事件。受控负例覆盖缺坐标、初排 PENDING、事件 PENDING 和缺事件，未构造但已定状态仍保留。报告入口经 `audit()` 使用该检查。
- `audit()` 捕获冻结输入、各分片及续作祖先，在私有镜像上审查，退出时比较原件与镜像的字节和文件清单；受控测试覆盖三类原档变化、短暂原档变化时读取捕获字节、镜像变化。直接辅助函数 `audit_inputs()` 不经过方法档镜像；上述保证针对正式 `audit()` / 报告入口。
- 导出路径的 `audited_matrix_inputs` 通过 `_SourceSession` 审计并从同一捕获字节构造四源输入，扩展片在 `_coverage_view` 镜像内审计及读取，并于结束时核对绑定；`export` 前后核对源文件清单和内容。检查及测试限于受控输入，没有重放真实大归档；文件哈希和私有镜像不能证明外部来源真实性或历史耗时。
- seed 3 首片及预算是 root 既定操作规程，未增设分片间严格全序。真实 D 运行尚未启动，后续须对真实来源、覆盖、预算和结果另行核验。

复审命令（PowerShell，`PYTHONPATH=src;.`、`PYTHONUTF8=1`）：

```powershell
.\.venv\Scripts\python.exe -m pytest tests/experiments/calibration/test_matrix_inputs.py tests/experiments/calibration/test_matrix_method_audit.py tests/experiments/calibration/test_matrix_method_report.py tests/experiments/calibration/test_matrix_methods.py --basetemp=artifacts/tmp/methodgate-recheck -o cache_dir=artifacts/tmp/methodgate-recheck-cache -q
```

结果：`27 passed in 17.25s`。未联网、改源码或 Git、运行正式冻结、真实研究求解或重放大归档；未触碰 C3。
