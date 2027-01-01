# 研究续作：矩阵审计交接

## 范围与接口

- `matrix_audit.audit(root, coverage)` 独立校验一个分片和续作祖先；不接受调用者提供的审计缓存。`audit_many(sources, root, coverages)` 每次完整审计四个共享来源一次，再逐片核对来源 manifest、注册表、每格证据和续作链。
- `matrix_audit_inputs.audited_reconstructed(sources)` 返回已审计的 63 格；`matrix_audit.audited_inputs(root, coverage)` 和 `audited_inputs_many(sources, root, coverages)` 返回新片。只读结果包含 case_id、initial_status、instance、baseline、initial_now、events[level] 的 status/event/now；不含参考、备用或恢复见证。方法端仍需建立不可变冻结产物并核验来源。
- `matrix_report` 先审计来源一次、逐片审计，再构造 810 格/2430 行账本；缺失保留 PENDING，重复拒绝。账本中的观察必须来自审计后的来源，不得将 `ledger` 的原始参数当作认证接口。
- 续作递归校验 prior partial、相同配置、来源哈希、索引及 provenance，核对非预算项的构造、初排和事件未更改；不允许只凭新归档声明通过。

## 真实 C0 与验证

`artifacts/runs/experiment/matrix-calibration/20261230-152914_07de9d5_build` 独立审计最初因跨 Python 进程 set 序列化顺序差异拒绝：模型中的 `persons.skills`、`tasks.required_skills`、`devices.capabilities` 均为集合。审计现在仅对这三个字段排序后比较，其余列表仍按顺序比较。单独重算 18 个构造记录，全部与来源一致；完整 CLI 重跑通过（退出码 0）：18 格、54 行，manifest SHA-256 `d59c1b367494e94fbde9b779c5a1ada905972bae1c80ad0f3a2fba409a84277d`；8 格认证初排、10 格已证初排不足，各事件仍保留细分状态。

定向检查：`PYTHONPATH=src;.` 下 pytest `tests/experiments/calibration/test_matrix_audit.py` 四项通过；针对审计四个源码文件 mypy 通过；Ruff 对四个源码及测试文件通过。续作链的实际模拟测试由 matrixfinish 运行，详见其交接。C0 已审计物理输入复读得到 18 项、8 个认证初排、8 个事件，且事件均有 now。未运行完整 810 格或正式方法。
