# Contributing to LinkLinkedIn

Thank you for helping improve **LinkLinkedIn**! This repository is intentionally designed as a thin, strictly read-only intelligence layer over your logged-in Chrome tab.

## Scope & Design Principles

1. **Strictly Read-Only**: PRs must never add automated clicks, form submissions, messaging, connection requests, reactions, or private Voyager API calls.
2. **Zero Hardcoded CSS Class Tables**: Prefer semantic DOM landmarks (`<main>`, `<section>`, `<h1>/<h2>`, `<dl>`, `[role="listitem"]`, `href` patterns) over LinkedIn's dynamic StyleX class hashes.
3. **Multi-Language First**: When adding noise filters or field mappings in `linkedin_mcp/cleaner.py`, add corresponding offline fixtures in `mcp_tests/test_linkedin_mcp.py`.
4. **No Personal Paths or Secrets**: Never commit `data/`, `.env*`, browser profiles, cookies, or absolute user paths.
5. **Preserve Attribution**: Any external open-source code or architectural pattern adapted into this repo must be credited in [ACKNOWLEDGMENTS.md](ACKNOWLEDGMENTS.md) and `.loud-on-github.json`.

## Development Workflow

```bash
git clone https://github.com/WoodSettler/LinkLinkedIn.git
cd LinkLinkedIn
pip install -e .

# Run full offline test suite (required before opening a PR)
python -B -m unittest discover -s mcp_tests -t . -v
node mcp_tests/test_content_sensor.mjs
```

## Documentation Sync

When modifying user-facing flags, tools, or setup instructions:
- Update both [README.md](README.md) and [README.zh-CN.md](README.zh-CN.md) (keeping H2 structure aligned).
- Keep [AGENTS.md](AGENTS.md), [llms.txt](llms.txt), and [skills/linklinkedin/SKILL.md](skills/linklinkedin/SKILL.md) consistent with actual CLI/MCP entrypoints.
