# P8 S1 纯构造交接

实施角色：`/root/s1_construct`，实际模型由派发记录为 gpt-6.1-terra/high/fork_turns=none；来源为 `p8-calibration-s1-dispatch.v001.md` 的 A 和 G1 工程细化。

- `s1_bounds.py`：精确分数闭区间、受控假设检查、按设备的各级必要条件与初排占用证明。
- `s1_capacity.py`：先过滤已证明不足的容量，取最近六个，再按重度备用上界优先。
- `s1_cells.py`：纯构造、热点参考尾缀、日历叠加、双见证校验及失败记录；不调用求解器或 IO。
- 两个测试文件覆盖闭区间、微型窗口损失枚举、过滤顺序、真实构造函数的输入不变性和初排证明。

验证：`python tools/verify_source.py` 三份原文全部 PASS；`$env:PYTHONPATH='src;.'; .venv/Scripts/python.exe -m pytest tests/experiments/calibration/test_s1_bounds.py tests/experiments/calibration/test_s1_capacity.py -q` 得到 5 passed。对显式 S0 档案的九个 R3 供体运行 18 格只读构造：80% 九格成功，95% 四格成功、五格占用证明不可初排。此结果不代表 CP-SAT 初排或事件恢复成功。实际求解、完整审计和独立 G3 由其他角色执行。
