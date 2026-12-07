# P8 校准方法实施交接

实施角色 `/root/methods_run_impl`；按本轮派发模型 `gpt-6.2-sol/low/fork_turns=none`。本交接仅报告实施及运行，源和方法的独立审计、G3 验收由其他角色完成。

实现 `experiments/calibration/method_run.py`：读取导出输入及哈希，验证固定坐标，顺序复用 CP-SAT 原始尝试并执行 EDD/B2/B3/M；每次尝试保存输入、结果、独立校验、行和字节哈希，预算耗尽登记 pending。`method_report.py` 添加覆盖和按条件/方法对/指标的 eligible、attempted、valid、pairs、excluded，同时调用既有报告。两文件对应测试位于 `tests/experiments/calibration/`。

实际执行（退出码 0）：`$env:PYTHONPATH='src;.'; .\.venv\Scripts\python.exe -m experiments.calibration.method_run --inputs-run artifacts/runs/experiment/p8-calibration-method-inputs/20261207-020145_3c04da0_export`。输出 `artifacts/runs/experiment/p8-calibration-methods/20261207-020924_3c04da0_methods`，manifest completed，UTC 02:09:24–02:17:53，代码 HEAD `3c04da0955431fdd4922b9f548865ec412cb37b9`，dirty=true，600 个登记输出。类型注释和局部变量重命名在运行结束后补齐，无行为变动。

该运行登记 54 初排格、162 事件，49 个可读初排和 119 个认证事件。CSV/索引均 455 行：复用 CP-SAT 49、EDD 49、B2/B3/M 各 119；pending 0。归档行显示全部 valid；独立审计尚未完成，不据此宣称 G3 通过。覆盖中 5 个初排证书缺格、43 个事件未纳入均保留源状态；B1a/B1b/B1c 为 deferred_paid。配对补表 990 行，逐行 pairs 加 excluded 等于 eligible。此结果为校准小样本一次运行，不是正式 30 种子结果。

两次提前启动的运行均已中断并用 ArtifactStore `finish("failed")` 关闭，不作为有效结果或择优：`20261207-020406_3c04da0_methods` 发现 metadata 未传播而中断，保留 64 个文件；`20261207-020457_3c04da0_methods` 为先完成验证而中断，保留 54 个文件。

验证：`python -m pytest tests/experiments/calibration/test_method_run.py tests/experiments/calibration/test_method_report.py -q` 为 5 passed；`python -m mypy` 对两个实施模块和两个测试文件为 Success；`ruff check` 对相同文件通过。测试覆盖哈希篡改、CP UNKNOWN 复用、异常保留、metadata、无原结果时 EDD、条件分组及配对缺失；尚需独立审核全面核对数据链、预算中断及所有计划。未提交或推送。
