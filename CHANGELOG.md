# Changelog

All notable changes to **LinkLinkedIn** are documented in this file.

## [2.1.0] - 2026-12-03

### Added
- Multi-platform AI-era invocation surfaces:
  - `agentskills.io`-compliant Agent Skill at `skills/linklinkedin/SKILL.md` (with bundled `scripts/linklinkedin_cli.py` wrapper).
  - Deterministic `--json` CLI (`linkedin_mcp/cli.py`, console entrypoint `linklinkedin-cli`) sharing the exact same 5 strictly read-only handlers as the MCP server with deterministic exit codes (`0` / `1` / `2`).
  - Standard `linkedin_mcp/mcp_server.py` shim alongside `linkedin_mcp/server.py`.
- AI/human discoverability & governance artifacts: `AGENTS.md`, `llms.txt`, `.github/copilot-instructions.md`, `ACKNOWLEDGMENTS.md`, `CONTRIBUTING.md`, `CHANGELOG.md`, and `.loud-on-github.json`.
- Offline unit tests covering the deterministic `--json` CLI, `install_host.py` Windows `%LOCALAPPDATA%` path isolation, and `mcp_server` shim.

### Changed
- On Windows, `scout/web_adapter/install_host.py` and `scout/web_adapter/run_host.cmd` now store the resolved Python executable in `%LOCALAPPDATA%\LinkLinkedIn\python_exe` instead of inside the repository tree, keeping the workspace completely free of personal local paths.
- Synchronized top language switchers and added permanent `ACKNOWLEDGMENTS.md` attribution links across `README.md` and `README.zh-CN.md`.

## [2.0.0] - 2026-12-03

### Added
- Initial public release of **LinkLinkedIn**: strictly read-only LinkedIn MCP Server (`linkedin_status`, `linkedin_get_person`, `linkedin_get_company`, `linkedin_search_posts`, `linkedin_search_companies`) over a Chrome MV3 `ISOLATED`-world Native Messaging bridge.
- Two-stage DOM denoising (`extension-mv3/content_sensor.js` + `linkedin_mcp/cleaner.py`) supporting 9 LinkedIn UI languages (EN/ZH/JA/DE/FR/ES/PT/NL/IT) and automatic inner scroll container discovery.
- Cross-platform Native Messaging host installer (`linklinkedin-install-host`) and 100% offline Python + Node.js fixture test suite.
