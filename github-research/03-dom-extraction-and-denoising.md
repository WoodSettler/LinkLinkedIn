# 03 · LinkedIn 2026 DOM 清洗、去噪与内层滚屏实践

本节汇总 GitHub 同类项目的 DOM 处理经验与本项目上一轮实盘踩坑，形成面向**“输出零 UI 噪音”**这一唯一核心指标的工程规范。

---

## 1. LinkedIn 2026 前端的 4 个现实特征

1. **StyleX 动态哈希类名**：如 `div.hcba2a.hcbf1u`，随发布轮换，任何静态 CSS class 映射表（`profiles/*.json`）都会迅速失效。
2. **语义标签漂移与双份无障碍文本**：
   - 个人主页姓名已从 `<h1>` 变为 `<main>` 内首个 `<section>` 中的 `<h2>`（同时顶部全局导航栏可能有 `0 notifications` 等干扰标题）；
   - LinkedIn 普遍为同一条文字渲染两份节点：一份视觉节点 + 一份读屏节点（`.visually-hidden` / `span[aria-hidden="true"]` 与无障碍文案并存），裸取 `innerText` 会产生 `3 reactions 3`、`Software Engineer Software Engineer` 等成对复读。
3. **重度 UI 杂音混杂在正文容器内**：
   - 认证推广横幅：`... has a verification. You can add one too. Verify for free in 2 minutes to build credibility. Verify now`；
   - 人脉度与代词角标：`• 3rd+`、`· 2nd`、`He/Him`、`She/Her`；
   - 动作按钮串：`Connect`、`Message`、`Follow`、`More`、`Show all ...`、`See more`、`Like`、`Comment`、`Repost`、`Send`；
   - 链接追踪尾巴：`?miniProfileUrn=...`、`?trk=...`、`?lipi=...`、`&utm_source=...`。
4. **内层滚动容器（`window.scrollY === 0`）**：
   - LinkedIn 2026 的主内容区常嵌套在带有 `overflow-y: auto` / `scroll` 的独立滚动容器中，调用 `window.scrollBy()` 不会触发实际滚动，导致个人主页折叠线下的 `Experience` 或搜索流后续帖子无法懒加载。

---

## 2. 采用的清洗架构：DOM 节点前置剥离 + Python 纯函数二次规整

仅靠正则事后清洗 `innerText` 既脆弱又容易误伤正文（例如正文里恰好出现 "Follow" 或 "Message"）。因此采用**两阶段清洗**：

### 阶段 A：浏览器侧只读 DOM 遍历前置剥噪（`extension-mv3/content_sensor.js`）
在读取任何节点文本前，使用纯只读遍历器结合 `getComputedStyle` 直接在内存中过滤噪音子树（**零修改页面真实 DOM**）：
1. **移除非内容标签与控件**：`script, style, noscript, svg, template, iframe, nav, footer, aside, button, input, select, textarea, form, [role="button"], [role="navigation"], [role="dialog"], [role="menu"], [role="toolbar"]`（注：提取帖子互动数时先从 social-counts 区域读取计数文本，再剥除正文内控件）。
2. **消除视觉/读屏双份复读（关键细节）**：
   - LinkedIn 普遍将**人眼可见正文放在 `<span aria-hidden="true">`**，同时在兄弟节点放一份 `<span class="visually-hidden">`（`1px×1px` 裁剪）给读屏软件；
   - 因此**切忌盲删 `[aria-hidden="true"]`**（否则会误删职位/公司/时间等核心字段），正确做法是**精准跳过 `.visually-hidden` / `.sr-only` 及 `width<=1 && height<=1` 的读屏隐藏节点**，保留视觉可见单份！
   - 同步跳过 `display: none`、`visibility: hidden`、`opacity: 0` 与 `hidden` 节点。
3. **块级换行保真**：按可见块级元素或换行提取文本行数组 `lines[]`，而不是粗暴 `.replace(/\s+/g, " ")` 把所有字段糊成一行——保留行边界是准确区分“职位 / 公司 / 起止时间 / 地点 / 简介”及“作者 / 头衔 / 发布时间 / 正文”的关键。
4. **链接规范化**：所有提取出的 `/in/<slug>`、`/company/<slug>`、帖子永久链接 `/feed/update/urn:li:...` 与外部文章链接统一剥离 `miniProfileUrn`、`lipi`、`trk`、`utm_*`、`originalSubdomain` 等追踪参数。

### 阶段 B：Python 侧纯函数结构化规整（`linkedin_mcp/cleaner.py`）
对浏览器返回的行数组与链接结构做幂等、可离线单测的纯函数规整：
1. **相邻重复行 / 行内成对复读折叠**：例如 `"VP of Marketing\nVP of Marketing"` 或 `"3 reactions 3"` 精确折叠为单份；
2. **已知 UI 杂音行过滤**：过滤认证推广横幅、纯动作词行（`Connect`/`Message`/`Follow`/`More`/`Show all...`/`...see more`/`Contact info`）、纯分隔符行（`·`、`•`）；
3. **结构化字段拆解**：
   - **人物主页**：`name`、`headline`、`location`、`current_company`、`about`、`experiences[]`（含 `title` / `company` / `date_range` / `location` / `is_current` / `description`）、`recent_posts[]`、`profile_url`；
   - **公司主页**：`name`、`tagline`、`industry`、`company_size`、`headquarters`、`website`、`followers`、`about`、`recent_posts[]`、`company_url`；
   - **主题帖子流**：每条帖子包含 `author_name`、`author_headline`、`author_url`（实名 `/in/<slug>` 或 `/company/<slug>`）、`posted_at`、`text`（干净正文）、`engagement`（`reactions` / `comments` / `reposts`）、`post_url`、`external_links[]`。

---

## 3. 内层滚动容器自适应探测算法

替代原 `window.scrollBy`，在 `content_sensor.js` 中实现 `findScrollContainer()`：
1. 优先检查 `<main>` 及其祖先链，以及页面上面积较大（`width >= 300 && height >= 300`）的元素；
2. 筛选满足 `getComputedStyle(el).overflowY in ("auto", "scroll", "overlay")` 且 `el.scrollHeight > el.clientHeight + 40` 的元素；
3. 若存在多个候选，取 `scrollHeight - clientHeight` 最大且包含 `<main>`（或可见高度最大）的容器；若均不满足则回退到 `document.scrollingElement || document.documentElement`；
4. 滚屏时直接操作该容器的 `scrollBy({ top: deltaY, behavior: "smooth" })`，并返回容器真实的 `scroll_top`、`scroll_height`、`client_height` 和 `at_bottom` 标志，彻底解决 `window.scrollY === 0` 假象。

---

## 4. 关键 URL 路由表（借鉴 `stickerdaniel` 单板块单导航）

| 目标场景 | 规范 URL | 说明 |
| :--- | :--- | :--- |
| 人物主页概览 | `https://www.linkedin.com/in/<slug>/` | Top Card + About + Experience 预览 + Activity 预览 |
| 人物完整履历 | `https://www.linkedin.com/in/<slug>/details/experience/` | 避免主页折叠截断，直接读全量在职/过往履历 |
| 人物近期发帖 | `https://www.linkedin.com/in/<slug>/recent-activity/all/` | 仅当需要近期观点/发帖时按需导航 |
| 公司主页简介 | `https://www.linkedin.com/company/<slug>/about/` | 直接落 About 栏，稳定获取简介、官网、行业、规模、总部 |
| 公司近期动态 | `https://www.linkedin.com/company/<slug>/posts/?feedView=all` | 按需读取公司官方近期发帖 |
| 主题内容搜索 | `https://www.linkedin.com/search/results/content/?keywords=<q>&sortBy=<relevance\|date_posted>[&datePosted=<past-24h\|past-week\|past-month>]` | 绕过人脉三度打码墙，暴露实名作者与干净帖子流 |
| 公司名检索 | `https://www.linkedin.com/search/results/companies/?keywords=<q>` | 已知公司名时先锁定准确 `/company/<slug>/` |
