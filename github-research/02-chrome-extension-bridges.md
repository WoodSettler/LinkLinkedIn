# 02 · Chrome 扩展桥接类 MCP 架构对比

本节对比 3 个代表性浏览器 MCP 桥接方案，评估本仓库现有 **MV3 ISOLATED + Native Messaging** 底座的取舍与演进方向。

---

## 1. `hangwin/mcp-chrome`（Chrome 扩展 + Native Messaging）

### 机制拆解
- **链路**：`AI Client <--(stdio/HTTP)--> Local MCP Server <--(Chrome Native Messaging)--> Chrome Extension (MV3) --> 日常 Chrome 标签页`。
- **核心优势**：不下载、不拉起独立 Playwright/Chromium 进程，直接复用用户日常 Chrome 的全部 Cookie、SSO、2FA 登录态与浏览器指纹。
- **内容提取（`chrome_get_web_content`）**：支持 `text` / `html` / `selector` 模式，默认内嵌 Mozilla `Readability.js` 抽取正文以节省 token。
- **社区反馈的真实坑点**：`Readability.js` 专为新闻/博客类单篇长文设计，用在列表页、档案页、仪表盘等 Web App 上会**误杀结构化字段**（例如砍掉履历时间段、作者链接、互动计数），此时不得不退回原始 HTML 或专用提取器。

### 判断与采用决定
- **架构高度印证**：本仓库已经跑通的 `extension-mv3` + `com.local.lead_scout_host` Native Messaging + `127.0.0.1` 回环鉴权 RPC 架构与 `hangwin/mcp-chrome` 一脉相承，且比后者更克制（无需开全局通用操作权限，仅限 `https://www.linkedin.com/*` 只读感知与导航）。
- **明确规避**：**不**在 LinkedIn 上套用 `Readability.js`，而是针对 LinkedIn 的 4 类页面（个人页/子页、公司页/动态、帖子搜索流、公司搜索流）做轻量语义结构提取。

---

## 2. `BrowserMCP/mcp`（Chrome 扩展 + `chrome.debugger` + ARIA 快照）

### 机制拆解
- **链路**：`AI Client <--(stdio)--> @browsermcp/mcp Daemon <--(127.0.0.1 WebSocket + 6位配对码)--> Chrome Extension (chrome.debugger) --> 日常 Chrome 标签页`。
- **数据表示**：底层通过 Playwright 对接 `chrome.debugger`，调用 `ariaSnapshot()` 输出带瞬时引用（如 `ref: s1e11`）的 YAML 无障碍树，让 Agent 按 `ref` 点击输入。

### 判断与采用决定
- **舍弃 `chrome.debugger`**：
  1. 挂载 `chrome.debugger` 会在用户 Chrome 顶部常驻黄色“正在调试此浏览器”提示条，体验打扰大且可能改变页面可观测状态；
  2. 本项目严格只读，不需要点击、填表、按键或 `ref` 交互定位，引入 `chrome.debugger` 与 Playwright 纯属过度设计；
  3. 原始 ARIA 树包含全页导航栏、右侧“People Also Viewed”推荐栏、消息浮窗、每个按钮的 `aria-label`，对情报消费而言信噪比过低。
- **保留现有优势**：继续使用 `manifest.json` 中仅声明 `nativeMessaging` + `tabs` 的 `world: "ISOLATED"` 内容脚本，零调试态附加、零主世界脚本注入、零安全弹窗。

---

## 3. `microsoft/playwright-mcp`（独立 Playwright + 无障碍快照）

### 机制拆解
- 由 MCP Server 自行拉起独立 Playwright 浏览器，以 `browser_snapshot` 输出无障碍树并执行通用浏览器操作。

### 判断与采用决定
- **舍弃**：独立浏览器进程在 LinkedIn 场景下会反复遭遇登录验证、风控挑战与设备指纹异常，且本机 CLI 处于隔离桌面，复用用户日常登录态 Chrome 扩展桥具有压倒性优势。

---

## 架构选型总结

| 维度 | 独立 Patchright/Playwright | `chrome.debugger` 扩展中继 | **本仓库 MV3 ISOLATED + Native Messaging（最终选型）** |
| :--- | :--- | :--- | :--- |
| 复用日常 LinkedIn 登录态 | 差（需导 Cookie / 重登 / 易触风控） | 优 | **优（零二次登录，所见即所得）** |
| 浏览器入侵与风控痕迹 | 中-高（独立进程/自动化指纹） | 中（弹出黄色调试条） | **极低（仅 ISOLATED 只读 DOM + `chrome.tabs` 导航）** |
| Windows 隔离桌面兼容性 | 依赖独立窗口 | 依赖本机回环 | **已实盘验证（127.0.0.1 + auth_token 稳定穿透）** |
| 安装与维护成本 | 需装浏览器二进制与驱动 | 需装 Node/Playwright 套件 | **零第三方重依赖，已有 HKCU 宿主直接复用** |
