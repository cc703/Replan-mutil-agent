# R1 历史 overrun 重试返工交接

日期：2026-12-30。依据 `research-baselines-rework-temp.v001.md`，root 已确认本返工 G1；本交接不声明独立 G3 或旧完整 G1 通过。

## 实施

`replanning/events.py` 新增严格 DONE 历史事实核对，仅 `prepare_post` 接受精确 actual_end=new_end 的已完成原因；raw 入口仍拒绝。检查基准/快照、时间、状态、资源、开始、结束、base_as_of 与 DONE 不得携带 end change。`pool.py` 在筛选候选授权之前检查原上下文，并且跳过历史原因新增授权。通用适配器与 rolling 保留事件和顺序，检查 SimEvent 身份与上报时刻，只对 RUNNING 添加授权；不改 impact、模型、validator、gate、trigger、回放或 B3。

## 实际验证

- source 保护 `python tools/verify_source.py`：全部 PASS。
- `PYTHONPATH=src;.`；`.venv/Scripts/python.exe -m pytest tests/unit/test_p4_impact.py tests/simulator/test_engine_overrun.py tests/simulator/test_trigger.py tests/simulator/test_not_started.py tests/simulator/test_gate.py tests/simulator/test_replay.py tests/simulator/test_transaction.py tests/experiments/test_rolling.py --basetemp=artifacts/tmp/r1-suite-final-20261230 -o cache_dir=artifacts/tmp/r1cache -q`：57 passed。混合批次补测同一文件 `--basetemp=artifacts/tmp/r1-mixed2-20261230`：1 passed；之后重跑 suite-final 含该补测。Ruff check 七个修改的源码与测试文件通过；四个源码文件 mypy 通过。
- 真实最小 Simulator：4 时 RUNNING 返回 None，5 时 TASK_END 优先于 flush，DONE 重试携带相同 seq/payload；通用适配器真实求解并采纳，后继移动，replay 字节相同。rolling 同一场景分别调用真实 B2、M、B3：B2/M 采纳且 gate 校验通过；B3 返回 no_plan，未强行修补或算成功。混合历史 DONE + RUNNING + outage 的 payload 哈希前后相等，只有 RUNNING 获授权；同设备 b 与跨设备后继 c 保留在 affected/L0。测试检查 raw 拒绝、结束不等、资源/开始不一致、无记录/assignment/base_as_of、状态矛盾、旧基准与已完成历史不一致、原上下文中不匹配候选 ID 的矛盾授权；已采纳同 end 正例。
- 原始配置、原 v1 catalog，未换 seed/预算/horizon：`$env:PYTHONPATH='src;.'; $env:GIT_CONFIG_COUNT='1'; $env:GIT_CONFIG_KEY_0='safe.directory'; $env:GIT_CONFIG_VALUE_0=(Get-Location).Path.Replace('\','/'); .venv/Scripts/python.exe -m experiments.run --config artifacts/runs/experiment/legacy_consumer_smoke/20261230-083652_07de9d5_smoke/config.yaml`，退出 0，新运行 `artifacts/runs/experiment/legacy_consumer_smoke/20261230-160542_07de9d5_smoke`，manifest completed，dirty=true。原 v1 目录只读。8 行尝试、E3 一行 valid；E3 B2 37 次重规划：1 adopted、36 none、0 rejected，尝试状态 1 ok、36 no_plan；horizon=now=1656，12 DONE、8 SCHEDULED 未完成。replay 日志字节一致。原失败时刻 143/149/155/161 均真实返回 none，不再抛 stale overrun。E3 input_sha256 `df01036bbf8242b93944c16f02b1f8f5164c42a6db8b3aad2b48dadcc90af6ca`，event_sha256 `7126b5d5fdca2b45ea644972963801e6b641c00bd6bc759ce3dc9adb8d7baa85`。

## 边界及未完成

混合测试直接调用实际前处理/上下文组装，未对混合批次执行全方法端到端求解；未逐项单独构造所有结构非法证据、SimEvent 时间伪造以及 urgent 混合负例。旧原 E3 仅 B2；B2/B3/M 真实覆盖来自最小仿真测试，而非旧 E3 的三方法归档。失败冷却、超过上限、异常事务与回放通过现有专项测试，不声称新增每一种历史原因组合均已覆盖。完整自然回归、原 12 案例/828 行、810/2430 新证据、统一全仓检查与独立 G3 尚待 root 安排。本工作不判断业务或研究协议变化，也不将运行结束等同全部任务完成。
