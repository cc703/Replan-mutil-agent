# P8-CAL-EXT 历史重放实施交接

状态：实施和定向验证完成，待总设计师 G2 与独立 G3；未修改 Git、求解或访问 LLM。

- `construct.py` 为历史 seed 0 S/M/L 的无 IO、无求解纯构造；实例及参考/备用计划与历史 JSON 模型相等。最新进程内三份实例原始序列化字节也相等，但集合顺序受进程影响，报告分别记录语义哈希、原始文件 SHA-256 及实际字节比较结果，不把逐字节结果外推到其他进程。
- `records.py` 通过原始 Case、MethodResult 重算 Validator 和 ResultRow，比较完整行，拒绝无效计划。
- `audit.py` 的 `audit(root, cases, methods)` 验证显式路径处于 ArtifactStore root、路径链、manifest、配置及脚本哈希和精确文件覆盖，construct 的 partial 只在规定三组文件全部存在时接受。重构实例与见证、检查历史 OPTIMAL 基准和独立验证；按历史基准重现九个事件、核对影响强度与恢复见证；将全部 33 条保存 Case 与从构造/基准/事件重新得到的 Case 比较并复算行和计划有效性，检查三方法相同输入及 9 组有效 B2–M 配对。输出原始文件与 manifest 哈希、实例、基准、事件和方法计划语义哈希。使用 ArtifactStore 保存单独报告。方法耗时来自原记录，未尝试重新测量。
- 定向测试包含三规模构造与见证、真实运行复制到 tmp 后审计、篡改指标、缺失 partial 证据和越界路径。测试数据来自历史 artifacts；若缺失会跳过历史数据测试，不能将跳过视为实证通过。

实际验证（PowerShell，设置 `$env:PYTHONPATH='src;.'`）：

- `python tools/verify_source.py`：通过。
- `.venv/Scripts/python.exe -m pytest tests/experiments/calibration/test_audit.py tests/experiments/calibration/test_records.py -q`：7 passed。
- `.venv/Scripts/python.exe -m mypy experiments/calibration/audit.py experiments/calibration/records.py experiments/calibration/construct.py`：通过。
- `.venv/Scripts/python.exe -m ruff check experiments/calibration/audit.py experiments/calibration/records.py experiments/calibration/construct.py tests/experiments/calibration/test_audit.py tests/experiments/calibration/test_records.py`：通过。
- `.venv/Scripts/python.exe -m experiments.calibration.audit --pilot-cases-run artifacts/runs/experiment/e1-e2-calibration-pilot/20261130-024450_4339915_construct --pilot-methods-run artifacts/runs/experiment/e1-e2-calibration-pilot/20261130-024502_4339915_methods`：完成；报告 `artifacts/runs/experiment/e1-e2-calibration-audit/20261130-072459_6ee89a6_replay/report.json`，33 条方法、9 事件；本次三个实例字节比较均为 true。

限制：这些哈希记录本次读取的字节和内部关联，不是外部签名；源文件与 manifest 同时被有意替换时不能提供密码学来源证明。上述测试和实跑只覆盖历史 seed 0，不代表新种子或重新求解的复现。完整项目统一检查由总设计师执行；当前 `construct` 和 `check_scale` 较长，请 G2 对照工程可读性要求审查。

## G3 返工（2026-11-30）

上述初版关于字节差异仅报告的描述已被本节替代：现在三份历史实例逐字节不一致即抛出异常，CLI 非零退出。独立 G3 指出历史范围内集合均为空或单元素；仍记录原始字节摘要和语义哈希。方法脚本以 AST 检查唯一顶层 `src=Path(<字符串字面量>)`，不执行脚本；必须与显式传入的构造运行相同，两个 manifest 的 Git commit 也必须相同。所有方法行要求 `source=offline`。报告按实际有效事件计数 B2–M 配对数。

测试已改为在 `tmp_path` 中通过 ArtifactStore 合成独立运行，不依赖工作树中的历史产物，不设跳过。覆盖正常来源、脚本合法哈希但错误来源、Git commit 不符、状态与缺失、越界路径、实例空白篡改、指标和 source 篡改、非有限 JSON。`PYTHONPATH=src;.` 和 `PYTHONHASHSEED=1` 下，定向 pytest 为 7 passed；对 audit、records、construct 运行 mypy 通过；五个涉及代码和测试文件的 ruff check 与 format --check 均通过。

实跑同上 CLI，在 `PYTHONHASHSEED=1` 下得到 `artifacts/runs/experiment/e1-e2-calibration-audit/20261130-073421_6ee89a6_replay/report.json`：实例字节比对均 true，33 方法行、9 事件、9 组有效 B2–M 配对。仍需 G3 复验；全项目检查由总设计师执行。`check_scale` 仍较长，本次仅提取了独立的字节与来源检查，避免改动审计逻辑。
