# P8 S1 覆盖实现交接

实现 `s1_classify.py` 的纯事件重算：沿用 S0 候选顺序及严重度口径，按原日历开放槽计算损失，先过滤容量不足及与见证占用冲突的窗口，正式恢复校验绑定真实基准 parent。条件性证明与实际窗口或接受见证矛盾时抛错停线。无见证保留未决状态。

`s1_build.py` 先归档所有纯构造格，再对构造成功格各执行一次固定参数初排，生成 18 格结果、54 行及带哈希索引；不调用比较方法。覆盖运行由总设计师启动，运行身份和完整检查由其记录。

验证：设置 `PYTHONPATH=src;.` 后运行 `uv run --python 3.11 --group dev pytest -q tests/experiments/calibration/test_s1_classify.py tests/experiments/calibration/test_s1_cli.py`，3 passed；`ruff check` 对实现与分类测试通过。dry-run 输出 18 preregistered cells。具体实际覆盖结论以归档和独立审查为准。

真实运行 `artifacts/runs/experiment/p8-calibration-s1-coverage/20261201-023427_40b7f50_build` 状态 completed，索引 18 格、54 行。80 档 24 ACCEPTED、2 局部容量不足、1 无见证；95 档 4 ACCEPTED、2 局部容量不足、1 无见证、5 条件性严重度证明、15 初排不适用。未重复求解。运行后仅补类型标注并格式化，逻辑不变。`mypy --explicit-package-bases` 检查两个实现文件通过；scoped Ruff format 检查通过；上述 3 测试通过。独立审计和审查仍需确认。
