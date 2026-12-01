# P8 S1 实际派发 v001

2026-12-01 · 基线 `40b7f50` · `D:\Default\Replan-mutil agent`。来源为 Claude Sonnet 5.5 Medium 的 S1 回复与总设计师 G1 工程细化。各实施专项与唯一独立审查的实际配置为 `gpt-6.1-terra/high/fork_turns=none`。不可用即报告。各角色仅读已验收源码、S0 及过去的产物。写入范围以本文件为准，文档记录真实命令和限制。禁止提交、推送、改 Git、加依赖、写入 `docs/results`、修改生产行为、进入 S2 或正式矩阵。

## 共同前言

先读 `AGENTS.md`、工程规范、本工作包、ADR 0008 和前轮 `p8-calibration-s0.md`，核验三份设计原文。用户要求验证两个更高负载档。原 S0 档案为 `artifacts/runs/experiment/p8-calibration-s0/20261201-014417_4f3bacc_build`，已验方法档案为 `artifacts/runs/experiment/p8-calibration-s0-methods/20261201-015318_4f3bacc_methods`。S1 源选择以显式 `--s0-cases-run` 为准。分别使用 S/M/L、seed 0/1/2、目标 80/95 百分数、紧度 0.25。目标和容差使用 Fraction，处理利用率为 `W_proc/C_net`，闭合 ±1 个百分点，另报含准备的占用利用率。18 格及每格三档共 54 行按固定顺序记录，未决、预算用尽、证明不足分别记录。方法 `NOT_RUN` 仅表示本包用于覆盖诊断。

原始约束假设须按本批输入核对。单位设备容量与单位任务需求，全部 PENDING 且 now=0，工期至少三槽，任务仅兼容一个已知设备，setup 为校验器使用的固定规则。当 `W_occ_min > C_max` 时证明允许的容量中没有初排。每个严重度按待执行总数和现有 `direct_affected` 口径。某档最小命中数为 h。对每台设备，以兼容数不足 h 或 `C_max - W_occ_min < L_min` 排除，其中 h=1 时 L_min=1，h≥2 时为 2 加兼容任务最小 h−2 个处理时长之和。只有每台设备均排除才给整个该档的条件性证明。精确证据记录前提、窗口并集、容量区间、占用和各设备界。95 档预检查预计 5 个初排证书，九个重度类条件性证书。五个初排不可行格的重度行仍按 `NOT_APPLICABLE_INIT`，保留静态证书字段。通过必要条件不表示可行。

目录和哈希统一按 ArtifactStore。总设计师独占 `experiments/calibration/s1_config.py`、`s1_records.py`、`experiments/configs/calibration/s1_v1.yaml` 和 `test_s1_config.py`，记录 G0–G5。共享接口 `S1Config` 的 `preregistered(config)` 按目标、规模、种子顺序返回 `(scale, seed, target)`，`cell_id(scale, seed, target)` 为 `s-0-u80` 形式。其他字段 `scales,seeds,targets,tolerance_points,tightness,capacity_attempts,candidate_limit,solver_seconds,workers,max_wall_minutes`。`S1Cell` 含 `case_id,source_case_id,scale,seed,target,status,bounds,selected_capacity,instance,reference,alternate,regions,attempts,reserved_hot_tasks`。`load_donors(root, path)` 返回供体运行、manifest/index SHA、九个 `(scale,seed)` 映射到的 `S0CaseRecord`。标准哈希 `sha256_file(path)` 与 `read_evidence(run, path, sha)` 拒绝未登记、越界及内容不匹配的文件。具体 API 在上述文件冻结。

## A 纯容量证据与构造

`/root/s1_construct` 独占 `s1_bounds.py`、`s1_capacity.py`、`s1_cells.py`、`test_s1_bounds.py`、`test_s1_capacity.py` 与 `docs/agents/handoffs/p8-calibration-s1-construct.md`。公开 `build_cell(donor: S0CaseRecord, target: int, config: S1Config) -> S1Cell`，全程无 IO、无求解。`bounds` 使用 `work,occupancy,c_lo,c_hi,initial_infeasible,class_bounds`，每级 `class_bounds[level]` 提供 `proved,min_hits,devices` 和可重算数值。按闭区间 `[ceil(W/(t+tol)),floor(W/(t-tol))]`，先剔除低于占用下界的 C，再按 `(|C-W/t|, -C)` 保留最近六项。重度最小 h 个最大热点占用之和作为备用上界，在这六项中先尝试足以留出该上界的容量，其余再用原顺序尝试；每个容量只试一次。固定热点唯一兼容和参考计划。按参考计划执行顺序从结尾取最长可放的连续后缀，将这些分配替换成供体备用方案的同任务分配得到 `alternate`，两计划均独立验。用 `s0_calendar.calibrated_calendar` 叠加关闭，设备开放集合只缩小，保留原日历与人员，截止与视野不变。记录阻塞、成功容量及选择理由。使用独立小实例暴力窗口核对容量损失下界，测闭区间、严格 30%、初排证书及不变性。单测无需本机实测档案，真实九个供体可另跑只读探针。

## B 真实初排、事件与归档

`/root/s1_run` 独占 `s1_classify.py`、`s1_build.py`、`test_s1_classify.py`、`test_s1_pipeline.py`、`test_s1_cli.py`、`docs/agents/handoffs/p8-calibration-s1-run.md`。先完成所有纯构造格的序列化，再用 `certify_baseline` 对 `CONSTRUCTED` 格各调用一次 10 秒、8 workers、同 seed 的现有初排。求解输入只含 `Instance`，与内部独立参考矛盾的 INFEASIBLE 或失效校验须报告。对有真实有效基准的格，使用 `s0_events.candidates` 的同排序同区域候选、`matches` 和 `direct_affected`，每档最多 50000。每个窗口可用事前开放槽的实际损失给局部容量证据。若两个参考见证的设备占用（含 setup）均与窗口冲突，可先精确拒绝，再使用 `_post` 及正确恢复见证的 parent ID 做正式 Validator。只保存候选计数与必要的拒绝示例，保留首个有效候选。条件性证明的档用同枚举和容量自检，若有接受或任何实际损失未达到声称的下界则停线。标清 `NOT_APPLICABLE_INIT`、`CLASS_PROVEN_NONRECOVERABLE_CONDITIONAL`、`CLASS_NOT_HIT`、`CLASS_HIT_EVENT_CERT_INFEASIBLE`、`CLASS_HIT_NO_WITNESS`、`ACCEPTED` 及 `BUDGET_EXHAUSTED`。仅对枚举内经过证书的事件解释局部失败。覆盖阶段墙钟最多 180 分钟。无任何比较方法调用。

入口 `python -m experiments.calibration.s1_build --s0-cases-run <path> --config experiments/configs/calibration/s1_v1.yaml [--dry-run]`。运行名 `p8-calibration-s1-coverage`，metadata `s0_manifest_sha256,s0_index_sha256`，inputs 记录供体相对 artifact 根路径。`coverage/index.json` 为 `{schema_version:1,cells:[{case_id,cell:{path,sha256},outcome:{path,sha256}}]}`；格文件为 `S1Cell` JSON，结果为 `{case_id,initial:{status,result,validation},events:{light:...,medium:...,heavy:...}}`，事件行至少包含 `status,methods_status,method_reason,scanned,matched,capacity_rejected`；成功行含实际 `event,hit,waiting,witness,witness_route,validation`。另存 54 行 `coverage/rows.json`，每行含 `case_id,scale,seed,target,severity` 和该档事件字段。与审计协调确认字段名，不覆盖原档案。

## C 归档审计

`/root/s1_audit` 独占 `s1_audit.py`、`test_s1_audit.py`、`docs/agents/handoffs/p8-calibration-s1-audit.md`。从显式 `--s0-cases-run` 和 `--coverage-run` 读取冻结配置、来源原字节、每个登记链接和全部格、档位。确定性重推纯构造和证书，重验初排、实际事件、恢复见证和证书前提，再复算候选结果与全部分母。审计不调用求解器、LLM、在线服务，不通过对未决赋值来补分母。核对原任务、人员与容量，拒绝内容、链接、基准关联、事件、见证、证书、配置或缺行的篡改，合成测试无需实测档案。统计 18 格、54 行和各负载的状态，不把本轮当正式研究结果。结果输出 JSON。

## 独立 G3

唯一审查员只写 `docs/agents/handoffs/p8-calibration-s1-review.md`。从真实 S0 与 S1 运行独立重算 18 格的工期、setup、容量、兼容数、阈值和每台设备界，至少 60 个小实例穷举验证证书成立不会误判。核对实际 54 行和全部存档计划，使用真实初排，以正确上下文独立 validate 所有接受见证，关注端点、父计划、原任务与设备日历。独立探测来源或字节篡改、缺行和假证书，检查未决与证明是否混同，找出业务或评估口径是否越界。报告 ACCEPT、REWORK 或 ESCALATE，记录真实命令和范围。不重新求解，不跑 root 的统一检查。
