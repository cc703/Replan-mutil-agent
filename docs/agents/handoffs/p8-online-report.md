# P8 C 交接（2026-11-28）

- `src/scheduler_core/baselines/b1_llm.py` 提供原签名 `b1_llm_replan` 和详细入口；通过回调注入并复用独立校验，B1b 最多三次生成，跨轮共享墙钟，返回最后已解析计划和脱敏校验代码。
- `src/agent/llm.py` 新增独立实验请求方法，不改原 extract/explain/route。`experiments/online.py` 提供 `OnlineSession(config.online)`；runner 对同一次运行共享此对象并传入 `run_online(..., session=session)`，写 `session.cost_summary()` 到 `raw/costs.json`。缺授权、凭证、价格或预算时拒绝；用量未知时停止。实际网络/付费请求未运行。
- `tools/make_report.py` 默认 dry-run；检查 manifest、config、当前 clean git 与 commit、图格式及活动 SVG，白名单报告和图，发布使用独占锁、不覆盖及失败回滚。`--apply --approved-by` 只是操作接口，不构成用户审核。本次未写真实 `docs/results`。
- 运行 `PYTHONPATH=src .venv/Scripts/python.exe -m pytest -q tests/unit/tools/test_make_report.py tests/experiments/test_online.py tests/unit/test_b1.py`：9 passed；此前在线和 Agent 兼容测试共 49 passed。相关文件 Ruff 通过；`mypy --explicit-package-bases tools/make_report.py experiments/online.py src/scheduler_core/baselines/b1_llm.py src/agent/llm.py` 分别通过。
- 限制：输入 token 预留现要求明确的服务商上下文上限及来源字段；未填写则发送前拒绝。服务商上限及计价尚未核实，真实付费调用需另行核验与授权。价格被视为所有 token 类别的保守上界，需有来源和日期及用户单独付费授权。未经真实服务验证模型/usage。
- 发布器要求当前 HEAD 与干净运行 commit 精确相同；对历史提交的发布需要先切换到对应 clean checkout。manifest 的历史 dirty 记录不能单靠发布器独立证明真实，依赖 ArtifactStore 的真实采集。发布器只复制明确白名单；对 reports/plots 中未知输出拒绝，原始运行证据不发布。需独立 G3 检查 SVG 安全、文件系统竞态和失败恢复。

- 集成返工：E1 空 base 支持 B1a/B1c，E2 保留 base；回调预算错误不再误判 JSON 解析失败。`pytest -q tests/experiments/test_online.py tests/unit/test_b1.py`：7 passed；对应 Ruff 和 mypy 通过，全部使用本地替身。

- 分条件图集成：发布白名单接受 `plots/eN-NNN.png/svg` 及原无后缀名称，报告路径确认为 `reports/eN-coverage.json`。真实 Matplotlib 两组 PNG/SVG 经过 dry-run 与临时目录发布并逐字节比较；保留恶意 SVG 拒绝测试。`pytest -q tests/unit/tools/test_make_report.py`：6 passed，相关 Ruff 通过；未写真实结果目录。
