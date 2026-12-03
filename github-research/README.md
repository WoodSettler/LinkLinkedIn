# GitHub 同类项目调研与采用决定总览

> 调研目标：在将本仓库瘦身重构为**面向“已知人/司背调 + 主题资讯搜索”的高纯度、只读 LinkedIn MCP Server** 之前，拆解社区主流 LinkedIn MCP、Chrome 扩展桥接 MCP 与 DOM 去噪实践，明确哪些机制直接复用、哪些改造吸收、哪些坚决舍弃。

---

## 核心结论（一句话定案）

**保留本机已跑通的 MV3 ISOLATED + Native Messaging 扩展桥底座（验证优于 Patchright 独立浏览器与 `chrome.debugger` 方案），在其上叠加 `stickerdaniel` 的「单板块=单 URL 导航」工具边界、`TSS99` 的「严格只读 + 离线 DOM Fixture 单测」原则，以及 `Sujguha` 的「零硬编码 CSS 类名、语义标题树提取 + 节点级去噪」策略。**

---

## 候选项目横向评估与采用决定

| 项目 | 核心机制 | 最大优势 | 关键短板 / 风险 | 决定 | 具体落点 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`stickerdaniel/linkedin-mcp-server`** | FastMCP + Patchright；`PERSON_SECTIONS`/`COMPANY_SECTIONS` 映射表；单板块单 URL；`innerText` 提取；不碰 Voyager 私有接口 | 工具粒度极合理（按需拉 `experience`/`posts` 降请求量）；不碰私有 API 降风控；不依赖固定 CSS 类名与多语言按钮文案 | 依赖独立 Patchright 浏览器与 Cookie/重新登录；包含发消息/加好友/求职等写与无关工具；直接 `innerText` 会带入 LinkedIn 2026 读屏重复文本与认证横幅噪音 | **核心吸收** | 复用「单板块=单 URL」按需拉取、`search_posts` 参数化 URL（相关性/最新排序）、不调 Voyager API、以及 429/999/挑战墙快速熔断思路 |
| **`eliasbiondo/linkedin-mcp-server`** | Python 六边形架构 + FastMCP + Patchright；按模块拆分人/司/帖子查询 | 分层清晰（核心域与浏览器传输解耦），`get_person_profile` / `get_company_profile` / `get_company_posts` 职责清爽 | 同样依赖独立 Patchright 浏览器，无法零摩擦复用日常 Chrome 登录态 | **部分吸收** | 借鉴“传输层 / DOM 清洗层 / MCP 工具层”三层极简解耦 |
| **`TSS99/linkedin-mcp`** | Python + 原生 CDP；**严格只读**（零写操作）；离线 Mock DOM Fixture 单元测试 | 明确从协议层杜绝写操作，避免触发 LinkedIn 最严外联风控；离线 DOM 夹具可高频回归解析纯度而不消耗线上配额 | 需单独维护 `~/.linkedin-mcp/chrome-profile` 并在调试端口上挂 CDP | **核心吸收** | 贯彻**严格只读边界**（只暴露 4-5 个只读工具）+ 用**离线 HTML Fixture 单测**锁定 DOM 去噪质量 |
| **`Sujguha/linkedin-mcp`** | TS + Playwright；`src/dom/extract.ts` 按语义标题树（`h1`/`h2`/`section`）递归拆段 | 对 LinkedIn 2026 StyleX 动态哈希类名天然免疫，改版不易雪崩 | 标题树直出容易混入相邻 UI 按钮与读屏冗余，且含 `send_message` 写工具 | **改造吸收** | 在 `content_sensor.js` 中采用语义标题/地标提取，但前置**DOM 克隆剥噪管道**（去 `aria-hidden`/读屏节点/按钮/认证横幅） |
| **`hangwin/mcp-chrome`** | Chrome 扩展 + **Native Messaging** 桥接日常 Chrome；内置 `Readability.js` 抽取正文 | 与本仓库底座高度同构：零独立浏览器、免二次登录/2FA、直接复用日常 Chrome；明确指出 `Readability.js` 在非文章型 Web App 上会误删字段 | 工具偏通用浏览器操作（点击/填表/截图），缺少 LinkedIn 专用结构化清洗 | **底座印证 + 警示** | 印证本仓库 Native Messaging 扩展桥是最优传输层；**拒绝**对 LinkedIn 主页/列表硬套 `Readability.js` |
| **`BrowserMCP/mcp`** | Chrome 扩展 + `chrome.debugger` 调试中继 + Playwright ARIA Snapshot | 复用真实 Chrome；ARIA 快照大幅压缩 token | 挂载 `chrome.debugger` 会弹出 Chrome 顶部黄色“正在调试”横幅且暴露调试态特征；面向通用交互而非结构化情报 | **舍弃调试挂载** | 坚持零 `chrome.debugger`、零主世界注入的 `ISOLATED` 只读内容脚本方案 |
| **`microsoft/playwright-mcp`** | 独立 Playwright + 无障碍树 `browser_snapshot` | 通用页面交互精准 | 独立无状态浏览器对 LinkedIn 登录态/风控不友好；原始 ARIA 树仍含大量导航/侧栏/按钮噪音 | **舍弃** | 不引入 Playwright 独立进程；输出面向情报消费的干净结构化 JSON/Markdown |
| **`lanternrow/linkedin-pages-mcp`** | 官方 Community Management API（OAuth） | 100% 官方合规 | 仅限自己管理的企业主页聚合报表，完全不能查外部个人、外部公司或主题内容流 | **舍弃** | 不满足外部人/司背调与主题内容检索需求 |

---

## 本仓库重构蓝图（基于上述决定）

1. **传输与安全底座（保留）**：沿用已注册 `HKCU` 的 `com.local.lead_scout_host`（`scout/web_adapter/bridge_host.py` + `run_host.cmd`）和固定扩展 ID（`elbpkghnandifodfdaflccepfchdphie`）的 `extension-mv3/`，不破坏现有本机注册表与扩展绑定。
2. **扩展感知层升级（`extension-mv3/content_sensor.js` + `background.js`）**：
   - 废除依赖 `profiles/*.json` 的固定 CSS 选择器引擎；
   - 新增「**DOM 克隆去噪 + 语义结构提取**」能力：先在克隆子树中剔除 `[aria-hidden="true"]`、`.visually-hidden` / `sr-only`、`button`、`nav`、`aside`、`footer`、`svg`、验证推广横幅，再提取干净文本与去追踪参数（去 `?miniProfileUrn=...` / `utm_*`）的规范链接；
   - 修复 LinkedIn 2026 **内层滚动容器**问题：动态探测页面真实 `scrollHeight > clientHeight` 且 `overflow-y: auto|scroll` 的主滚动容器，彻底解决 `window.scrollBy` 滚不动的问题。
3. **极薄只读 MCP Server（5 个原子工具）**：
   - `linkedin_status`：检查扩展桥连通性、当前已打开 LinkedIn 标签页 URL/标题及是否触发挑战墙。
   - `linkedin_get_person`：按个人主页 URL 或 slug（`username`）读取核验后的结构化人物档案（姓名、Headline、所在地、About、完整履历 Experience；可选按需导航 `/details/experience/` 或 `/recent-activity/all/` 拿完整履历与近期发帖）。
   - `linkedin_get_company`：按公司主页 URL 或 slug 读取公司简介（名称、标语、行业/规模/总部/官网/About；可选按需导航 `/posts/` 拿近期官方动态）。
   - `linkedin_search_posts`：按主题/关键词搜 `/search/results/content/`，支持 `sort_by`（`relevance` / `date_posted`）、`date_posted`（`past-24h` / `past-week` / `past-month`）与可控滚屏加载，返回去噪后的正文、发布时间、互动数、外链与**实名作者姓名 + `/in/<slug>` 直链**。
   - `linkedin_search_companies`：按公司名搜 `/search/results/companies/`，返回候选公司名、行业/规模摘要与规范 `/company/<slug>/` 链接，方便“只知公司名 → 锁准确主页 → 深度补全”。
4. **彻底裁撤冗余**：删除 `scout/engine.py`、`scout/lead_store.py`、`scout/contracts.py`、`scout/config_loader.py`、`scout/web_adapter/win32_input.py`、`scout/web_adapter/adapter.py`、`scout/web_adapter/linkedin_live.py`、`sim_site/`、`profiles/`、`qa_suite/`、`VALIDATION_SPEC.md`、`run_fruit_live.py`、`scout_cli.py` 及历史脏数据 `data/fruit_*`。

---

## 分主题详细拆解

- [01-linkedin-mcp-servers.md](01-linkedin-mcp-servers.md) — 社区主流 LinkedIn MCP 项目拆解与工具边界分析
- [02-chrome-extension-bridges.md](02-chrome-extension-bridges.md) — Chrome 扩展桥接类 MCP 架构对比与安全边界验证
- [03-dom-extraction-and-denoising.md](03-dom-extraction-and-denoising.md) — LinkedIn 2026 DOM 清洗、去噪与内层滚屏工程实践
