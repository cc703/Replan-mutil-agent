# P8 S0 独立 G3 审查阶段记录

2026-12-01；实际 reviewer `gpt-6.1-terra/high/fork_turns=none`。**ACCEPT**：代码工程验收通过，初审缺口已返工并通过定向复验。资源级覆盖验收通过：R1/R2/R3 各规模各 3 个种子都有初排及三档恢复；该结论限于受控合成小样本，不能推广到正式矩阵。

## 发现

- 初审 `tests/experiments/calibration/test_s0_audit.py:12` 发现 G1 要求的基准、事件、见证、方法行和配对集合篡改回归测试缺口。返工已补对应测试；审计另加入旧有基准复用全集、首个方法结果与基准、manifest 输入和预算起点关联检查。复验专项 audit/leakage 测试 15 passed，三阶段真实审计退出 0；未重新求解。

## 已核验

- `python tools/verify_source.py` 退出 0，三份原文均通过。
- 在 `PYTHONPATH=.;src` 下，以独立 Python 管道逐设备逐槽建立 blocked 集合并按容量计数；36 格 C_net 与 W_proc 与记录一致，均精确 60%。独立调用 Validator：36×2 参考均通过。
- 独立以 JSON 字段对照原始供给：R1–R3 setup、R2–R3 全部原 MAINT、R3 所有人员字段和任务技能需求一致；36 格逐任务截止公式与 H 均通过。周期日历仍仅由自带审计重放。
- 独立比较新旧认证对应文件原字节，8 份复用基准相同；新认证 36 格 baseline 状态 certified。独立从实际基准及事件调用 direct_affected 核对 108 次计数及分档；R3 27 个 method input 的 post-instance/context 下恢复见证独立 Validator 通过。
- 另以独立管道从 36 格原实例、基准和 108 事件重建 post/context，全部恢复见证通过 Validator。
- 另以独立 Python 管道读取 99 个方法行，27 组 B2/B3/M 的 Case 逐组完全一致，B2 与 M 的记录均为 valid，记录配对 27/27。
- 再直接读取 99 行，以 Case 和 MethodResult 调独立 Validator，全部计划通过；从 assignments 独立重算加权延期、移动数、换设备数和平均位移，与行一致。
- 独立从日历子流恢复设备集合，用 `range(144,H,288)` 逐周期检查 donor 和最终实例，18 个 R2/R3 案例通过；原 MAINT、人员和任务技能逐字段核对见上。8 个旧基准原字节复用如上；旧认证为 failed，新认证和方法均 completed，并记录相同 build 起始预算时间 `2026-12-01T01:44:17.546668+00:00`。
- 独立临时归档探针：合法 JSON 空白变化被字节 hash 拒绝，`../` 路径被 UnsafePathError 拒绝；修改来源声明的语义 hash 被 `check_source_link` 拒绝。首次路径探针误预期 ValueError 而中断，改为捕获实际异常后通过。
- `PYTHONPATH=src; uv run --python 3.11 --group dev python -m experiments.calibration.s0_audit --cases-run artifacts/runs/experiment/p8-calibration-s0/20261201-014417_4f3bacc_build --certified-run artifacts/runs/experiment/p8-calibration-s0-certify/20261201-015257_4f3bacc_certify --methods-run artifacts/runs/experiment/p8-calibration-s0-methods/20261201-015318_4f3bacc_methods` 退出 0，审计复验参考、认证事件及方法行，报告配对 27/27；这是实现自带审计结果，不单独作为独立证明。
- `PYTHONPATH=.;src; uv run --python 3.11 --group dev python -m pytest tests/experiments/calibration/test_s0_audit.py tests/experiments/calibration/test_s0_leakage.py -q`：11 passed。首次尝试缺少 PYTHONPATH 导致模块导入失败，设定路径后通过。

## 待复验与范围限制

以上探针针对本轮固定 S0，并非全面安全审计；日历设备选择使用现有生成器子流，周期窗口逐槽规则由审查管道另算。真实预算关联及文件完整性由自带审计和独立原字节比较共同核对，未重新求解。未单独重建无历史产物环境的完整三阶段审计，便携 fixture 测试使用 pytest 临时目录；全仓检查由 root 统一执行。
