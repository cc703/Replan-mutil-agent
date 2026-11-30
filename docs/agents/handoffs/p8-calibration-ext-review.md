# P8-CAL-EXT 独立 G3 审查

结论：**REWORK**。范围限 G1 两项；不评价 S0–S2、完整实验或新业务规则。审查角色实际 gpt-6.1-terra/high/fork_turns=none，依据冻结派发 v001、两份实施交接、工作包与实际历史运行；本审查不调用求解器、仿真器或 LLM。

## 阻断问题

1. **P1：字节重放不作为验收条件。** `experiments/calibration/audit.py` 的 `check_scale` 只返回 `instance_reconstructed_bytes_equal`；即使为 false，`audit` 和 CLI 仍完成。复制运行后仅在 `s-instance.json` 末尾添加 JSON 合法空白，实际得到 `whitespace: False`，审计仍成功。G1 明确对三个已保存 seed 0 输入要求逐字节比较；报告值不能替代通过条件。须使三者字节不符拒绝，并考虑跨进程集合序列化顺序，不能依赖偶然哈希种子。
2. **P1：方法来源路径不匹配未拒绝。** `methods.py` 固定读取构造 run，审计只检查脚本与其 manifest 中自报的哈希，未核实其来源路径与选定的构造 run 关联。在复制的运行中将脚本来源替换为不存在的 `20261130-999999_4339915_construct`，相应更新 manifest 的脚本哈希后，审计仍返回 33 行成功。即使所有数据语义相同，也不能把声明的来源路径不一致报告为匹配。应检查已记录来源与所审构造运行一致，或明确可靠的等价来源约束；此项不声称自报哈希能抵抗脚本和 manifest 同时恶意替换。

复现：`$env:PYTHONPATH='src;.'; .venv/Scripts/python.exe artifacts/tmp/g3-probe.py`，输出 `whitespace: False` 与 `wrong provenance accepted: 33`。探针只修改 `artifacts/tmp/g3-cal-ext` 内复制品，未更改历史运行。

## 已完成检查

- CLI 使用派发的两条真实路径成功，报告 `artifacts/runs/experiment/e1-e2-calibration-audit/20261130-073044_6ee89a6_replay/report.json`。源码逐项检查三个规模、九个事件、33 行及九组 B2–M 对应 Case、基准和 Validator；这是当前实现自检证据，不消除上述阻断。
- 独立逐槽计数设备开放容量和处理量：S 150/250，M 480/800，L 1200/2000。命令 `$env:PYTHONPATH='src;.'; .venv/Scripts/python.exe artifacts/tmp/g3-capacity.py`。
- 独立枚举两人员、两技能、每人员两槽禁用组合及两任务技能，共 1024 例，穷举人员与时间分配：306 例可行，718 例人员证书，无可行例被误判。命令 `$env:PYTHONPATH='src;.'; .venv/Scripts/python.exe artifacts/tmp/g3-person.py`。
- `.venv/Scripts/python.exe -m pytest tests/experiments/calibration -q`：16 passed；覆盖 20 设备真子集、512 种 Hall 子集枚举、逐槽传播、无授权 NEGOTIABLE deadline、缺失证据和越界路径。人员资格和禁用窗计算经源码检查：按技能过滤、可用槽取禁用区间并集的补集；放松未发现证书不代表可行。传播无授权上下文，因此未授权 NEGOTIABLE 按原截止检查；循环为 unknown。
- `Run.manifest` / `read_manifest` 校验运行目录、config SHA 和路径链；历史方法 manifest 的 inputs 为空，方法脚本提供实际来源路径。两份历史 config 并不相同，不能要求它们字节相同。存档脚本未执行。根级检查由总设计师执行。

## 限制与建议

上述独立人员枚举仅覆盖两个单位任务和两槽，不证明所有实例。审计测试依赖本机 ignored 历史运行，干净环境中会跳过，建议添加 ArtifactStore 合成夹具覆盖状态、路径和篡改拒绝；真实历史 CLI 仍另行保留。历史哈希不是外部签名，不能证明脚本和 manifest 同时被更换时的真实来源。上述两项修复后须重新 G3；不要据此宣称完整 S0–S2 已通过。


## G3 定向复验（2026-11-30）

**结论：ACCEPT，限本次 G1 两项。** 首轮 REWORK 和证据保留如上，两项阻断已关闭；不代表 S0–S2 或后续正式实验通过。

- 复制两份历史运行到 `artifacts/tmp/g3-retest`，先将方法归档中的字面量 Path 指向复制的构造运行并同步脚本 SHA，基线 audit 成功，3/9/33/9。再分别追加实例 JSON 合法空白、将方法来源改为不存在的路径并同步 SHA，分别抛出 `instance byte mismatch`、`archived source does not match construct run`。命令 `$env:PYTHONPATH='src;.'; $env:PYTHONHASHSEED='1'; .venv/Scripts/python.exe artifacts/tmp/g3-retest.py`。原历史文件未改动。
- 同种环境执行冻结派发的真实 CLI，得到 `artifacts/runs/experiment/e1-e2-calibration-audit/20261130-073544_6ee89a6_replay/report.json`。报告 3 规模、9 事件、33 方法、9 有效 B2–M 配对；逐规模各 3 事件、11 方法和 3 配对，三份字节匹配均 true；记录 59 个原始证据哈希及两份 manifest 哈希。CLI 对不在规定 runs 布局的路径返回退出码 1。
- 在系统临时目录运行绝对路径下 `test_audit.py` 与 `test_records.py`，`PYTHONHASHSEED=7`、绝对 `PYTHONPATH`，7 passed、无跳过；合成 ArtifactStore 夹具不依赖历史运行。源码审阅确认 AST 仅读唯一顶层 `src=Path(字符串字面量)`、拒绝其他表达式及来源不符，同一构造和方法运行的 Git commit 必须相同；当前仓库 HEAD 为 `6ee89a6c65a211fbc88fac21b0cd041def252b0e`，历史两运行 commit 为另行记录的 `4339915...`，不会误认当前 HEAD 为历史版本。方法记录要求 offline，配对计数仅在每事件三方法有效且同 Case 后累加。
- 沿用首轮资源边界实证。来源哈希非外部签名，无法证实脚本与 manifest 同时恶意替换的真实性；真实实跑范围为 seed 0。统一根级检查和 Git 同步由总设计师负责。
