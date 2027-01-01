# 旧构造接入整理交接

本次整理旧的可选 `constructive_v1` 实验路径，不替代 ADR 0008 后续校准主线。未改生产算法、参数或 `experiments/calibration`。自然路径 E5 的原有 physical hash 算法保持不变；构造路径包含 assignment。目录读取每次重新核对完成状态及索引哈希，并校验数据指纹、内容哈希和独立验证；补充索引篡改回归。索引及侧车哈希仍在同一目录，属于损坏检测，不是对抗式签名。

在仓库根目录设置 `PYTHONPATH=src`、Git safe.directory 环境变量后，运行 `.venv\Scripts\python.exe -m experiments.baseline_audit --config experiments/configs/experiments/research-feasible.yaml` 两次。目录分别为 `artifacts/runs/experiment/research_feasible/20261230-083407_07de9d5_baseline-audit` 与 `20261230-083621_07de9d5_baseline-audit`；各 810 条，索引和逐条内容哈希完全一致，准备耗时分别 78.06、65.19 秒，首个目录 75,054,217 字节。12 条预估目录约 1.1 MB，执行前确认 D 盘余量约 147 GB；两个目录合计远低于 2 GB。

独立读取脚本逐条重新校验了文件哈希与 5 分钟见证，映射至 10 分钟后独立校验：各 810/810 通过。每档 810 锚符合整数阈值，三个档位的序列均 810/810 满足规定长度、含锚和同设备不重叠。这个核查未独立复算日历并集利用率，也不能代替真实注入验证或独立 G3 审查。

小规模真实运行：S、利用率 0.6、紧度 0.25、seed 0、轻扰动；E2 b2、E4/E5 m，E5 每轴缩减水平但含 5/10 分钟。`artifacts/runs/experiment/legacy_consumer_smoke/20261230-083713_07de9d5_smoke` 完成 7 方法行，均生成且通过独立校验。不是计划的 12 物理案例/828 行，不可推断正式性能。其配置保存在该运行的 `config.yaml`。

E3 同条件 b2 实际运行失败：`artifacts/runs/experiment/legacy_consumer_smoke/20261230-083652_07de9d5_smoke`；滚动模拟自动 overrun 到 `scheduler_core/replanning/events.py` 时抛出 `ValueError: overrun requires running evidence`，整个运行 failed。涉及白名单外模块，未擅自修补。E3 正式接入和真实序列运行尚未验收。保留原始失败结果供排查。

只读跟踪表明内生 overrun 为 `t001/new_end=161`：时刻 143、149、155 重试时任务是 RUNNING，时刻 161 任务已 DONE，但 batch 仍携带同一 overrun。`TriggerWindow.failed` 保留批次重试，`rolling.py` 将其原样传给需要 RUNNING 快照的 `prepare_post`。这是模拟器重试与实验接入之间的契约边界：此旧构造样本触发，尚无证据证明自然样本不会触发。可在仓库根目录设置 `PYTHONPATH=src` 和 Git safe.directory 环境变量后，用 `.venv\Scripts\python.exe -m experiments.run --config artifacts/runs/experiment/legacy_consumer_smoke/20261230-083652_07de9d5_smoke/config.yaml` 复现原缩减配置；会创建新 ArtifactStore 运行。不要把失败当作 E3 通过。

现有 `research.yaml`、`smoke-e1-e2.yaml`、`smoke-e1-e5.yaml` 均解析为 natural；仅新增两份 feasible 配置显式选择 constructive。校准模块引用 `cases._post`，该函数未修改；未以此推断全部旧命令的结果完全一致。

验证：白名单六个源码文件 `ruff check` 和 `mypy` 均通过；`pytest tests/experiments/test_baseline_audit.py tests/experiments/test_cases.py tests/experiments/test_slots.py tests/experiments/test_runner_contracts.py tests/experiments/test_reporting.py --basetemp=artifacts/tmp/legacy-consumer-20261230-04 -o cache_dir=artifacts/tmp/legacy-consumer-cache -q` 为 14 passed。未做计划完整的 12 案例 smoke、E1 黄金哈希比对、完整自然回归、每条件利用率复算或正式方法矩阵。目录证据只针对旧构造族，不应冒称校准主线样本或论文结论。

另启动 `tools/check.py`：布局、导入边界和源文件校验通过；全量 pytest 出现大量 setup/error 后在约 86% 时手动中断，尚未采集错误汇总和原因，不能报告全量检查通过。上述指定独立 basetemp 的专项测试已完成。
