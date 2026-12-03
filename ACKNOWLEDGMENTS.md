# Acknowledgments

LinkLinkedIn stands on the shoulders of the open-source MCP and browser-automation community. Before refactoring this repository into a thin, strictly read-only LinkedIn MCP Server + JSON CLI + Agent Skill, we benchmarked community approaches in detail (see [github-research/README.md](github-research/README.md)).

## Open-Source Projects Directly Studied & Credited

| Project | Repository | What LinkLinkedIn Learned / Adapted |
| :--- | :--- | :--- |
| **`stickerdaniel/linkedin-mcp-server`** | https://github.com/stickerdaniel/linkedin-mcp-server | Adopted the **one-section = one-URL** on-demand navigation model (`include_experience_detail`, `include_posts`), parameterized LinkedIn content search URLs (`sortBy`, `datePosted`), avoiding private Voyager APIs, and fail-fast halting on challenge/rate-limit walls. |
| **`eliasbiondo/linkedin-mcp-server`** | https://github.com/eliasbiondo/linkedin-mcp-server | Adapted the clean three-layer separation between browser transport (`bridge_client.py`), pure-function domain cleaning (`cleaner.py`), and thin tool entrypoints (`server.py`, `cli.py`). |
| **`TSS99/linkedin-mcp`** | https://github.com/TSS99/linkedin-mcp | Adopted the **strictly read-only** protocol design (zero clicks, messaging, or connection requests) and **offline DOM fixture unit testing** so denoising quality is verified without touching live accounts. |
| **`Sujguha/linkedin-mcp`** | https://github.com/Sujguha/linkedin-mcp | Adapted the **zero hardcoded CSS class table** approach using semantic landmarks (`<main>`, `<section>`, `<h1>/<h2>`, `<dl>`, `[role="listitem"]`) resilient to LinkedIn 2026 StyleX hashed class names, extended with pre-extraction DOM denoising. |
| **`hangwin/mcp-chrome`** | https://github.com/hangwin/mcp-chrome | Validated Chrome MV3 + **Native Messaging** as the lowest-friction local bridge reusing an everyday logged-in Chrome tab, and reinforced the decision not to apply generic `Readability.js` to structured LinkedIn web views. |

## Additional Architectural Benchmarks Reviewed

We also reviewed [BrowserMCP/mcp](https://github.com/BrowserMCP/mcp), [microsoft/playwright-mcp](https://github.com/microsoft/playwright-mcp), and [lanternrow/linkedin-pages-mcp](https://github.com/lanternrow/linkedin-pages-mcp) during architectural trade-off analysis to intentionally choose an `ISOLATED`-world MV3 content sensor without `chrome.debugger` banners or headless browser cookie exports.

## Standards & Protocols

- [Model Context Protocol (MCP)](https://modelcontextprotocol.io/)
- [Agent Skills Specification (`agentskills.io`)](https://agentskills.io/)
- [`llms.txt` Standard (`llmstxt.org`)](https://llmstxt.org/)
