# 受控校准旧坐标重建

本机没有旧工作包列出的四份运行归档。以下均为新执行的重建，未把其他机器的运行编号、求解结果或手工计数补成输入。主控在 `artifacts/tmp/clean-p8` 独立检出提交 `07de9d5b8fd50c7c26c2d03f51aed55c0959881a`，使用项目 Python 环境。每份 manifest 的 Git 提交都与上述一致，dirty 为 false，status 为 completed。新结果在独立副本的 `artifacts/runs/experiment` 下。此处登记工程审计，未发布论文结论。

| 阶段 | 运行目录 | manifest SHA-256 |
| --- | --- | --- |
| S0 构造 | p8-calibration-s0/20261230-083401_07de9d5_build | e4108e6bc62f217fa19a10d7164392d5550c8269a879c7645ee34416ddde73c6 |
| S0 认证 | p8-calibration-s0-certify/20261230-083407_07de9d5_certify | eb804eb85cfed4ea23f336e419ddee3cc555c9e669df3b4f638c49cd101f865d |
| S1 覆盖 | p8-calibration-s1-coverage/20261230-083532_07de9d5_build | 3ec8f9e2b034cde49bbb3b6a48ecce444128130f454f0f48ea9f4e6b64e6b5bb |
| S2 覆盖 | p8-calibration-s2-coverage/20261230-083635_07de9d5_build | d0472e0592c83011732696d9e27ce2d315f5779c79b39d55f6c940d90db0073b |
| S2 审计 | p8-calibration-s2-audit/20261230-083923_07de9d5_audit | c584ed53be7b5af9d4d7e2c80c799389f6ad61d5e75eaded45f7ce7f80972165 |

## 实际步骤

按 [v001 中包 B 的 PowerShell 命令](../prompts/research-continuation-temp.v001.md) 在独立副本运行。先校验设计原文并用 `s0_build --dry-run` 确认 36 格，再依次执行 `s0_build`、`s0_certify`、`s0_audit`、`s1_build`、`s1_audit`、`s2_build`、`s2_audit`。逐步检查返回码和 manifest，使用每一步实际返回的新目录。运行参数由各 manifest 的 command 和 config 留存，配置未调参。三个审计返回码为 0，标准输出存于主工作区 `artifacts/tmp/s0_audit-rebuilt.txt`、`s1_audit-rebuilt.txt`、`s2_audit-rebuilt.txt`。后续驱动在消费前对所有来源再次完整审计。

| 主线部分 | 注册格 | 认证初排 | 事件占位 | 有恢复见证 |
| --- | ---: | ---: | ---: | ---: |
| S0，仅 R3 | 9 | 9 | 27 | 27 |
| S1，80% 和 95% | 18 | 13 | 54 | 28 |
| S2，60% 和 80% | 36 | 36 | 108 | 91 |
| 合计 | 63 | 58 | 189 | 146 |

S0 另 27 个资源诊断格单独保留。5 个初排有容量不足证据，导致 15 个事件不适用。其余未获见证的 28 个占位中，15 个没有找到见证，8 个取得特定窗口的不可恢复证明，5 个为带前提的整类不可恢复证明。以上为状态数量，不能把 146/189 写成事件后恢复率。

S0 构造和认证的 manifest 时间差分别约 3.9 秒和 47.3 秒，S1 与 S2 构造分别约 19.2 秒、68.5 秒。这些差值不含各独立审计的全部时间。预检、进程启动、重放和磁盘操作需另计。8 线程 CP-SAT 不保证与历史初排及事件哈希一致。四份来源路径通过显式 YAML 传参，迁移计算机时必须跟随归档提供相应路径，不能把临时目录当成随代码提交的输入。
