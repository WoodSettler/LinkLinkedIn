# Changelog

All notable changes to **LinkLinkedIn** are documented in this file.

## [2.3.0] - 2026-12-03

### Added
- `linkedin_get_post_comments` / `linklinkedin-cli get-post-comments`: strictly read-only post & visible comments extractor accepting `/feed/update/...`, `/posts/...`, or bare `urn:li:activity:` / `urn:li:ugcPost:` identifiers, returning cleaned post text plus deduplicated commenter `/in/<slug>/` links, `is_author_reply` flags, timestamps, engagement, and external links (zero clicks).
- Support for `/showcase/<slug>/` LinkedIn brand page URLs alongside `/company/` and `/in/` in `normalize_url` and post/comment parsers.
- Offline Python & JS unit tests covering both semantic comment containers and 2026 SDUI flat tail comment extraction.

## [2.2.0] - 2026-12-03

### Added
- `linkedin_search_people` / `linklinkedin-cli search-people`: strictly read-only people and company decision-maker discovery supporting both company-scoped `/company/<slug>/people/?keywords=...` and global `/search/results/people/` routes, preserving clean `extra_lines` and `anonymous_omitted_count` for calling-agent semantic disambiguation.
- Provenance & deduplication metadata across tool outputs: canonical `slug` on person/company/company-search records and UTC ISO-8601 `fetched_at` timestamps across all 6 read-only tools.
- Offline Python & JS unit test coverage for `people_search` (2026 LinkedIn SDUI company people + global people search + multi-language anonymous member handling).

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
