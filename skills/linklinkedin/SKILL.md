---
name: linklinkedin
description: Read structured, zero-UI-noise LinkedIn person profiles, company profiles, company search results, and topic posts via a local Chrome MV3 Native Messaging bridge and MCP/JSON CLI. Use when researching known people or companies or searching LinkedIn content streams in a strictly read-only workflow. Do not use for sending messages, connection requests, reactions, automated outreach, or bulk scraping.
license: MIT
compatibility: Requires Python 3.10+, Google Chrome with the LinkLinkedIn MV3 extension loaded, and an active logged-in LinkedIn tab.
metadata:
  brand: LinkLinkedIn
  version: "2.1.0"
  category: research-intelligence
  standard: agentskills.io/1.0
---

# LinkLinkedIn (`linklinkedin`)

Read clean, multi-language LinkedIn intelligence (EN / ZH / JA / DE / FR / ES / PT / NL / IT) directly from the user's everyday logged-in Chrome tab without headless browsers, cookie exports, or `chrome.debugger` banners.

## Strictly Read-Only Scope

- **Allowed**: Reading LinkedIn person profiles, company `/about/` pages, company search results, and topic post streams (`https://www.linkedin.com/*` only).
- **Prohibited**: Zero clicks, zero form submissions, zero messaging, zero connection requests, zero private Voyager API calls.
- **Fail-Fast Safety**: If LinkedIn presents a login, authwall, checkpoint, or CAPTCHA (`error_type: "challenge_gate"`), stop immediately and ask the user to resolve it manually in Chrome before retrying.

## Invocation Surfaces (Single Source of Truth)

### 1. MCP Tools (Preferred when `linklinkedin` MCP server is connected)
- `linkedin_status()` — Verify Chrome bridge connectivity, active tab URL/title, and inner scroll container state.
- `linkedin_get_person(profile, include_experience_detail=False, include_posts=False, max_posts=5)` — Fetch a cleaned person profile by slug or `/in/` URL.
- `linkedin_get_company(company, include_posts=False, max_posts=5)` — Fetch a cleaned company `/about/` profile by slug or `/company/` URL.
- `linkedin_search_posts(keywords, sort_by="relevance", date_posted="", max_scrolls=2, limit=12)` — Search `/search/results/content/` with named `/in/<slug>/` author links.
- `linkedin_search_companies(keywords, limit=8)` — Resolve canonical `/company/<slug>/` URLs before deep-reading.

### 2. Deterministic `--json` CLI (Direct terminal / sandbox invocation)

```bash
# Via installed console script
linklinkedin-cli status --json
linklinkedin-cli get-person <slug-or-url> --json
linklinkedin-cli get-person <slug-or-url> --include-experience-detail --include-posts --max-posts 5 --json
linklinkedin-cli get-company <slug-or-url> --json
linklinkedin-cli search-posts "<keywords>" --sort-by date_posted --date-posted past-week --max-scrolls 2 --limit 10 --json
linklinkedin-cli search-companies "<company-name>" --limit 8 --json

# Or directly via the skill-bundled script (no pip install required)
python skills/linklinkedin/scripts/linklinkedin_cli.py status --json
```

Exit codes: `0` success (`ok: true`), `1` bridge/challenge error (`ok: false`), `2` invalid input/usage.

## Recommended Workflow (One Section = One Navigation)

1. Run `linkedin_status` (or `linklinkedin-cli status --json`) first if unsure whether the Chrome bridge and logged-in LinkedIn tab are ready.
2. When given only a company name, call `linkedin_search_companies` first to confirm the canonical `/company/<slug>/` before calling `linkedin_get_company`.
3. Keep `include_experience_detail=False` and `include_posts=False` by default on `linkedin_get_person` / `linkedin_get_company`; enable them only when full tenure history or recent posts are actually needed.
4. On any `challenge_gate` response, halt immediately without retrying in a loop.
