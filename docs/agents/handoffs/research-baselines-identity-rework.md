# 历史构造身份 R2 返工交接

日期：2026-12-30。按 root 通过的 temp v001 第4节实施，保留 constructive_v1 研究族；未修改旧运行、外联、Git 写入或启动810和方法矩阵。R1 owner 确认不依赖 Plan ID 的格式，只要求 snapshot/base 一致；已通知源码冻结供旧档 E3 复验。

## 变更

- `feasible_contracts.py` 统一指纹（规模小写、连续数转 float）和规范 JSON SHA-256；Plan ID 为 `constructive_v1.plan_v2.<sha256>`，包含完整指纹、accepted attempt、identity_version=2 与 stream_version=1；运行目录、方法、预算等不参与。失败构造也记录身份版本与指纹，但无 Plan ID 或 accepted attempt。
- `feasible.py` 增加默认100的 event_search_limit 身份参数，不进入随机流；`baseline_audit.py` 显式传配置值。元数据记录身份输入、最长边数的逐组深度及每边 lag。旧 catalog 入口仍保留，并支持原本规模大小写的键；读取逐次检查索引、内容、路径、fingerprint、validator。缺标记的历史 v1 按原样返回，不冒称 v2；v2 字段缺失、版本非法或 ID 不符拒绝。标记和文件侧车不是签名，若全部身份标志和内容被主动伪造为历史文件，不能认证其真实来源。
- `feasible_events.py` 按原循环顺序 yield 候选并用 islice 限制实际消费，未去重、调整阈值或短窗。测试用构造计数器验证仅创建前7个候选，且与原枚举顺序相同。
- 定向测试补充逐字段身份、跨进程、5/10精确转换和5分钟不可表示、深度/lag oracle、v2篡改并重算索引及侧车仍拒绝、旧格式读取。

## 实际验证

- `.venv/Scripts/python.exe tools/verify_source.py`：全部 PASS。
- `$env:PYTHONPATH='src;.'; .venv/Scripts/python.exe -m pytest tests/experiments/test_feasible_baseline.py tests/experiments/test_feasible_events.py tests/experiments/test_baseline_audit.py tests/experiments/test_cases.py tests/experiments/test_slots.py --basetemp=artifacts/tmp/r2-focused-final3-12030 -o cache_dir=artifacts/tmp/r2cache -q`：28 passed in 3.20s。初次运行由于本次中间重构错误为16 passed、6 failed，修复后上述最终结果通过。
- 白名单5个源码及3个测试的 Ruff check/format 均通过；5个源码 mypy 通过。
- 真实只读目录 `artifacts/runs/experiment/research_feasible/20261230-083407_07de9d5_baseline-audit` 前5个 cell（s, seed 0–4）以旧入口加载、独立验证并用完全相同指纹重新构造：instance、assignments、light/medium/heavy 的 anchor、sequence、failure 均相等，Plan ID 均变化。未对全部810做该差分；ID变化使 base 和依赖内容哈希变化是预期结果。

## root 新档执行入口

在源码冻结后、明确安排资源时，从仓库根目录运行（生成全新 ArtifactStore 目录）：

```powershell
$env:PYTHONPATH='src;.'
$env:GIT_CONFIG_COUNT='1'
$env:GIT_CONFIG_KEY_0='safe.directory'
$env:GIT_CONFIG_VALUE_0=(Get-Location).Path.Replace('\','/')
.venv/Scripts/python.exe -m experiments.baseline_audit --config experiments/configs/experiments/research-feasible.yaml
```

记录打印的目录并作为 `CATALOG_PATH`；以下从新目录逐 cell 校验哈希、身份和 validator，并重建比较实例、分配和三档事件：

```powershell
$env:CATALOG_PATH='<上一步打印的新运行目录>'
@'
import json, os
from pathlib import Path
from experiments.baseline_store import load_baseline
from experiments.feasible import construct_baseline
from experiments.feasible_contracts import BaselineSettings
from experiments.feasible_events import build_event_bundle
from experiments.slots import convert_baseline_plan, convert_slots
from scheduler_core.validate import validate
root = Path(os.environ['CATALOG_PATH'])
index = json.loads((root / 'catalog.json').read_text(encoding='utf-8'))
assert len(index) == 810
for entry in index.values():
    fp = json.loads((root / entry['path']).read_text(encoding='utf-8'))['fingerprint']
    settings = BaselineSettings(strategy='constructive_v1', alignment_minutes=fp['alignment_minutes'], utilization_tolerance=fp['utilization_tolerance'], max_attempts=fp['max_attempts'])
    args = (fp['scale'], fp['utilization'], fp['tightness'], fp['seed'])
    old, bundles = load_baseline(root, *args, settings, fp['decimals'], fp['event_search_limit'])
    new = construct_baseline(*args, settings=settings, decimals=fp['decimals'], event_search_limit=fp['event_search_limit'])
    assert old.instance and old.base and new.instance and new.base
    assert old.metadata['plan_identity_version'] == 2
    assert old.instance == new.instance and old.base == new.base
    assert validate(convert_slots(old.instance, 10), convert_baseline_plan(old.base, 5, 10)).passed
    for severity in ('light', 'medium', 'heavy'):
        rebuilt = build_event_bundle(new.instance, new.base, severity, search_limit=fp['event_search_limit'])
        assert bundles[severity] == rebuilt and rebuilt.anchor and rebuilt.failure is None
print('verified:', len(index), 'cells;', len(index) * 3, 'event bundles')
'@ | .venv/Scripts/python.exe -
```

该脚本要实际执行才可记录通过；同时审查事件边界、覆盖与真实注入，不能仅以脚本无异常声称完整 G1。原 12 案例/828 方法行、自然 E1 黄金及自然回归、810/2430 新证据、完整统一检查均未完成，本子包不代表旧完整 G1 或正式研究通过。
