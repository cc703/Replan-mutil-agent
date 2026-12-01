# P8 S0 构造交接

实施者 `/root/s0_construct`，派发配置 gpt-6.1-terra/high/fork_turns=none。来源为 G1 通过的 `p8-calibration-s0-temp.v001.md`；不改历史构造。

- `s0_schema.py` 定义记录；`s0_reference.py` 实现历史 R0 广义重建及串行双区域见证；`s0_construct.py` 逐级恢复资源并独立验证；`s0_build.py` 经 ArtifactStore 保存来源、36 格、直接替换诊断及索引。
- R0 seed 0 三规模与历史 reconstruct 内存完全相等。种子 1/2 为相同公式新生成。R1–R3 用确定性拓扑顺序、候选偏移和双区域，非热点填充委托日历模块；目标处理量为 W_proc/C_net，setup 独立计量。
- 2026-11-30 的首次 build `artifacts/runs/experiment/p8-calibration-s0/20261130-081201_4f3bacc_build` 36 格均 ACCEPTED，均含两份独立校验报告；该运行的预算已过期，仅作历史证据，不可用于新预算续跑。之后 build 仅做局部变量更名，需由 root 在认证管线就绪后新建运行。
- 本次在 PowerShell 设 `$env:PYTHONPATH='src;.'` 后运行 `uv run --python 3.11 --group dev pytest -q tests/experiments/calibration/test_s0_reference.py tests/experiments/calibration/test_s0_construct.py tests/experiments/calibration/test_s0_build.py`：46 passed。`ruff check` 和 `ruff format --check` 覆盖上述三测试及 schema/reference/construct/build：通过；`mypy --explicit-package-bases` 对四个构造模块通过。先前 `python tools/verify_source.py` 三份原文通过。
- 记录来源实例 JSON 的路径与字节 hash、语义 hash，manifest 保留配置原字节/hash 与 Git 状态；当前 manifest `inputs` 为空，来源关联保存在 case provenance，需 root/G3 判断是否满足 G1。预算从 manifest.started_at 起算，构造超预算余格标记未决；单个构造中不强制中断，可能跨截止。
- 新增测试覆盖 36 格、两个见证、处理容量、截止、资源恢复、原生成器确定性、历史等值、禁止初排求解函数调用和临时 ArtifactStore 索引；另覆盖 CLI 子进程 dry-run 与总预算耗尽时的 partial 状态；没有覆盖每种构造失败注入或逐槽 oracle；日历专项由 root 负责。正式初排、事件、方法及独立审计均不在本专项通过结论内。
