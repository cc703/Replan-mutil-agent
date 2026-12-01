# S0 认证专项交接

实际模型为 `gpt-6.1-terra / high / fork_turns=none`；G1 来源为 `docs/agents/prompts/p8-calibration-s0-temp.v001.md`。本交接仅记录认证专项；方法产物由 root 独立记录，工程审查及最终验收另行进行。

## 实际认证结果

构造运行 `artifacts/runs/experiment/p8-calibration-s0/20261201-014417_4f3bacc_build` 为全部认证的来源。首次认证 `artifacts/runs/experiment/p8-calibration-s0-certify/20261201-014420_4f3bacc_certify` 因恢复见证未绑定实际初排的 `parent_id`，出现 `V11 PARENT_MISMATCH`；root 停止该进程并以 `failed` 封存，保留 8 份真实 `OPTIMAL` 初排和原始事件证据。对 R0/S/seed0 的旧 heavy 事件独立复播，给 alternate 复制并绑定实际父计划后，`prepare_raw` 上下文中的独立校验通过。

修正后在同一 build、同一 60 分钟预算内续跑，产物为 `artifacts/runs/experiment/p8-calibration-s0-certify/20261201-015257_4f3bacc_certify`，manifest 为 `completed`，结束时间 2026-12-01 01:53:17 UTC。续跑复用并独立复验上述 8 份原始初排，对其余 28 格各求解一次；36 格真实初排均为 `OPTIMAL`，36 × 3 档共 108 个事件的恢复见证均认证成功。续跑 manifest 关联 build 和 failed 运行；复用格的 `reused_from` 记录旧证据路径和字节哈希。

## 实现与验证

`experiments/calibration/s0_events.py` 按区域端点、整数影响边界与固定顺序筛选事件，用 `prepare_raw` 和独立 Validator 验证绑定实际父计划的见证，并记录失败尝试。`s0_certify.py` 核验构造索引和哈希，继承 build 起点与预算，记录真实初排及各档认证；R3 的干净 Case 和初排 MethodResult 保存在 `method_inputs/`，其九格索引和 provenance 哈希供独立方法进程读取。`--reuse-baselines-run` 校验 failed 运行的来源、配置和预算起点，只复用其已登记的初排结果，成功计划重新独立校验，不读取旧事件或重复求解已尝试的基准。

预算不足以开始完整 10 秒求解、任一事件预算耗尽或上游为 partial 时，认证运行标记 partial。写入或编排异常尽可能保存 `certified/failure.json` 并以 failed 结束；若文件系统本身阻止收尾，异常附带运行路径及收尾错误。

专项合成 pytest 11 项通过，包含严重度边界、固定单次初排、预算耗尽、失败记录、父计划绑定和初排复用；Ruff check/format 和 mypy `--explicit-package-bases` 通过。首次阶段性的未执行记录仅代表当时进度，不代表上述真实续跑的最终状态。PowerShell 调用入口时设置 `$env:PYTHONPATH='src;.'`。
