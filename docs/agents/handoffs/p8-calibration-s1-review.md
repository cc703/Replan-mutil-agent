# P8 S1 独立 G3 审查

结论：**ACCEPT**，范围限于覆盖诊断，不构成正式方法比较或 S2 授权。审查员实际配置 gpt-6.1-terra/high，fork_turns=none。源 S0 和 S1 档案只读，未重新求解。

独立脚本 `artifacts/tmp/s1_independent_review.py` 从指定 S0 的九个供体和 S1 的 18 个存档格重算工期、固定 setup、闭区间、三个阈值及每台设备的兼容数、排序工期、损失界和排除条件；所有相符。对 243 个不同小实例穷举全部整数窗口，验证命中任务的开放槽损失不低于相应界。五个 95% 初排不可行格的占用严格超过容量上界；条件性证明的含义依赖存档列明的单位容量、唯一兼容、任务状态与时长等前提，不推断未覆盖场景。

对 13 个实际初排及 26 个构造参考计划运行独立 Validator；对 28 个存档接受见证重新计算实际 hit 与严重度、核对 parent ID，并用真实初排、事件产生的 post 实例与上下文验证，全部通过。13 个构造实例除日历外的字段与供体一致；独立逐槽核对原关闭槽均仍关闭，实际开放容量和处理利用率处于冻结区间。未构造的五格无实例可作上述验证。

归档审计在不求解情况下重放事件、验证存档链接和 54 行；结果 80% 为 24 ACCEPTED、2 局部窗口容量证书、1 未取得见证；95% 为 15 初排不适用、4 ACCEPTED、5 条件性类证书、2 局部窗口证书、1 未取得见证。95% 五个无初排格的重度静态证书保留在格内，不误称为事件恢复结果。审计重放检查全部方法为 NOT_RUN；未决与证明未混同。条件性类证书有四条重度及一条中度；另五条无初排重度仅为静态证明。

定向探针 `artifacts/tmp/s1_review_tamper.py` 检查缺行、缺格及错误内容哈希均被拒绝，并以独立逐字段比较识别伪造损失界；此探针没有修改正式档案或模拟攻击者重写整个 manifest。审计对链接内容保留原字节哈希，构造记录用类型语义比较以容许集合序列化顺序差异。预算终止时刻本身不能由存档重建，本批结论不依赖其成为证明。

实际命令与结果：

- `python tools/verify_source.py`：三份原文完整性通过。
- 设置 `PYTHONPATH=src;.` 后，`uv run --python 3.11 --group dev python artifacts/tmp/s1_independent_review.py`：18 格、13 基准、28 见证、243 小实例通过。
- 同环境运行 `artifacts/tmp/s1_review_calendar.py`：13 个日历通过。
- 同环境运行 `artifacts/tmp/s1_review_tamper.py`：缺行、缺格、错误哈希拒绝及假界对照通过。
- 同环境运行 `python -m experiments.calibration.s1_audit --s0-cases-run artifacts/runs/experiment/p8-calibration-s0/20261201-014417_4f3bacc_build --coverage-run artifacts/runs/experiment/p8-calibration-s1-coverage/20261201-023427_40b7f50_build`：18 格、54 行通过，S1 manifest SHA-256 `d3bad6f5a0a14fa3caff813d413fc9ab164db9e915f22cd401089d3f99336c86`。首次未设置 PYTHONPATH 时导入失败，设置后通过。
