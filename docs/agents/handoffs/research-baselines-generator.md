# 研究基准历史生成器交接

日期：2026-12-30。按 root 指派续做已有未提交的 v001 A 生成/事件专项；这些模块是独立可选历史路径，不取代 ADR 0008 及现行校准研究。未更改生成族参数、正式协议、生产求解器或独立校验器；未改 B 文件或 experiments/calibration。未提交、推送或联网。

## 文件与行为

- `experiments/feasible.py`：仅增加类型标注、重命名局部变量以修复 mypy，格式化；原生成算法和参数不变。
- `experiments/feasible_contracts.py`、`experiments/feasible_events.py`：格式化并补充事件 metadata 类型标注；选择逻辑不变。
- `tests/experiments/test_feasible_baseline.py`：在已有可重复性和三种规模验证之上，增加日历、人员、硬截止、先后及准备时间负例；独立以设备日历区间并集合算利用率；检查输入不变和失败上限的完整拒绝链。
- `tests/experiments/test_feasible_events.py`：增加 10%、30% 和准备区接触边界；重复选择一致、输入不变，三个强度序列全部故障均通过真实模拟器记录为注入事件。
- `experiments/feasible_build.py` 未创建，现有实现无需此 helper。

## 实际验证

- `.venv\Scripts\python.exe tools/verify_source.py`：全部设计原文的字节、行数、SHA-256、编码、换行和分批检查通过。
- `.venv\Scripts\python.exe -m pytest tests/experiments/test_feasible_baseline.py tests/experiments/test_feasible_events.py --basetemp=artifacts/tmp/legacy-producer-004 -o cache_dir=artifacts/tmp/legacy-producer-cache`：16 passed，0.94 秒。
- `.venv\Scripts\python.exe -m ruff check experiments/feasible.py experiments/feasible_contracts.py experiments/feasible_events.py tests/experiments/test_feasible_baseline.py tests/experiments/test_feasible_events.py`：通过。
- 同一五文件的 `ruff format --check`：通过；三个源码文件的 `mypy`：通过。
- 已通知 B 生成接口稳定、可启动 810 审计；本专项未重复全量构造，不声称正式覆盖、810 独立复现、12 案例接入 smoke 或完整工程检查已通过。其实际产物和结果由 B 交接。

## 限制与待审

- 这是先前未提交的构造族，设备/任务 demand 为 1，关键设备集中、工期调整、尾部日历校准和确定性短故障限制外推；不得视为自然样本。技能只有 operate，所有同类型设备兼容，人员按设备固定；未补充新随机分布以免改变旧族。
- 事件短窗固定 2 个 5 分钟槽。正式默认 10 分钟对齐可用；`alignment_minutes=5` 等自定义设置不保证事件边界同 10 分钟网格对齐，粗网格必须由接入方检查，不可重选事件。事件候选在内存中先全部枚举再按搜索上限截取，尚未证实极端规模下的内存界限。
- 生成元数据有组大小和边数，但缺少显式组深度、逐边 lag 汇总；审计需从实例自行计算或在后续不改变分布的修订中补齐。部分特殊错误输入和自定义网格未全面测试。
- E3 本次检验的是 S、u=0.95、tightness=0.75、seed 0 的三种完整序列和真实引擎日志；并非全部种子/方法的滚动成功证明。阈值测试使用了为边界目的构造的临时模型副本；完整正式输入仍以独立验证及目录审计为准。
