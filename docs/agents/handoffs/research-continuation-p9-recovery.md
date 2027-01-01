# 虚拟实验室恢复记录

恢复范围已核对，功能集成处于 REWORK。2026-12-30 在独立的 `artifacts/tmp/recovered-p9` 本地检出 `07de9d5b8fd50c7c26c2d03f51aed55c0959881a`。未覆盖主工作区工作台或其他未提交文件。旧 Git 对象及备份中未确认 P9 的完整提交，恢复来源为项目下“确认对标项目”会话末轮及同期 facts、bridge、screen、vlab_review 记录。来源可定位到工作包预检与 Claude 第 112 条回复的旧归档片段，未能证明当时完成独立 G3。

## 候选构成与完整性

- 33 个文件取自有记录的文本变更，包括 Python 服务与测试、Spring 端、迁移、前端、契约说明、工作卡、提示词与端到端脚本。静态提取补丁和字面字符串编辑，核对重复出现的内容与上下文，未直接执行旧对话中的命令。旧前端还原后因缺少 Preview 类型修改无法构建，已从 screen 的同次文件写入恢复冲突和松弛字段类型。原提示词可拼回 442 行、34,655 字节，原先记载的截断仍保留。
- 本机从恢复后的服务另行生成 OpenAPI 和 6 份 HTTP 示例。实际返回依次为 facts 200、NO_IMPACT 200、CONFLICT 200、UNKNOWN 200、错误请求 400 和 INFEASIBLE 200。没有冒充旧机器原件。
- 本地 `artifacts/tmp/p9-recovery-v1/file-hashes.json` 记录候选文件路径、字节数、来源类别与 SHA-256，清单摘要 `7b41562b911d0169bcd330212347a3d8067ceee9f70b159886a962ef5b038b5e`。重新逐文件核对大小与 SHA-256，40 个路径唯一且全部匹配。该校验能验证此次恢复结果，不能反推原磁盘所有字节。
- `artifacts/tmp/p9-recovery-v1/p9-recovered.patch` 摘要为 `e6225415161d846a577b2deffb7e1ac05ab4a1e657efc892a8e7ffd5af01a7bc`。使用独立临时索引生成，已在干净基线运行 `git apply --check --whitespace=nowarn`。仅存本地，未经确认不能整体应用到已改版的工作台。

## 验证与下一步

在独立副本用 Python 3.11 环境和 `PYTHONPATH=src;.` 运行 `python -m pytest -q tests/service`，52 项通过、1 个兼容性警告。前端 `npm test` 15 项通过，补回原类型编辑后 `npm run build` 通过。以本机 Chrome 和端口 5283 运行了一个 Playwright 模拟接口用例，覆盖单步推进、预览和 L1。Python Ruff check 通过，旧测试文件需格式化，旧缓存函数在 mypy 有一处 no-any-return。以上都是隔离副本的结果。

用 IntelliJ 附带的 Maven 运行 `mvn -o -B -ntp -f apps/backend/pom.xml test`，本机缓存缺少锁定的 Spring Boot 3.5.8 父 POM，解析阶段即停止。未改变依赖版本。未验证真实 PostgreSQL 事务、回滚、重启恢复、并发、完整 L1/L2 或真实三层联调。

[独立审查](research-continuation-p9-review.md) 记录失败作业解冻、预览预算绑定、时钟单调性、候选证据绑定、已有故障日历与模拟状态等问题。恢复副本保持原状。后续按原合同单独立项修复，先做数据和事务负例，再把经验证的业务入口接到新界面。工作台当前只读演示继续与实际会话隔离。
