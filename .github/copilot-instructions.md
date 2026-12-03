# GitHub Copilot Instructions — LinkLinkedIn

Follow [AGENTS.md](../AGENTS.md) as the single operational source of truth for this repository.

## Core Constraints

- **Strictly Read-Only**: LinkLinkedIn exposes only 7 read-only operations (`linkedin_status`, `linkedin_get_person`, `linkedin_get_company`, `linkedin_search_posts`, `linkedin_search_companies`, `linkedin_search_people`, `linkedin_get_post_comments`). Do not introduce clicks, form fills, messaging, connection requests, or private Voyager API calls.
- **Shared Business Logic**: Keep DOM cleaning in `linkedin_mcp/cleaner.py`, bridge RPC in `linkedin_mcp/bridge_client.py`, and shared read-only tool handlers in `linkedin_mcp/server.py`. Both `linkedin_mcp/cli.py` and `linkedin_mcp/mcp_server.py` must reuse those handlers.
- **Offline Verification**: Always run `python -B -m unittest discover -s mcp_tests -t . -v` and `node mcp_tests/test_content_sensor.mjs` before committing.
- **Hygiene & Attribution**: Never commit runtime artifacts (`data/`, `scout/web_adapter/com.local.lead_scout_host.json`) or personal local paths. Keep [ACKNOWLEDGMENTS.md](../ACKNOWLEDGMENTS.md) linked from both [README.md](../README.md) and [README.zh-CN.md](../README.zh-CN.md).
