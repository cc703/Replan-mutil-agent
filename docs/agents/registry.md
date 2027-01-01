# 角色索引

2027-01-01 [研究续作](../work-packages/research-continuation.md)由 root 集成及运行。Claude 不可用，沿用临时规划例外。主计划、历史缺陷返工和提速增量分别见 [v001](prompts/research-continuation-temp.v001.md)、[历史返工](prompts/research-baselines-rework-temp.v001.md)、[提速](prompts/research-continuation-efficiency-temp.v001.md)。临时规划使用 gpt-6-astra/high，专项使用 gpt-6.1-terra/high，均为 fork_turns=none。

- legacyproducer、legacyconsumer、idfix 等负责历史基线及其修复。[历史包范围](handoffs/research-continuation-legacy.md)与受控校准分别留档。
- matrix、matrixaudit、auditfinish、audittypes 和 batch 等负责生成、审计、测试与共享来源。efficiency 提供增量规划。matrixgate 按原 G3 提示复核来源、扩展片和祖先绑定，见[审查记录](handoffs/research-continuation-matrix-review.md)。
- close_methods 负责补全冻结及审计入口、修正跨进程集合顺序。methodgate 独立检查 D 工程准入，见[原结论与复审](handoffs/research-continuation-method-review.md)。未启动 D 研究分片。P9 复原与独立审查另见[交接](handoffs/research-continuation-p9-recovery.md)。

P8 校准方法包由 /root/methods_impl 实施输入冻结与审计，/root/methods_run_impl 实施执行与报告，/root/methods_review 独立 G3 ACCEPT。专项实际配置为 gpt-6.1-terra/high/fork_turns=none。[工作包](../work-packages/p8-calibration-methods.md)

S2 实施补充由 /root/s2_audit_impl 负责归档重放。唯一独立审查 /root/s2_review 完成预算前缀修复复验并给出 ACCEPT，均以 gpt-6.1-terra/high/fork_turns=none 派发。[复审记录](handoffs/p8-calibration-s2-review.md)

P8 S2 由临时规划 /root/s2_temp 使用 gpt-6-astra/high/fork_turns=none 提供 [v001](prompts/p8-calibration-s2-temp.v001.md)。实施专项 /root/s2_implementation 配置为 gpt-6.1-terra/high/fork_turns=none。[工作包](../work-packages/p8-calibration-s2.md)

P8 S1 覆盖诊断由 Claude Sonnet 5.5 Medium 给出规划。`/root/s1_construct` 持有纯证书和构造，`/root/s1_run` 持有真实初排与覆盖，`/root/s1_audit` 持有归档审计，唯一独立 `/root/s1_review` G3 ACCEPT。实际专项为 `gpt-6.1-terra/high/fork_turns=none`。总设计师持有配置、来源接口、验收和 Git。[实际派发](prompts/p8-calibration-s1-dispatch.v001.md) · [工作包](../work-packages/p8-calibration-s1.md)

P8 60% 资源梯度由 Claude 第 108 条提供上位方案，免费额度耗尽后由 `/root/s0_temp` 以 `gpt-6-astra/high/fork_turns=none` 补齐 S0。`/root/s0_construct` 负责构造，`/root/s0_certify` 负责真实初排和停用认证，`/root/s0_audit` 负责归档审计，`/root/s0_review` 独立 G3 ACCEPT。专项实际为 `gpt-6.1-terra/high/fork_turns=none`。总设计师负责共同配置、日历、方法运行、全仓检查和 Git。[实际派发](prompts/p8-calibration-s0-dispatch.v001.md) · [验收记录](../work-packages/p8-calibration-s0.md)

P8 校准扩展首包由原会话 Claude Sonnet 5.5 Medium 第 108 条规划。`/root/cal_ext_replay` 实施历史重放，`/root/cal_ext_resources` 实施资源证书，唯一独立 `/root/cal_ext_review` 定向复验 ACCEPT。三个专项实际为 `gpt-6.1-terra/high/fork_turns=none`。[校准扩展工作包](../work-packages/p8-calibration-ext.md)

E1/E2 校准试点，Claude 加载超时后由 `/root/calibration_planner`（gpt-6-astra/high/fork none）提供方案，`/root/calibration_implementation` 与独立 `/root/calibration_review`（gpt-6.1-terra/high/fork none）分别完成原型与 G3 ACCEPT。[校准工作包](../work-packages/p8-calibration.md)

P8：Claude 浏览器控制不可用时由 `/root/p8_temp`（gpt-6-astra/high/fork none）给出 v001。两位专项先执行只读预检，随后 `/root/p8_runner`、`/root/p8_analysis`、`/root/p8_online_report` 以 gpt-6.1-terra/high/fork none 分责实施。root 独占实验编排、滚动仿真、时间槽转换、依赖、集成和同步。唯一独立 `/root/p8_review` 以相同配置完成 G3 ACCEPT。派发正文、写入移交及验收见 [P8 工作包](../work-packages/p8.md)。

P7：Claude 原会话 Sonnet 5.5 Medium 给出 v001；`/root/temp` 已按用户要求退出本包规划且未产出方案。`/root/p7_implementation`、`/root/p7_spring`、`/root/p7_vue` 分责实施 FastAPI、Spring 和 Vue。唯一独立 `/root/p7_review` 最终 ACCEPT；四个专项均实际使用 `gpt-6.2-sol/low/fork_turns=none`。按 [P7 G1 合同和写入边界](../work-packages/p7.md)实施，root 独占集成验收和同步。

P6：`/root/temp_p6`（gpt-6-astra/high/fork none）规划已交付；`/root/p6_implementation`、唯一独立 `/root/p6_review`（均gpt-6.1-terra/high/fork none）完成返工及G3 ACCEPT。来源：Claude原会话Edge输入几何不可用、IAB超时后的用户temp授权，不冒称Claude。完整自包含提示词、G1/G4与范围见 [P6卡](../work-packages/p6.md)，真实结果见双方handoff；root独占进度和Git。

2026-11-17 P5：原Claude102规划、temp_p5_g1工程Δ；p5_core核心、p5_implementation候选互斥实施；p5_review唯一独立G3 ACCEPT。Codex专项均gpt-6.1-terra/high/fork_turns=none。合同/prompt/G1与范围见 [P5 工作包](../work-packages/p5.md)。

2026-11-17 P4：temp /root/temp_p4 规划，/root/p4_implementation 实施，/root/p4_review 独立 G3 ACCEPT；均 gpt-6.1-terra/high/fork_turns=none。完整提示词、G1、用户目标裁决与验收见 [P4 工作包](../work-packages/p4.md)。

P2-2 规划交回侧栏 Claude，p22_search、p22_hint、p22_tests 实施，p22_g3 独立审查。[P2-2 计划及派发](../work-packages/p2-2-claude-plan.v001.md)

P2-1 由 temp 补全计划，p2_model、p2_api、p2_tests 分工实施，p2_g3 独立审查；版本、写入范围及模型见[P2-1 卡](../work-packages/p2-1.md)。

2026-11-11 G5完成：P1-C3源码50e3ac91f714db8eb110db48ee7157b5f67eaac4（chm）已由实际认证cc703普通推送至origin/codex/p0-governance，ls-remote逐字核验一致，main仍40cdafd47c66d3dd075d16a81d004eee088b97ab；无强推或改写历史。独立G3最终ACCEPT、840 passed/1原skip、90文件全静态与来源/布局/导入通过。C3为ACCEPTED；P1各工程包全部完成并同步，阶段验收ACCEPTED，P2–P8仍TODO。Claude消息90已接回后续规划，temp决定与历史来源保留，B1/solver延期决策不变。此回执引用已实际同步源码，不自引用当前提交。

2026-11-11 C3工程最终验收：独立G3补审ACCEPT，修后完整check840 passed/1既有symlink权限skip，90文件ruff/format/mypy及来源/布局/导入PASS；root核对修后SHA与保护范围、治理测试34+1通过。ZIP异常返工已关闭，严格sidecar、路径/引用/部分删除/发布回滚/CLI独立探针通过；socket以模式替身覆盖并披露。Claude消息90已实际接回后续规划，temp退出新规划，在途C3来源不改。当前准备chm提交与cc703普通同步，G5尚未完成，不宣称已同步。

2026-11-11最新续作：用户明确“继续执行，claude额度恢复了”。后续规划交回Claude，temp暂停新规划；P1-C3在途方案保持已通过G1的temp v001及已记录工程细化，不重写来源或中途换提示词。当前先完成ZIP返工的独立G3、G5同步，再向Claude交接temp决定和实际验收。若Claude再次额度不可用，按已授权temp例外处理，不绕过门禁。

2026-11-11 C3联合G2 PASS：root完整check836 passed/1既有symlink权限skip，90文件ruff/format/mypy及来源/布局/导入全部通过；两作者已停写。原C1/C2/模型/校验器/生成器和旧测试断言未改，新增维护入口/清理/归档及测试。README归档说明root已集成。准备新独立G3（Terra/high/fork none），G3结论/G5未完成，不提前验收。

2026-11-11并行切分：共享scan_tree/TreeSnapshot接口已固定（见实际派发）；/root/p1c3_cleanup继续共享/清理实现，尚有未完成入口，不能当G2通过。已实际spawn/root/p1c3_archive（Terra/high/fork none），只写archive系列四源码、归档CLI/测试及自身handoff；完整载荷prompts/p1-c3-archive-dispatch.v001.md。共享仍cleanup单写，归档说明root后续集成；两者不得覆盖对方。联合G2/独立G3/G5未完成。

2026-11-11实际实施已启动：/root/p1c3_cleanup已通过spawn参数gpt-6.1-terra/high/fork none派发，完整载荷prompts/p1-c3-cleanup-dispatch.v001.md。独占共享入口/安全快照/清理相关白名单；先交公共API，再派归档作者，不并行写shared。root持有进度/卡片/Git；temp v001已冻结，不参与实现或独立G3。G2进行中，不能把C2基线当C3通过。

2026-11-11 P1-C3：temp v001已完整交付，root G1 PASS，冻结文件与SHA见卡片。原verify任意元数据修改检出承诺已修正为严格格式与内部一致性；新ArtifactStore维护入口、引用保护、只读dry-run和发布失败规则明确。开始先派cleanup专项，共享API稳定后派归档专项；所有Codex专项Terra/high/fork none。G2/G3/G5未完成，仍P1，无真实产物apply。

2026-11-11续作：用户明确“继续，claude额度用完了就换temp智能体”，已恢复按需temp授权。实际/root/temp通过followup重新启动（原句柄仍存在；不是新建同名会话），沿用Terra/high/fork none；完整本次载荷prompts/p1-c3-temp-dispatch.v001.md。只写C3 temp计划与自身交接，补齐Claude消息88及root G1 REWORK。G1仍未通过，无C3源码写入授权；root不绕过门禁。基线43b19a4已远端核验、原工作区干净、main未变，来源全文/分批复核PASS。后续temp完整方案→root G1→专项G2→独立G3→root G5，仍不跨P1。

2026-11-11最新：C2已G5同步，最新已核验HEAD08793cd0eac04f673c944cc495a08b195995c2ab，cc703认证、chm作者，main保持原SHA。下一包P1-C3清理/归档已取得Claude消息88完整计划与两份prompt，归档work-packages/p1-c3-claude-initial.md；root G1 REWORK（FAIL）：verify内部一致性与“任意sidecar字段修改均检出”的验收承诺不一致，需最小Δ澄清。Claude随后额度耗尽、提示14:40恢复；未再发送/升级，temp不接新规划。无C3源码专项或源码/依赖改动；不绕过G1。恢复先读p1-c3.md审查及待发请求，Claude修订→root G1→Terra/high/fork none实施与独立G3。超期running按既有存储规范只报告；不进入P2/前后端。

2026-11-11 G5同步已完成：Git使用现有Windows代理后恢复连接，实际Git凭证经GitHub /user核验为cc703；作者chm。源码提交cab8873902c6fa9c1c8cd743abbaf434b54a2c46及状态提交9adedb28497aba36933aeb31c3891b7cf157b038已普通推送至origin/codex/p0-governance，ls-remote与本地HEAD逐字一致；main仍40cdafd47c66d3dd075d16a81d004eee088b97ab。无强推、无历史改写。C2为ACCEPTED，G0/G1/G2/G3/G5 PASS，G4许可已批准；最终工程证据721 passed/1既有skip、68文件静态通过。后续按原顺序请求Claude提供P1清理/归档包计划，经G1后派发，不进入P2或前后端。此前失败及中间状态均为历史。

2026-11-11最终C2收尾：/root/c2_closeout已交付，新独立/root/c2_closeout_review最终ACCEPT，均Terra/high/fork none。Claude消息86→root G1→专项实施→独立复审已完成，temp不再新规划。root冻结回归锁后721+1/68静态全过，G5准备中；以实际Git同步回执为准。

2026-11-11最新：用户要求恢复Claude合作；已向原会话提交temp决定与C2真实状态交接，Claude接回planner/prompt-engineer，temp退出新规划。旧四个专项运行句柄当前均不存在，不能假定继续运行；文件交接为恢复依据。C2尚待assign_times数据入参不变性修正、G3复审及G5。

Claude消息86已明确接回并给出完整收尾计划，归档work-packages/p1-c2-claude-closeout.md，root G1 PASS；实际/root/c2_closeout已spawn（Terra/high/fork none），仅写该计划四文件，G2进行中。独立复审将用未参与实现的新专项，不能假称昨日reviewer仍在运行。

收尾实现G2已交付718passed/1原skip，实际新/root/c2_closeout_review（Terra/high/fork none）已spawn，只写p1-c2-review.md追加复审，按Claude消息86完整G3执行，原review矩阵不机械重跑；G3尚未结论。

最新用户已授权temp临时代替Claude计划/提示词：已实际spawn `/root/temp`，gpt-6.1-terra/high/fork_turns=none，角色[temp-planner](temp-planner.md)，完整载荷[p1-c2-temp-dispatch.v001](prompts/p1-c2-temp-dispatch.v001.md)。仅写temp计划与自身交接；root审G1后才派发实施。Claude恢复后交回，不影响在途固定版本。

C2实施：root G1 PASS后已实际spawn `/root/p1c2_implementation`，Terra/high/fork none；完整派发[p1-c2-implementation-dispatch.v001](prompts/p1-c2-implementation-dispatch.v001.md)，主prompt/计划版本固定v001。独占计划限定的新源码/测试/YAML与依赖/锁及自身交接；先核依赖和平台API再编码。G2进行中，独立review尚未派发；root单写集成记录与Git。

C2已切分互斥实施：原作者收敛为IO/配置/依赖/README/IO治理测试；新/root/p1c2_generation（Terra/high/fork none）经原作者确认停止后接管generation所有源码与生成测试。实际完整载荷[p1-c2-generation-dispatch.v001](prompts/p1-c2-generation-dispatch.v001.md)，交接p1-c2-generation.md。总包仍同一G1，不跨阶段。NumPy G4已用户批准（ADR0007）。

C2联合G2由root实测717passed/1原skip及67文件全静态/来源/布局通过；实现已稳定。实际独立/root/p1c2_review已spawn（Terra/high/fork none），只写handoffs/p1-c2-review.md，完整载荷[p1-c2-review-dispatch.v001](prompts/p1-c2-review-dispatch.v001.md)。G3进行中、G5未开始，不提前验收。

P1-C2：用户已恢复开发，外部Claude原会话消息82完整初版与84完整Δ已归档（页面Sonnet 5.5 Medium）。G1 PENDING，尚有卡片末四项一致性待补齐；Claude额度耗尽、提示20:50恢复，已停依赖实施。实施及独立审查专项均未派发；后续仍严格Terra/high/fork none。入口 docs/work-packages/p1-c2.md；root 持有进度与Git，当前仅未提交规划文档。

当前C1运行：/root/p1c1_storage_terra已spawn，gpt-6.1-terra/high/fork_turns=none，storage-steward实施角色，G1/G2/G3最终PASS，G5已同步dba733d，正式运行示例通过；本轮已暂停。持久入口work-packages/p1-c1.md及prompts/p1-dispatch-log.v001.md最前；独占本卡六源码/四测试与最小用法文档，独立/root/p1c1_review_terra已按同模型策略spawn，已完成独立G3 ACCEPT；仅写handoffs/p1-c1-review.md。Git/进度仍root持有。

当前P1-B-R1：/root/p1br1_code_terra已实际spawn，gpt-6.1-terra/high/fork_turns=none，G1/G2/G3/G5最终PASS，ead0c62已推送核验。完整Claude消息76/计划/提示词在工作包p1-b-r1.md，root实际载荷在prompts/p1-dispatch-log.v001.md最前；读该清单恢复。独立/root/p1br1_review_terra已按同模型策略G3预审及正式审查，首轮结构REWORK已关闭，最终ACCEPT；同一实现/审查会话均已交付。所有Git/进度仍总设计师单写。

2026-11-10本轮P1-B G2/G3已完成，独立ACCEPT。实际会话/root/p1b_code_terra、/root/p1b_tests_terra、/root/p1b_review_terra均gpt-6.1-terra/high/fork_turns=none。作者写两个源码/mini/README/卡片/交接，测试独占两个测试文件，reviewer仅写handoffs/p1-b-review.md；完整提示词与实际派发在[p1-b工作包](../work-packages/p1-b.md)及[日志](prompts/p1-dispatch-log.v001.md)。[实施交接](handoffs/p1-b.md)/[独立审查](handoffs/p1-b-review.md)为恢复依据，不依赖会话常驻。G5已由总设计师完成，1255113推送核验一致；本轮结束按用户要求暂停，三个专项均已交付，未启动新包。实际回执见PROGRESS。

当前源码交付：`/root/p1a_code_terra` 已完成P1-A；实际派发 gpt-6.1-terra/high/fork_turns=none，独立 reviewer `/root/p1_review_terra` 同策略复用会话，工程G3 ACCEPT。完整Claude计划、实施及审查提示词与限定类型增补合并在 [P1-A工作包](../work-packages/p1-a.md)，[实施交接](handoffs/p1-a.md)、[独立审查](handoffs/p1-a-review.md)可恢复。进度和Git仍由总设计师单写。用户工程委托已取代历史逐字段G4阻塞。

持久化定义、派发全文和交接用于恢复，不意味着进程常驻。未来 Codex 专项模型策略见 [model-policy](model-policy.md)。实际历史模型未记录。账号 cc703，作者 chm。

| id | 角色 / 类型 | 定义 | 提示词 / 版本 | 模型 | 写入范围 | 状态 / 最近交接 | 恢复入口 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| planner | 计划 / 外部 Claude | [定义](planner.md) | 每包 Claude 原文 | 外部 Claude，具体未记录 | 计划及提示词交付，实际文件由总设计师管理 | 可派发 / NOT-RECORDED | [恢复](RESUME.md) |
| prompt-engineer | 提示词 / 外部 Claude | [定义](prompt-engineer.md) | 每包 Claude 原文 | 外部 Claude，具体未记录 | 同上 | 可派发 / NOT-RECORDED | [恢复](RESUME.md) |
| architect | 总设计师 | [分工](README.md) | 每次任务 | 未记录 | 集成、进度、Git；按授权 | 活跃 / 进度文档 | [恢复](RESUME.md) |
| reviewer | 独立审查 / Codex 专项 | [定义](reviewer.md) | 每包派发 | 历史未记录；未来见策略 | 只读；未参与该包实施 | 可派发 / NOT-RECORDED | [恢复](RESUME.md) |
| storage-steward | 存储 / Codex 专项 | [定义](storage-steward.md) | 每包派发 | 历史未记录；未来见策略 | 仅经 G1 指定 | 可派发 / NOT-RECORDED | [恢复](RESUME.md) |
| oss-scout | 依赖调研 / Codex 专项 | [定义](oss-scout.md) | 每包派发 | 历史未记录；未来见策略 | 仅经 G1 指定 | 可派发 / NOT-RECORDED | [恢复](RESUME.md) |
| wp-a | P0 治理 / Codex 专项 | [P0](../work-packages/P0.md) | [实际派发 v001](../work-packages/p0-claude-review.md) | 未记录 | P0-A 卡片所列 | 本地提交，待同步 / 原始交接 NOT-RECORDED | [P0](../work-packages/P0.md) |
| wp-b | P0 协作 / Codex 专项 | [P0](../work-packages/P0.md) | [实际派发 v001](../work-packages/p0-claude-review.md) | 未记录 | P0-B 卡片所列 | 本地提交，待同步 / 原始交接 NOT-RECORDED | [P0](../work-packages/P0.md) |
| wp-c | P0 门禁 / Codex 专项 | [P0](../work-packages/P0.md) | [实际派发 v001](../work-packages/p0-claude-review.md) | 未记录 | P0-C 卡片所列 | 本地提交，待同步 / 原始交接 NOT-RECORDED | [P0](../work-packages/P0.md) |
| source | 原文导入 / Codex 专项 | [工作包](../work-packages/source.md) | [Claude v001 第3节](../work-packages/continuation-claude-v001.md) | 本次 GPT-6.1 Terra / high | SOURCE 卡片所列 | G3 ACCEPT / [交接](handoffs/source-g3.md) | [工作包](../work-packages/source.md) |
| agent-resume | 恢复 / Codex 专项 | [工作包](../work-packages/agent-resume.md) | [Claude v001 第4节](../work-packages/continuation-claude-v001.md) | 本次 GPT-6.1 Terra / high | R 卡片所列 | R2 交审 / [交接](handoffs/agent-resume-r2.md) | [恢复](RESUME.md) |
| oss-1 | 项目调研 / Codex 专项 | [定义](oss-scout.md) | [Claude OSS v001](prompts/p1-oss.v001.md)；[实际派发解释](../work-packages/p1-claude-review.md) | 本次 GPT-6.1 Terra / high / fork none | p1-oss-research.md、handoffs/p1-oss.md | G2 DONE、独立G3 ACCEPT；/root/p1_oss_terra 已交付；[交接](handoffs/p1-oss.md) | [G1记录](../work-packages/p1-claude-review.md) |
| p1-contract-proposal | P1-0 提案 / Codex 专项 | [本包文档角色](../work-packages/p1-claude-review.md) | [Claude v002](prompts/p1-contract.v002.md)；[实际上下文](prompts/p1-contract-dispatch.v001.md) | 本次 Terra / high / fork none | 本包四份提案/交接文档 | G2 DONE、文档G3 ACCEPT；/root/p1_contract_terra 已交付；[交接](handoffs/p1-contract.md)；业务 G4 PENDING | [G1记录](../work-packages/p1-claude-review.md) |
| p1-review | P1 独立审查 / Codex 专项 | [定义](reviewer.md) | [Claude v001](prompts/p1-review.v001.md)；[实际派发](prompts/p1-dispatch-log.v001.md) | 本次 Terra / high / fork none | handoffs/p1-review.md | 档案 PASS、OSS 与 P1-0文档 G3 ACCEPT；/root/p1_review_terra 已完成；[交接](handoffs/p1-review.md) | [G1记录](../work-packages/p1-claude-review.md) |

本次运行会话映射：`/root/resume_terra` → agent-resume；`/root/source_terra` → source；`/root/review_terra` → SOURCE 独立审查，均 GPT-6.1 Terra / high。会话标识仅作追踪，不作为恢复依赖。

原始 Claude 提示词摘录见 [提示词库](prompts/agent-resume.v001.md)，实际派发内容及总设计师审查调整以 [R2 交接](handoffs/agent-resume-r2.md) 和 [P0 派发记录](../work-packages/p0-claude-review.md) 为准，不能与原文混称。
