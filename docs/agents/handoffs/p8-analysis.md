# P8 B 指标、统计和图表交接（进行中）

- 范围：`experiments/metrics.py` 独立 Validator 和 assignment 计算，使用共享语义哈希；`stats.py` 实现零差剔除的符号秩、精确枚举/近似、Holm、配对 bootstrap；`reporting.py` 从 raw CSV 读取并输出覆盖、配对结果和滚动证据；`plots.py` 使用 Matplotlib Figure/Agg 输出 PNG/SVG，无数据不画空图。
- 验证：`PYTHONPATH=src .venv/Scripts/python.exe -m pytest -q tests/experiments/test_metrics.py tests/experiments/test_stats.py tests/experiments/test_reporting.py`：4 passed；四模块 mypy 和 Ruff 通过。测试确认缺方案为 null、加权延期、硬违反、ties、零差、Holm、重采样可复现、重复配对和漏配。
- 图片探针：`artifacts/tmp/p8-analysis/test.png` 和 `test.svg` 为人工合成例；实际打开 PNG，轴、单位、图例、样本数可读，无裁切。它不是实验结果。
- 未完成：真实五组运行图尚未核验；尚需更多分母、统计独立 oracle 和图表一致性测试。未执行正式研究矩阵和在线付费调用；工程 smoke 不构成研究结论。覆盖统计与配对规则需要在真实 CSV 上复核。不得据此声称 G2 完成。

2026-11-28 补充：E1 独立配置 `artifacts/tmp/p8-analysis/e1.yaml` 实际运行 completed（退出 0），目录 `artifacts/runs/experiment/p8_analysis_e1/20261128-135733_7f5d4c2_smoke`。读取真实 raw/results.csv 后生成报告、PNG 和 SVG；实际打开 PNG：全部有效计划的延期均为零，图显式标注 0.00，图例 cp_sat n=3、edd n=1，缺失 2。此运行仅为 E1 工程验证。原 E1/E2 配置两次失败于 B2 objective exceeds safe bounds，目录分别为 `20261128-135624_7f5d4c2_smoke`、`20261128-135642_7f5d4c2_smoke`，已通知 root。仍待修复后重跑 E1–E5 和逐图核验。

补充核验及修复：root 的 E1/E2 实际运行 `artifacts/runs/experiment/p8_e1_e2/20261128-135745_7f5d4c2_smoke` 已检查 CSV、E1/E2 PNG 与 E2 coverage：B2/M 各 3/3，B3 1/3，B2-M 配对 3，B2-B3 配对 1，图中样本数、缺失与原表一致。修复无效的 paired=0 占位、无紧急任务填 null、按实验条件拆图、E3 累计指标与利用率、E5 同物理哈希配对及时间单位换算。无配对时统计 p 为 null；零差与无数据区别。最新定向测试 5 passed；四模块 mypy 与 Ruff 通过。最新分组图 E1 图片 `artifacts/runs/experiment/p8_analysis_e1/20261128-135958_7f5d4c2_smoke/plots/e1-001.png` 已打开核对。E3–E5 真实图仍须 root 全量 smoke 后独立核验；正式矩阵及在线调用未执行。

图表专项返工：`measure` 将 E1 计划 makespan（槽）放入 extra_json；每张图保留延期面板，增加 E1 makespan（分钟）或 E2–E5 改动任务数（E3 为累计改动）面板。E5 同一参数轴各数值同图，显示每点均值及样本数；图按条件分组，并标明参数单位。使用已完成的 `p8_e1_e5/20261128-140235_7f5d4c2_smoke` 的 CSV 在 `artifacts/tmp/p8-analysis/replay/` 重绘 E1–E5 PNG/SVG，原 run 未修改。原 CSV 没有新增 makespan 字段，复绘脚本从对应 run 保存的 E1 计划重算并仅注入临时副本；之后新运行在 measure 中直接保存。已实际打开 E1、E3、E4、E5 图：两个面板、非零数据、样本数及坐标可见；E5 5/10 分钟分别为累计改变 3.33/0.33（此为小样本工程演示，不是研究结论）。格式和 Ruff 通过，三个实现模块 mypy 通过，定向测试 6 passed。复绘输出不改变正式运行和来源。
