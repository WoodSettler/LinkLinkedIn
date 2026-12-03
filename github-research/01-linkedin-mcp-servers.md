# 01 · 社区主流 LinkedIn MCP 项目拆解

本节聚焦 5 个代表性 GitHub LinkedIn MCP 项目，拆解其**工具切分、导航策略、风控取舍与数据提取机制**。

---

## 1. `stickerdaniel/linkedin-mcp-server`（社区标杆）

### 机制拆解
- **运行时**：Python + FastMCP + Patchright（抗检测版 Playwright），通过独立浏览器会话或 `li_at` Cookie 访问渲染后页面。
- **反私有 API 铁律**：明确禁止调用 LinkedIn 内部 Voyager REST/GraphQL 私有接口，全部经由标准前端 URL 导航读取渲染页面，贴合人类正常浏览行为。
- **「One Section = One Navigation」设计**：在 `linkedin/fields.py` 中维护 `PERSON_SECTIONS` 与 `COMPANY_SECTIONS`，每个可选 section 严格对应**单一子页面 URL 后缀**（如 `/details/experience/`、`/overlay/contact-info/`、`/posts/`），调用方按需勾选 `sections`，避免每次查人都把整页全部翻一遍造成多余请求。
- **无固定 CSS 类名 & 语言无关**：禁用动态样式类，尽量依赖稳定属性（`href` 前缀、`aria-label`、`aria-expanded`）和直接 `innerText` 提取；限流通过网络层 `429` / LinkedIn 自定义 `999` 状态码检测，而非匹配英文报错文案。
- **工具覆盖面**：`get_person_profile`、`get_company_profile`、`get_company_posts`、`search_people`、`search_companies`、`search_posts`、`search_jobs`、`get_feed` 及若干外联写操作。

### 优劣判断
- **优势**：工具设计与按需 section 导航极度契合 LLM Agent 编排——Agent 可以先花 1 次导航看主页概览，确认是目标人后再追加 `experience` 或 `posts`，大幅降低无效浏览与风控压力。
- **短板**：
  1. 强依赖独立 Patchright 浏览器实例与 Cookie 维护，在 Windows 日常办公机上远不如直接复用已登录 Chrome 稳定；
  2. 直接提取整块 `innerText` 面对 LinkedIn 2026 的 StyleX + 视觉/读屏双节点结构时，会夹带 `3 reactions 3`、认证横幅、`Connect / Message / More` 等大量 UI 垃圾文本；
  3. 夹带求职（`search_jobs`）与发消息/加好友写操作，偏离本项目的只读情报定位。

### 采用决定
- **采纳**：
  - 「单板块 = 单 URL 导航」按需扩展模式（主页基础信息 + 可选 `include_experience_detail` / `include_posts` 分别直达 `/details/experience/` 与 `/recent-activity/all/`；公司页 + 可选 `include_posts` 直达 `/posts/`）；
  - `search_posts` 的参数化 URL 方案（支持 `keywords`、`sort_by`、`date_posted` 与 `max_scrolls`）；
  - 坚决不碰 Voyager 私有接口；
  - 严格避免多语言文案与哈希 CSS 类名耦合。
- **舍弃**：独立 Patchright 浏览器、求职工具、写操作工具、以及不做前置 DOM 去噪的裸 `innerText`。

---

## 2. `eliasbiondo/linkedin-mcp-server`

### 机制拆解
- **架构**：Python 六边形架构（Hexagonal Architecture），将领域模型/工具端口与 FastMCP 协议层、Patchright 驱动层解耦。
- **工具划分**：`get_person_profile`（支持按 section 选填）、`search_people`、`get_company_profile`、`get_company_posts`。

### 优劣判断
- **优势**：边界清晰，非常适合后续二期扩展不同载体（如未来接入微信桌面只读采集，只需替换载体适配器而不污染工具层规范）。
- **短板**：同上，仍受限于独立 Patchright 浏览器登录态问题。

### 采用决定
- **采纳**：在重构后的极薄包结构中坚持**三层解耦**——`bridge_client.py`（回环扩展桥传输） → `cleaner.py`（纯函数去噪与结构化解析） → `server.py`（MCP 工具定义与路由）。

---

## 3. `TSS99/linkedin-mcp`

### 机制拆解
- **架构定位**：Python 3.12+，原生 Chrome DevTools Protocol（CDP）直连独立 Chrome Profile（`~/.linkedin-mcp/chrome-profile`）。
- **安全哲学**：**严格只读（Strictly Read-Only）**——从设计上彻底移除发消息、加好友、点赞评论、投简历等一切写操作，规避 LinkedIn 对自动化写行为最严厉的封号机制。
- **测试工程**：采用**离线、零网络的 Mock DOM Fixture 单元测试**验证解析器，不每次跑单测都去刷线上 LinkedIn 页面。

### 优劣判断
- **优势**：只读哲学与离线 DOM 夹具测试完美击中本项目痛点（本项目唯一核心指标是输出干净，且必须保护日常主账号）。
- **短板**：独立 CDP Chrome Profile 仍要求用户维护第二套浏览器登录态，且开启远程调试端口在现代 Chrome 中受限较多。

### 采用决定
- **采纳**：
  - MCP Server 100% 只读，代码里不提供任何点击/发消息/发帖/加好友能力；
  - 为 LinkedIn 2026 的个人主页、完整履历页、公司主页、公司动态流、主题内容搜索页建立**离线真实结构 HTML Fixture 测试集**，在本地自动化验证零 UI 噪音输出。

---

## 4. `Sujguha/linkedin-mcp`

### 机制拆解
- **核心亮点（`src/dom/extract.ts`）**：面对 LinkedIn 频繁轮换 DOM 类名与 ID，放弃 CSS class 映射表，改用**语义标题树遍历器（Heading-Based DOM Walker）**——以 `h1`/`h2`/`h3` 及 `section` 为自然分界，将标题下方内容聚合为对应板块。
- **工具集**：包含 `get_person_profile`、`get_company_profile`、`search_people`、`search_companies`、`get_feed` 及带 `confirm` 二次确认的 `send_message`。

### 优劣判断
- **优势**：对 StyleX 随机类名改版极强鲁棒性，印证了我们上一轮踩坑得出的结论——`profiles/*.json` 选择器配置表在 2026 LinkedIn 上注定失效。
- **短板**：纯按标题切分如果不先剥离隐藏读屏节点、操作按钮与推广横幅，输出仍会混入脏文本。

### 采用决定
- **改造采纳**：采用「`<main>` → `<section>` + `<h1>/<h2>` 语义锚点切分」，但在切分前增加**DOM 克隆级清洗管道**，确保每一块文本出来即干净。

---

## 5. `lanternrow/linkedin-pages-mcp`（官方 API 对照组）

### 机制拆解
- 基于 LinkedIn 官方 Community Management API 与 3-legged OAuth，只读企业主页的粉丝增长、浏览量与互动统计报表。

### 优劣判断与决定
- **舍弃**：官方 API 仅开放给“你本人是管理员的公司主页”，完全无法对外部联系人、外部目标公司做背调，也无法检索全站主题内容流。仅作为合规边界对照组存档。
