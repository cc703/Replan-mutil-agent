# RePlan 工作台界面与只读演示

2026-12-30。本地前端专项，基于集成分支 07de9d5。完成八个原路由的页面更新，保持调度服务、实验配置、数据契约以及 L1、L2 权限边界。前端检查和独立复核通过。2027-01-01 复验 15 项单元测试、4 项浏览器测试及生产构建，均通过。按工作包提交，远端核验回执见项目进度。

## 运行

在已安装项目依赖的 apps/frontend 中运行 `npm run dev`，打开控制台显示的地址。进入 `/plan?preview=1` 访问示例实验室。正式模式运行方式见 [README](../../README.md) 的 P7 部分。可在实验室选择器进入只读示例，点顶部只读示例的关闭按钮返回。首次无选择且服务离线时展示带标记的示例，已有选择时保留错误提示。

示例由固定的五台仪器、十七项任务及一个维护窗口构成。点仪器筛选，点色块看任务，点时间轴或用方向键改变回放时间。工作台和版本页用静态对比说明维护冲突。它们不产生真实作业，不出具校验证据，不接入物理设备，也不能替代 P9 仿真和正式实验。

## 检查

- 方案、角色与边界见 [temp v001](../agents/prompts/workbench-visual-temp-plan.v001.md)、[实施交接](../agents/handoffs/workbench-visual-implementation.md) 和 [独立审查](../agents/handoffs/workbench-visual-review.md)。G0/G1 通过，G2 前端自检完成，G3 通过，G4 无业务裁决，G5 按当轮交付核验。
- 前端目录执行 `npm run lint`、`npm test`、`npm run build`。连接本地 Vite 后运行 `npx playwright test tests/visual.spec.ts --output=../../artifacts/tmp/visual/playwright`。可通过 P7_CHROMIUM_PATH 选用已有的 Chromium 可执行文件。浏览器用例拦截 API，未对真实数据库写入。
- 15 项单元测试、4 项前端浏览器测试通过。另以仓库 initial 与 replan-ok 样例驱动页面，依次核对导入、初排、L2 提交、停机 L1、重排 L2 和版本 v2。真实 Spring/PostgreSQL 端到端未验。生产构建保留时间线依赖大块提示。
- 目录、导入边界及原文检查通过。系统 pytest 临时目录不可写，换用独立 --basetemp 后，1322 项通过、1 项跳过。现有未提交的实验基线代码仍有 Ruff、格式及 mypy 问题，全仓检查未通过。未将这些文件纳入本次前端工作。
