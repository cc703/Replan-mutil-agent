# P8-CAL-EXT 资源诊断交接

基线 6ee89a6；按 v001 实现，不提交或推送。

- `occupancy.py`：`processing_work` 为 Σduration×demand；`open_device_capacity` 对阻塞窗求并集后计算容量；另提供 `plan_device_occupancy`、`minimum_device_occupancy`、`open_intervals` 与 `setup_slots`。重复 setup 取最大值，符合 `validation/resources.py::setup_rules`。
- `flow.py`：`resource_certificates` 返回设备/人员集合的必要容量证书，包括资源、任务、required、available。设备过滤 demand，人员过滤技能；使用确定性残余网络最大流得到完整容量放松与 Hall 证书，每种资源至多返回一项；未找到证书并非可行证明。
- `propagation.py`：`earliest_completion` 放松资源竞争，按 release、最小 lag、设备连续开放区间、setup、所有截止计算（无授权上下文）；无开放区间或截止冲突可证明不可行；循环报告 unknown。两类诊断拒绝非全 PENDING 或 now 非零实例。人员和 lag_max 没用于传播，因而结果保守。
- 测试覆盖重叠窗、重复 setup、资源缺失、截止、环、小实例穷举可行排程、逐槽最早完成、20 设备真子集反例和 512 个小实例的独立 Hall 子集枚举。独立 G3 应扩大人员与复杂约束反例覆盖。

实际命令（Windows 现有 .venv）：

` .venv/Scripts/python.exe -m pytest tests/experiments/calibration/test_occupancy.py tests/experiments/calibration/test_flow.py tests/experiments/calibration/test_propagation.py -q` → 9 passed。

` .venv/Scripts/ruff.exe check experiments/calibration/occupancy.py experiments/calibration/flow.py experiments/calibration/propagation.py tests/experiments/calibration/test_occupancy.py tests/experiments/calibration/test_flow.py tests/experiments/calibration/test_propagation.py` → All checks passed。

` .venv/Scripts/mypy.exe experiments/calibration/occupancy.py experiments/calibration/flow.py experiments/calibration/propagation.py` → Success: no issues found in 3 source files。执行过 Ruff format。
