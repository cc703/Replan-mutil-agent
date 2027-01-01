# 工作台视觉完善 · 独立 G3 审查

结论：**ACCEPT**。未发现阻塞本包交付的问题；本结论限于本次前端视觉与只读预览，不代表真实后端端到端或科研实验通过。按 root G1 细化，首次无已选实验室且服务连接失败时可自动显示带标识的只读示例；已有实验室连接失败不替换为示例。

## 检查与结果

- 检查 v001、G1/G2 和前端 diff：八条原路由、实验室与操作者入口保留；核心确认组件仍由服务预览，L2 仅在 `validation.passed === true` 时可确认；作业 TIMEOUT、INFEASIBLE 分支和未决阻塞保留。NEEDS_REPLAN 不显示计划时间轴。资源和任务仅查询。
- 样例路由使用独立数据，工作台及版本静态演示，导入/对话提交受预览条件保护。请求桩测试验证已有实验室 `alpha` 时进入/退出、跨页面浏览及表单操作期间仅有 `GET /labs`，sessionStorage 中真实实验室未被覆盖，退出后恢复；另验证服务失败和已选实验室场景。
- 在 `apps/frontend` 独立运行：`$env:P7_CHROMIUM_PATH="$env:LOCALAPPDATA/ms-playwright/chromium_headless_shell-1208/chrome-headless-shell-win64/chrome-headless-shell.exe"; node node_modules/@playwright/test/cli.js test tests/visual.spec.ts --output=../../artifacts/tmp/visual/review --reporter=list`，结果 **4 passed (10.6s)**。测试包括 1440、1280、768、390、375 宽度的示例计划页无整页横向溢出、导航及弹窗、真实合同桩 L2 校验失败禁用确认、NEEDS_REPLAN 和服务离线。
- 独立浏览器生成并查看 `artifacts/tmp/visual/review-plan.png`（1440×900 示例计划）、`review-workbench-mobile.png`、`review-resources-mobile.png`（375×812）；参考查看 G2 的 `dialog-mob.png`（合同桩确认弹窗）及手机工作台图。视觉形成一致明亮导航和信息层级，手机表格在自身容器滚动；确认框内容区可滚动。截图中的示例及接口桩数据均非真实实验室证据。
- `git status` 显示另有 experiments 和 research 文件改动，G2 已注明为独立并行改动；本审查未修改或归属这些文件。检查入口及前端既有测试结果以 G2 记录为准，本次未重复全部 lint/build。

## 限制

本机未运行真实后端，L1/L2 成功消费、真实导入/回滚与真实数据响应的完整闭环未独立执行；视觉测试以桩和只读示例为主。未对所有页面及每一种屏幕尺寸组合做穷举、未做专门的屏幕阅读器测试或色彩对比度仪器测量。源码中可见键盘焦点样式、表单标签、响应式和 reduced-motion 处理，不能由此宣称完整无障碍认证。
