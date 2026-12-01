# P8 S1 归档审计交接

实现 `experiments/calibration/s1_audit.py`：先核验源 manifest 与 index 字节哈希，检查运行库存、配置、18 个有序身份及规范路径；重建全部格并比较原始链接内容，复验初排和事件重放、54 行和各负载状态。预算中断事件只重放已扫描前缀，不将未完成枚举当成证明。审计不执行求解。

`uv run --python 3.11 --group dev python -m pytest tests/test_s1_audit.py -q`：2 passed；`uv run --python 3.11 --group dev ruff check experiments/calibration/s1_audit.py tests/test_s1_audit.py`：通过。系统 Python 3.14 缺少 ortools，项目 uv 环境通过。

真实覆盖档案尚待运行完成后端到端核验；基准求解结果作为存档证据验证，不重新求解。预算中断的发生时刻不能由归档独立重建，仅验证前缀和计数。

真实归档审计：`$env:PYTHONPATH='src'; uv run --python 3.11 --group dev python -m experiments.calibration.s1_audit --s0-cases-run artifacts/runs/experiment/p8-calibration-s0/20261201-014417_4f3bacc_build --coverage-run artifacts/runs/experiment/p8-calibration-s1-coverage/20261201-023427_40b7f50_build`，退出 0。18 格、54 行：80 档 ACCEPTED 24、CLASS_HIT_NO_WITNESS 1、CLASS_HIT_EVENT_CERT_INFEASIBLE 2；95 档 NOT_APPLICABLE_INIT 15、ACCEPTED 4、CLASS_HIT_NO_WITNESS 1、CLASS_PROVEN_NONRECOVERABLE_CONDITIONAL 5、CLASS_HIT_EVENT_CERT_INFEASIBLE 2。覆盖 manifest SHA256 `d3bad6f5a0a14fa3caff813d413fc9ab164db9e915f22cd401089d3f99336c86`。集合字段按模型语义比较，归档链接仍按原字节 SHA256 检验。

最终测试路径 `tests/experiments/calibration/test_s1_audit.py`：pytest 2 passed；两个文件 scoped Ruff 与 `mypy --strict` 通过。总设计师另以 PYTHONHASHSEED=77 对真实归档审计通过。
