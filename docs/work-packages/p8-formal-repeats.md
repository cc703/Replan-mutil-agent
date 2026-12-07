# 正式离线对照的三次重复运行

2026-12-04 · G1 PASS。用户选定每个正式输入运行三次，分别报告同输入重复与输入间的差异。[研究裁决](../decisions/0008-e1-e2-calibration.md)

总设计师按 [临时规划与完整实施、审查提示词](../agents/prompts/p8-formal-repeats-temp.v001.md) 派发。只在输入冻结后展开重复，每个重复内各方法使用相同求解种子。物理输入的身份独立于求解种子。方差按输入分层，缺失或失败的尝试逐次登记。以 15 条离线运行和独立 G3 验收实现，再对接校准输入。实施与审查采用 gpt-6.1-terra/high/fork_turns=none。

2026-12-07 独立 G3 ACCEPT，最新校验运行 20261207-020605_3c04da0_smoke 含 15 次离线尝试。逐方法分别报告记录完整与有效结果完整的输入数。独立复算 35 项逐输入统计和 6 份案例哈希一致。隔离快照统一验证 1301 项通过、既有 Windows 符号链接用例跳过，306 文件静态检查通过，格式修正后全目录复验通过。[实施交接](../agents/handoffs/p8-formal-repeats-implementation.md) · [独立复审](../agents/handoffs/p8-formal-repeats-review.md)
