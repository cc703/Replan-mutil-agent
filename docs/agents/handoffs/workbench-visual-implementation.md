# RePlan 工作台视觉完善 · 本地交接

用户要求完善项目整体页面。root G1 通过，采用 temp v001 的 P7 前端范围。temp 规划配置 gpt-6-astra/high/fork none。实际设计细化由 root 负责，配色为钴蓝、白、石墨，统一左导航。专项 views 以 gpt-6.1-terra/high/fork none 实施工作台、导入、对话、版本与原确认组件，root 完成其余页面、原创标志、交互与集成复核。资产 instruments.jpg 是本轮 ImageGen 生成的单张 3×2 图集压缩存储，未知类型显示通用 SVG。无新增依赖、服务、算法或数据协议。

## 本地 G2

- app.vue、main.ts、样式和图标处理布局、操作者、实验室、导航、离线预览和响应式。pages 下覆盖原有页面，components 下拆出设备图形、示例排程、任务回放和重规划讲解。live timeline 仍用 vis-timeline 的后端视图，表示窗口、旧任务与新任务。样例甘特图独立渲染，无提交路径。
- G1 细化：显式入口 /plan?preview=1 或实验室选择器。首次无实验室、服务未连接时，/plan 提供持续标记的只读示例，可点叉退出。已有实验室连接失败显示错误，不换成示例。导入、对话示例只填充；重规划和版本仅提供静态示意。真实仿真运行控制仍未实现。独立离线 HTML 以 Vite 内联已有项目资源，file 协议下只读，不联网。
- apps/frontend 下 npm.cmd run lint、npm.cmd test（15 项）、npm.cmd run build 通过。Vite 仍提示 vis-timeline 相关大块，计划页按需加载。Playwright 通过 tests/visual.spec.ts 四项，使用 P7_CHROMIUM_PATH 指向机器已有 Chromium 1208，测试输出到 artifacts/tmp/visual/playwright。覆盖回放、筛选、列表、L2 拒绝、预览隔离、离线与 375 至 1440 像素的布局。
- 浏览器截图在 artifacts/tmp/visual/ 下。h1440、h1280、prevworkbench、prev-mobworkbench 为演示数据。second-workbench、second-import、after、dialog-mob 等来自接口桩，其中部分截图为打磨过程中的先前版本。未发现本机可用 PostgreSQL 或 Docker，未运行真实 P7 后端端到端。所有历史数据与旧实验改动保持独立，不做检查结果追认。
- 原始输入核对 tools/verify_source.py 通过。当前为本地交付候选，待独立复核。不得把本次前端示例计为 P9 仿真实施或研究证据。
