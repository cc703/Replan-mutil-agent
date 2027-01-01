# 正式方法结果独立审计与报告交接

## 状态和边界

实现 `matrix_method_audit.py` 和 `matrix_method_report.py`，未运行真实来源档或正式实验。不能据微型测试宣称研究覆盖、成功率或预算已验收。运行前仍须由主控完成覆盖、成本门禁；真实分片完成后须独立 G3。只对提供的分片统计，不以缺失分片填零。

源审计调用四个重建归档及每个扩展片的既有独立审计，再按 810 注册逐格重建初排 Case 与事件 Case、上下文和时钟，比对冻结文件及哈希、来源 manifest。每个方法分片重建三次合法任务集合，验证 rows+pending 无重漏、来源及 Case/seed/status/hash/成本、重新独立校验计划并重算全部指标；跨分片拒绝重复。partial 续作递归校验前片及其 manifest/index hash、原配置、完整分母和已完成行，必须只汇总最终续作片。failed 只能在有完整注册索引时审计，不可作为续作来源；running 无终态 outputs，不能认证。哈希是完整性绑定而非签名，无法证明一个受控环境外被同时重写的所有文件真实性；计时/调用计数为执行者采样，复核不能独立证明其历史真实性。

报告列出全部坐标/事件状态、I/R 和 `6I+9R`，已尝试、分片内 pending 及未提供分片；每方法状态及校验失败，成对完整有效与排除数；配对差异的输入间与输入内样本方差，以及规模×负载×紧度×实验×方法的有效方案质量和方法成本分层。各层成本报样本数、均值、描述性 P95、最大值。方法质量按每个通过结果统计，配对质量仅同输入同重复且双方 status=ok 且独立校验通过。方差为输入均值间样本方差和输入内样本方差均值，前者未剔除重复噪声；样本不足给 null。方法成本不包含构造、认证、审计、落盘和报告，不可用来冒充全流程预算；内存是整个进程采样下界。覆盖状态与无输入原因需结合原覆盖报告读取，不应把未构造事件计入实际事件恢复率。

## 调用

```powershell
$env:PYTHONPATH='src;.'
$py = '.\.venv\Scripts\python.exe'
& $py -m experiments.calibration.matrix_method_audit --root artifacts --inputs-run <冻结运行> --methods-run <最终分片> --methods-run <另一最终分片>
& $py -m experiments.calibration.matrix_method_report --root artifacts --inputs-run <冻结运行> --methods-run <最终分片> --methods-run <另一最终分片>
```

`--methods-run` 可重复或不指定，输出 JSON；源审计耗时按实际记录。运行快照及报告应经 ArtifactStore 归档，不能把 stdout 当正式完成证据。审计程序本身目前未采集独立审计墙钟、CPU、内存或生成报告成本，也未提供构造阶段分层或剩余规模外推；需主控结合其他包的实测完成整体成本门禁，不得估造。方法执行时真实无法观测的线程占用/瞬时峰值保持未知。

## 定向验证

`PYTHONPATH=src;.`，`.venv/Scripts/python.exe -m pytest tests/experiments/calibration/test_matrix_method_audit.py tests/experiments/calibration/test_matrix_method_report.py --basetemp=artifacts/tmp/methodaudit-20261230e -o cache_dir=artifacts/tmp/methodaudit-cache -q`：5 passed。包括 810/809 登记、来源 manifest 篡改、行 hash 篡改、欠缺尝试和重复分片、重新测量、partial 一次完成五次 pending 后原样续作、配对及两层方差的微型样本；来源 810 测试用受控替身，并非真实归档重放。`ruff check` 四文件通过，两个 CLI `--help` 通过。未请求外部服务、未执行 Git 写操作。

## C/D 返工补记（2027-01-01）

本次仅调整分配的五个矩阵测试文件和 `matrix_method_audit.py`、`matrix_method_report.py`。矩阵构建/续作测试自行在 pytest 临时目录生成受控来源形状的索引、单元和结果，不再依赖 `artifacts/tmp/clean-p8`；替身不是历史归档，也不声称已审计原始研究来源。保留旧种子构造差分、预算与未知状态、续作冻结和独立链审计等断言。方法审计新增拒绝重复来源绑定以及认证初排缺实例的资格检查，添加相应负例；类型标注、空值收窄及格式修正不改变既有报告口径。

验证（`PYTHONPATH=src;.`，`.venv/Scripts/python.exe`）：五个分配测试文件运行 `pytest ... --basetemp=artifacts/tmp/audittypes-20270101a -o cache_dir=artifacts/tmp/audittypes-cache -q`，27 passed；随后新增的来源/资格负例用 `pytest tests/experiments/calibration/test_matrix_method_audit.py --basetemp=artifacts/tmp/audittypes-20270101b -o cache_dir=artifacts/tmp/audittypes-cache -q`，4 passed。七个分配源码与测试文件的 `ruff format`、`ruff check`、`mypy` 均通过。未执行真实来源归档、正式研究或联网操作；整体工程状态仍由主控汇总。
