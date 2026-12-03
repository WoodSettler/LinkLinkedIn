# AGENTS.md — LinkLinkedIn Agent Guide

Operational entry point for AI coding agents working in or invoking **LinkLinkedIn**.

## What This Repository Is

**LinkLinkedIn** is a strictly read-only LinkedIn intelligence bridge powered by a Chrome MV3 `ISOLATED`-world content sensor + local Native Messaging host. It exposes the exact same 7 read-only operations across three agent-friendly surfaces:
1. **MCP stdio server** (`linkedin_mcp/server.py`, shim `linkedin_mcp/mcp_server.py`, console script `linklinkedin-mcp`)
2. **Deterministic `--json` CLI** (`linkedin_mcp/cli.py`, skill wrapper `skills/linklinkedin/scripts/linklinkedin_cli.py`, console script `linklinkedin-cli`)
3. **Agent Skill** (`skills/linklinkedin/SKILL.md`, compliant with `agentskills.io`)

## Repository Layout

- `linkedin_mcp/server.py` — MCP stdio server exposing 7 strictly read-only tools (`linkedin_status`, `linkedin_get_person`, `linkedin_get_company`, `linkedin_search_posts`, `linkedin_search_companies`, `linkedin_search_people`, `linkedin_get_post_comments`).
- `linkedin_mcp/mcp_server.py` — Standard `mcp_server.py` shim delegating to `linkedin_mcp.server:main`.
- `linkedin_mcp/cli.py` — Deterministic `--json` CLI reusing the exact same read-only handlers as the MCP server.
- `linkedin_mcp/cleaner.py` — Pure-function multi-language (EN/ZH/JA/DE/FR/ES/PT/NL/IT) DOM denoiser and normalizer.
- `linkedin_mcp/bridge_client.py` — Loopback TCP client (`127.0.0.1`) with strict `https://www.linkedin.com/*` URL allowlist and `ChallengeGateError` fail-fast halt.
- `scout/web_adapter/` — Chrome Native Messaging host (`bridge_host.py`), cross-platform installer (`install_host.py`), and Windows launcher (`run_host.cmd`).
- `extension-mv3/` — Chrome MV3 `ISOLATED`-world read-only DOM sensor (`manifest.json`, `background.js`, `content_sensor.js`) with pinned RSA public key (`elbpkghnandifodfdaflccepfchdphie`).
- `skills/linklinkedin/` — `agentskills.io`-compliant Agent Skill (`SKILL.md` + `scripts/linklinkedin_cli.py`).
- `mcp_tests/` — 100% offline Python (`test_linkedin_mcp.py`) and Node.js (`test_content_sensor.mjs`) regression tests.
- `github-research/` — Architectural benchmark notes comparing open-source LinkedIn MCP and Chrome bridge designs.

## Exact Commands

```bash
# Install editable package + console entrypoints
pip install -e .

# Register / unregister local Chrome Native Messaging host
linklinkedin-install-host --install
linklinkedin-install-host --uninstall

# Run offline Python unit tests (zero network / account traffic)
python -B -m unittest discover -s mcp_tests -t . -v

# Run offline JS DOM sensor unit tests
node mcp_tests/test_content_sensor.mjs

# Run deterministic JSON CLI
linklinkedin-cli status --json
linklinkedin-cli get-person <slug-or-url> --json
linklinkedin-cli get-company <slug-or-url> --json
linklinkedin-cli search-posts "<keywords>" --sort-by date_posted --date-posted past-week --json
linklinkedin-cli search-companies "<company-name>" --json
linklinkedin-cli search-people "marketing" --company <company-slug-or-url> --json
linklinkedin-cli get-post-comments <post-url-or-urn> --json

# Run MCP stdio server
python -m linkedin_mcp.mcp_server
```

## Guardrails (Mandatory)

1. **Strictly Read-Only**: Never add write actions (clicks, form submissions, messaging, connection requests, reactions, or private Voyager API calls). Preserve the 7-tool read-only surface unless the user explicitly redesigns the boundary.
2. **URL & Challenge Safety**: Keep `validate_linkedin_url` locked to `https://www.linkedin.com/*` and halt immediately on `ChallengeGateError`.
3. **Zero Secrets or Personal Paths**: Never commit `data/`, `*.env`, `scout/web_adapter/com.local.lead_scout_host.json`, or machine-specific paths (`C:\Users\<name>`, `/Users/<name>`, `/home/<name>`). On Windows, `install_host.py` stores the resolved Python executable outside the repo in `%LOCALAPPDATA%\LinkLinkedIn\python_exe`.
4. **Single Logic Source**: Keep business logic inside `linkedin_mcp/cleaner.py`, `linkedin_mcp/bridge_client.py`, and `linkedin_mcp/server.py`; CLI and MCP surfaces must share the same handlers without duplicating parsing logic.
5. **Attribution Preservation**: Keep [ACKNOWLEDGMENTS.md](ACKNOWLEDGMENTS.md) and its links in [README.md](README.md) and [README.zh-CN.md](README.zh-CN.md) intact.
