# LinkLinkedIn

[English](README.md) | [简体中文](README.zh-CN.md)

**一个极薄、严格只读的 LinkedIn 本地 MCP Server，通过 Chrome MV3 Native Messaging 扩展桥直接复用日常已登录标签页，专注输出零 UI 噪音的高纯度结构化情报。**

与依赖独立无头 Playwright/Selenium（需导出 Cookie、易撞登录/2FA/风控墙）或挂载 `chrome.debugger`（触发 Chrome 顶部黄色调试横幅）的方案不同，**LinkLinkedIn** 在你日常 Chrome 中运行极简 `ISOLATED` 只读传感器，把 LinkedIn 2026（StyleX / SDUI）杂乱 DOM 洗成干净 JSON，供 Claude Desktop、Cursor、Claude Code、Antigravity 等 AI Agent 直接调用。

---

## 核心特性

- **严格只读架构**：零点击、零填表、零私信、零加好友、零调用 Voyager 私有接口，只做标准 `https://www.linkedin.com/*` 页面读取。
- **零 UI 噪音精洗**：浏览器端只读遍历（`content_sensor.js`）+ Python 纯函数清洗（`cleaner.py`）两级去噪，自动剥离读屏双份复读（如 `3 reactions 3`）、认证推广横幅、人脉度/代词角标、操作按钮串（`Connect`/`关注`/`发消息`）、侧栏无关推荐与链接追踪参数（`?miniProfileUrn=...`、`utm_*`）。
- **原生适配 LinkedIn 2026（StyleX / SDUI）**：
  - 彻底摆脱脆弱 CSS 类名配置表，仅依语义地标（`<main>`、`<section>`、`<h1>/<h2>`、`<dl>`、`[role="listitem"]`、`href`）提取；
  - 精准放行 SDUI `display: contents` 容器与可见 `<span aria-hidden="true">` 正文，跳过 `.visually-hidden` 读屏副本；
  - 自适应探测 LinkedIn 真实**内层滚动容器**（彻底修复 `window.scrollY === 0` 滚不动的问题）。
- **单板块 = 单导航**：支持按需开启 `include_experience_detail` / `include_posts`，AI Agent 先读概览再决定是否深入翻子页，大幅降低多余浏览。
- **多语言 LinkedIn 界面支持**：内置清洗与字段映射覆盖 **中文（简/繁）、English、日本語、Deutsch、Français、Español、Português、Nederlands、Italiano**。
- **安全与熔断护栏**：强校验仅允许 `https://www.linkedin.com/*` 导航、温和随机节流、遇到登录/验证墙（`/checkpoint/`、`/authwall`、验证码）立即熔断停机并交还人工处理。

---

## 工作原理

```text
AI 客户端（Claude Desktop / Cursor / Claude Code / Antigravity）
   │  MCP 协议（stdio，仅暴露 7 个只读工具）
   ▼
linkedin_mcp/server.py  ──►  linkedin_mcp/cleaner.py（多语言纯函数去噪层）
   │  127.0.0.1 回环 TCP + 每次启动随机 auth_token
   ▼
scout/web_adapter/bridge_host.py（Chrome Native Messaging 本地宿主）
   │  Native Messaging stdio
   ▼
extension-mv3/（Chrome MV3 ISOLATED 只读传感器 —— 无 debugger、无主世界注入）
   │  只读 DOM 遍历 + 内层滚动容器自适应探测
   ▼
你日常已登录的 LinkedIn 标签页（全程可见、不抢鼠标键盘）
```

> 同类 GitHub 开源项目调研与架构取舍分析见 [github-research/README.md](github-research/README.md)。

---

## 暴露的 7 个只读 MCP 工具

| 工具名 | 说明 |
| :--- | :--- |
| `linkedin_status` | 检查扩展桥连通性、当前已打开 LinkedIn 标签页 URL/标题、内层滚动容器状态及是否触发验证墙。 |
| `linkedin_get_person` | 按用户名 slug 或 `/in/` 链接读取核验后的干净个人档案；可选 `include_experience_detail=True`（完整履历 `/details/experience/`）与 `include_posts=True`（近期发帖 `/recent-activity/all/`）。 |
| `linkedin_get_company` | 按公司 slug 或 `/company/` 链接读取 `/about/` 简介、标语、行业、规模、总部、官网、电话、成立年份与领域；可选 `include_posts=True` 读取近期官方动态。 |
| `linkedin_search_posts` | 按主题/关键词检索 `/search/results/content/`，支持 `sort_by`（`relevance` / `date_posted`）、`date_posted`（`past-24h` / `past-week` / `past-month`）与可控内层滚屏，返回干净正文、发布时间、互动数、外链及实名作者 `/in/<slug>/` 直链。 |
| `linkedin_search_companies` | 按公司名检索 `/search/results/companies/`，锁定准确的 `/company/<slug>/` 规范链接。 |
| `linkedin_search_people` | 按公司 slug（走 `/company/<slug>/people/?keywords=...`）或全站关键词检索 `/in/<slug>/` 在职雇员与关键决策人，保留去噪后的 `extra_lines` 交由调用方 Agent 做语义甄别。 |
| `linkedin_get_post_comments` | 只读提取指定帖子（支持 `/feed/update/...`、`/posts/...` 或纯 URN）的正文与可见评论区，返回评论者 `/in/<slug>/` 直链、`is_author_reply` 标记与外链（零点击）。 |

---

## 3 分钟快速上手

### 环境要求
- Python **3.10+**
- Google Chrome（至少打开一个已登录 `https://www.linkedin.com/` 的标签页）

### 第一步：克隆并安装

```bash
git clone https://github.com/WoodSettler/LinkLinkedIn.git
cd LinkLinkedIn
pip install -e .
```

### 第二步：注册本地 Chrome Native Messaging 宿主（支持 Windows / macOS / Linux）

```bash
linklinkedin-install-host --install
# 或直接运行：python scout/web_adapter/install_host.py --install
# 如需卸载清理：linklinkedin-install-host --uninstall
```

### 第三步：在 Chrome 加载扩展

1. 打开 `chrome://extensions`，开启右上角 **开发者模式（Developer mode）**；
2. 点击 **加载已解压的扩展程序（Load unpacked）**，选择本仓库下的 `extension-mv3/` 目录（公钥已自动锁定扩展 ID 为 `elbpkghnandifodfdaflccepfchdphie`）；
3. 保持一个已登录的 `https://www.linkedin.com/` 标签页打开即可。

---

## 多平台调用方式（MCP / Agent Skill / JSON CLI）

### 方式一：接入 MCP 客户端（Claude Desktop / Cursor / Antigravity / Codex）

在客户端配置（`claude_desktop_config.json`、`.cursor/mcp.json`、`mcp_config.json` 等）中添加：

```json
{
  "mcpServers": {
    "linklinkedin": {
      "command": "linklinkedin-mcp"
    }
  }
}
```

或显式指定 Python 解释器（适用于 Conda / 虚拟环境）：

```json
{
  "mcpServers": {
    "linklinkedin": {
      "command": "<PATH_TO_PYTHON>",
      "args": ["-m", "linkedin_mcp.mcp_server"],
      "cwd": "<PATH_TO_LINKLINKEDIN_REPO>"
    }
  }
}
```

或使用 Claude Code CLI 一行接入：

```bash
claude mcp add linklinkedin -- linklinkedin-mcp
```

### 方式二：安装 Agent Skill（`agentskills.io` 标准）

本仓库内置 [skills/linklinkedin/SKILL.md](skills/linklinkedin/SKILL.md)，可跨 Claude Code、Codex、Cursor、Antigravity 与 GitHub Copilot 直接安装：

```bash
npx skills add WoodSettler/LinkLinkedIn
```

### 方式三：确定性 `--json` CLI

全部 5 个只读能力均提供确定性 JSON 命令行入口（退出码：`0` 成功、`1` 桥接或验证墙错误、`2` 参数校验错误）：

```bash
linklinkedin-cli status --json
linklinkedin-cli get-person <slug-or-url> --json
linklinkedin-cli get-company <slug-or-url> --json
linklinkedin-cli search-posts "<keywords>" --sort-by date_posted --date-posted past-week --json
linklinkedin-cli search-companies "<company-name>" --json
linklinkedin-cli search-people "marketing" --company <company-slug-or-url> --json
linklinkedin-cli get-post-comments <post-url-or-urn> --json

# 无需 pip install 也可直接调用内置脚本：
python skills/linklinkedin/scripts/linklinkedin_cli.py status --json
```

---

## 运行离线单元测试

全套 DOM 去噪、多语言解析、URL 白名单与只读工具面测试均基于离线真实夹具运行，零网络请求、零账号消耗：

```bash
python -B -m unittest discover -s mcp_tests -t . -v
node mcp_tests/test_content_sensor.mjs
```

---

## 致谢与 AI Agent 导航文档

- **开源致谢**：详见 [ACKNOWLEDGMENTS.md](ACKNOWLEDGMENTS.md)，正式致谢本项目在调研与重构中借鉴的开源社区项目（`stickerdaniel/linkedin-mcp-server`、`eliasbiondo/linkedin-mcp-server`、`TSS99/linkedin-mcp`、`Sujguha/linkedin-mcp`、`hangwin/mcp-chrome`）。
- **AI Agent 入口文档**：[AGENTS.md](AGENTS.md) · [llms.txt](llms.txt) · [skills/linklinkedin/SKILL.md](skills/linklinkedin/SKILL.md)
- **贡献与变更记录**：[CONTRIBUTING.md](CONTRIBUTING.md) · [CHANGELOG.md](CHANGELOG.md)

---

## 免责声明与合规使用边界

> **重要提示 —— 使用前请务必阅读**
>
> 1. **独立开源项目声明**：LinkLinkedIn 为独立社区开源工具，与 **LinkedIn Corporation 或 Microsoft Corporation 没有任何隶属、授权、赞助或合作关系**。“LinkedIn” 为 LinkedIn Corporation 的注册商标。
> 2. **使用者合规责任**：对第三方平台的自动化读取可能受到该平台用户协议（User Agreement）、服务条款及速率限制的约束。尽管 LinkLinkedIn 严格只读、完全在本地运行且不进行批量外联或私有 API 调用，**使用者仍须自行承担全部合规责任**，确保使用行为符合 LinkedIn 用户协议、适用数据隐私法规（如 GDPR、CCPA、个人信息保护法等）及所在机构规定。
> 3. **仅限个人低频研究**：本项目仅面向个人在正常人类浏览节奏下的信息检索与研究辅助，**严禁**用于大规模批量采集、商业数据转售、骚扰营销或绕过平台访问控制与安全验证机制。
> 4. **无担保与免责**：本软件基于 [MIT License](LICENSE) 按 **“现状（AS IS）”** 提供，不附带任何明示或暗示担保。作者及贡献者不对因使用本工具导致的账号限制、封禁、数据损失或任何直接/间接法律后果承担责任。
