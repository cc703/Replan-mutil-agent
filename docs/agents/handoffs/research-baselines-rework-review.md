# 历史构造基线返工 R3 独立审查

日期：2026-12-30。结论：**缺陷子包 ACCEPT（有明确剩余验证范围）**；不代表旧完整 G1、自然全回归或正式研究验收通过。未发现需阻断本次缺陷子包的新增缺陷。原 `research-baselines-review.md` 的历史 REWORK 事实保持不变。

## 范围和证据

审阅 AGENTS、返工 v001 和 R1/R2 交接、原 generator/integration/review 三份交接，以及当前 events、pool、两个适配器、身份/归档/枚举代码和相关测试；核对已跟踪共享代码 diff。部分 constructive 文件属于工作区未跟踪文件，直接审阅当前源码而不是声称有基线 Git diff。设计原件完整性 `.venv/Scripts/python.exe tools/verify_source.py` 全 PASS。既有 E3 重跑由 R1 执行，本审查读取其实际归档并重放，未另发大运行。

独立测试：`$env:PYTHONPATH='src;.'; .venv/Scripts/python.exe -m pytest tests/unit/test_p4_impact.py tests/simulator/test_engine_overrun.py tests/simulator/test_trigger.py tests/simulator/test_not_started.py tests/simulator/test_gate.py tests/simulator/test_replay.py tests/simulator/test_transaction.py tests/experiments/test_rolling.py tests/experiments/test_feasible_baseline.py tests/experiments/test_feasible_events.py tests/experiments/test_baseline_audit.py tests/experiments/test_cases.py tests/experiments/test_slots.py --basetemp=artifacts/tmp/rework-review-20261230-r3 -o cache_dir=artifacts/tmp/rework-review-cache -q`：**85 passed in 4.32s**。该集合包括实际 RUNNING→DONE 同事件重试、真实 B2/M 解及 gate 采纳、B3 no_plan、回放和事务/冷却/弃批既有测试；并不证明各种事件组合全覆盖。

另以 stdin 构造 DONE a 实际结束5、同设备 b 原排[3,5)、RUNNING x、设备故障混合批次：prepare_post 接受完整三事件，B2/B3 只为 x 生成延长授权，M 适配器不预绑定、pool 只为 x 绑定；保留 a 原因时 affected 为 b，滤除后为空。raw 新 overrun、actual_end 不等、SimEvent 时刻等于实际结束、SimEvent task_id 与 payload 不符均拒绝。该探针直接检查前处理和影响域，未求解混合批次。首次探针因 impact 导入路径笔误失败；更正后上述结果真实获得。

严格 DONE helper 验证快照/状态/资源/时间/精确结束和矛盾授权，pool 先检查原始上下文再筛候选；适配器保留 payload，经调用路径继续传影响分析，gate 和独立 validator 未改。新分支共享自然及实验 rolling 使用的模拟器/重规划路径，并非仅旧生成器；定向测试不能替代全自然或校准端到端回归。

独立按规范 JSON/SHA-256 复算 S/0.6/0.25/seed0、decimals=3、alignment=10 的 v2 ID，结果与生成器相等；alignment 5 与 10 实例及 ID 均不同。代码核对完整 fingerprint、attempt 和版本绑定，catalog 每次核验索引、单元哈希及独立 validator，旧无标记读取不冒称 v2；v2 缺失/不一致身份拒绝。定向测试覆盖旧读、新 ID 篡改后重算侧车仍拒绝、跨进程、5/10 映射及枚举顺序/限制；同目录校验和不是签名，主动伪造全部版本标志与数据仍无法认证来源。候选惰性消费顺序保持，但不宣称全流程恒定内存。

## 原 E3 真实重跑

只读核对 `artifacts/runs/experiment/legacy_consumer_smoke/20261230-160542_07de9d5_smoke`：manifest completed、dirty=true，命令指向原失败配置，catalog 为旧 v1；results.csv 共8行，E3 B2 为 generated/valid、37次尝试（1 ok、36 no_plan）。独立解析日志得到 1 adopted、36 none、0 rejected，replay 字节一致；结果记录 unfinished=8。输入 SHA-256 为 `df01036bbf8242b93944c16f02b1f8f5164c42a6db8b3aad2b48dadcc90af6ca`，事件 SHA-256 为 `7126b5d5fdca2b45ea644972963801e6b641c00bd6bc759ce3dc9adb8d7baa85`。运行完成不等于所有任务完成；该例仅 B2，不等于旧完整矩阵。

## 剩余风险与门禁

- 中：自然 E1 黄金哈希与自然 E2–E5 全回归、校准完整端到端未在本审查执行；共享路径已通过上述专项但不能据此断言全部历史主线结果无影响。
- 中：原 12 物理案例/828 方法行、分层耗时与投影、统一全仓检查仍由 root 按旧 G1 验收；新 v2 810/2430 归档和全量独立重建由 root 另行执行并报告，不能沿用 v1 哈希。R3 未执行该大批。
- 低：混合批次的本审查探针只走证据前处理和影响分析，未走完整真实方法及 gate；异常/冷却/弃批依赖专项既有覆盖，不宣称逐个混合历史原因组合已测试。SimEvent 身份与时刻负例只抽查 rolling 适配器，其通用适配器同样源码检查，非两者完整穷举。
- 旧归档完整性/未修改的全部字节本次未独立前后快照；历史两次810审计和 R2 五个 cell 差分是前序交接证据，不冒称本次重跑。实际版本和 dirty 状态须随归档保留。
