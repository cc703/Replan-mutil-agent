# 历史 constructive_v1 独立 G3 审查

日期：2026-12-30。结论：**REWORK（旧包）**。按续作 A 收口，保留为隔离历史输入和未完成工程证据；不以它代替 controlled_overlay_v1 校准族，也不阻塞已隔离的校准主线。共享模拟器的 overrun 重试契约可能影响自然路径，尚无范围证据，需作为共享缺陷单独排查，不能推断主线数据受影响或安全通过。不得把旧包标完整 G1 验收或正式方法结果。

## 发现与返工

1. **高：E3 真实运行失败。** 原 `artifacts/runs/experiment/legacy_consumer_smoke/20261230-083652_07de9d5_smoke` 同配置独立复现于 `artifacts/runs/experiment/legacy_consumer_smoke/20261230-084518_07de9d5_smoke`，退出 1，`Experiment failed: overrun requires running evidence`。运行命令：`$env:PYTHONPATH='src;.'; $env:GIT_CONFIG_COUNT='1'; $env:GIT_CONFIG_KEY_0='safe.directory'; $env:GIT_CONFIG_VALUE_0=(Get-Location).Path.Replace('\','/'); .venv/Scripts/python.exe -m experiments.run --config artifacts/runs/experiment/legacy_consumer_smoke/20261230-083652_07de9d5_smoke/config.yaml`。接入交接的只读跟踪记录 t001/new_end=161：143、149、155 时 RUNNING，161 已 DONE 但重试仍带 overrun；本次独立复现异常，未重新逐时跟踪。`src/simulator/trigger.py:50` 保留整个失败批次、`src/simulator/gate.py:268` 安排重试、`experiments/rolling.py:129` 将批次负载交给方法、`src/scheduler_core/replanning/events.py:119` 要求 RUNNING 快照。建议在 simulator 重试/事件生命周期与 prepare_post 之间定义已完成任务的过期事实处理，保留其他仍有效事件和审计信息；添加 RUNNING→DONE 的重试回归及混合批次测试，核查自然与校准使用该路径的范围。不得绕过独立校验或伪造 RUNNING 证据。
2. **中：Plan ID 未完整绑定生成指纹。** `experiments/feasible.py:164` 仅哈希 scale/utilization/tightness/seed/attempt，遗漏对齐、精度等；独立调用同一 S/0.6/0.25/seed0、alignment 5 与 10 得到不同 instance 但相同 Plan ID（实际输出 `same_plan_id_different_inputs True True`）。不满足 G1 的由生成指纹确定；可能造成跨目录父计划/快照身份混淆。需设计与冻结身份字段一致的版本化 ID，保留历史目录原件及其来源；修复后测试不同生成参数区分、相同参数可复现，并重新生成需受影响的历史证据。catalog 本身另以完整 fingerprint 定位，这不消除 Plan ID 冲突。
3. **中：验收覆盖缺口。** 原计划 12 物理案例/828 方法行、分层耗时与投影、E1 黄金哈希与完整自然回归均未完成；只做了 7 行 E2/E4/E5 小 smoke 和一次失败的 E3。不得声称完整接入、时间估算或正式性能通过。元数据缺逐组深度和逐边 lag 汇总；候选先全部枚举再截搜索上限，有内存规模风险。自定义 5 分钟对齐与固定 10 分钟事件短窗的兼容未全测。

## 已核对证据

- 两份归档 `artifacts/runs/experiment/research_feasible/20261230-083407_07de9d5_baseline-audit` 和 `20261230-083621_07de9d5_baseline-audit` 均存在；前者 manifest completed、dirty=true，不能仅靠 commit SHA 还原未提交源码。独立读取第一份全部 810 条并重算每条文件 SHA-256，完整坐标 3×3×3×30 无缺失/额外，失败 0；两份 catalog 索引及其记录的内容哈希逐项相同。未独立重新对第二份逐文件算哈希，第二份全量独立语义验证引用接入交接而非本次重复。
- 独立从每条原始 JSON 重算设备阻塞区间并集、容量、加工需求之和：810 个利用率均在 ±0.01，最大绝对误差 0.00017234775947905234。独立以 assignments 的加工区间核算 2430 个锚，light/medium/heavy 各 810 符合整数边界（重严格 >30%）。这不等于独立重跑 810 份 validator 或真实 E3 完整回放；后两项分别参见接入交接的 810/810 验证和生成交接的单案例三档注入。
- 生成使用条件、seed、attempt 的独立 SeedSequence，拒绝按日历、利用率、独立验证，未发现方法结果筛选或换 seed；时间单列 `raw/timing.json`。构造分布关键设备集中、工期和尾部日历调整，不能称自然样本。
- `experiments/baseline_store.py` 每次调用重新读完成状态、索引与侧车哈希、路径约束、文件哈希和 fingerprint，再校验见证；没有跨目录复用的缓存。哈希与侧车同目录仅是损坏检测，不是对抗签名。`cases.py` 一次载入每物理 cell、在方法与 repeat 模板间复用；E2/E4/E5 使用相同锚，E3 使用预选序列；E5 构造路径精确转换并重新验证，不重新求初排。实际 5/10 全量可表示及事件序列哈希/不重叠由接入交接记录，本次未全量重复。
- `config.py` 默认 BaselineSettings natural；`cases.py` 仍先生成自然实例并在 E1 yield，followup 才按策略分支，原 natural E5 哈希与求解分支从 diff 看保留；校准 `_post` 未被本次 diff 更改。此为代码和专项测试证据，不等于全部自然或校准端到端无回归，也不能排除共享 overrun 缺陷。

## 本次定向验证与边界

`$env:PYTHONPATH='src;.'; .venv/Scripts/python.exe -m pytest tests/experiments/test_feasible_baseline.py tests/experiments/test_feasible_events.py tests/experiments/test_baseline_audit.py tests/experiments/test_cases.py tests/experiments/test_slots.py --basetemp=artifacts/tmp/legacyreview-20261230-01 -o cache_dir=artifacts/tmp/legacyreview-cache -q`：**22 passed in 2.86s**。本次不跑全量检查、不改实现；接入交接所述全量检查中断不能计作通过。历史归档是 constructive_v1，不属于续作校准重建的 810/2430 覆盖；主线是否完成取决于其自身审查。
