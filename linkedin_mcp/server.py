"""Strictly Read-Only LinkedIn Intelligence MCP Server.

Drives the user's already-logged-in Chrome tab via the MV3 ISOLATED Native Messaging bridge.
Focused exclusively on two high-signal read workflows:
  1. Known person or company -> deep intelligence enrichment (verified current role, full experience, about, recent posts)
  2. Topic/keyword -> clean content stream search (relevance or latest, with real named /in/ author links)
"""

from __future__ import annotations

import json
import re
import urllib.parse
from datetime import datetime, timezone
from typing import Any, Dict

try:
    from mcp.server.mcpserver import MCPServer as _MCPServer
except ImportError:  # mcp 1.x fallback
    from mcp.server.fastmcp import FastMCP as _MCPServer

from linkedin_mcp.bridge_client import BridgeError, ChallengeGateError, LinkedInBridgeClient
from linkedin_mcp.cleaner import (
    parse_company_profile,
    parse_company_search,
    parse_people_search,
    parse_person_profile,
    parse_post_comments,
    parse_posts_stream,
    resolve_company_slug,
    resolve_person_slug,
    resolve_post_url,
)

mcp = _MCPServer(
    "linklinkedin",
    instructions=(
        "LinkLinkedIn: Strictly read-only LinkedIn intelligence MCP server operating over the user's logged-in Chrome tab. "
        "Outputs are pre-cleaned of LinkedIn UI chrome, screen-reader duplicates, verification banners, and tracking params "
        "across multiple LinkedIn UI languages (EN/ZH/JA/DE/FR/ES/PT/NL/IT). "
        "Use linkedin_status first if unsure whether a LinkedIn tab is open. "
        "Prefer targeted section flags (include_experience_detail, include_posts) only when deeper detail is needed."
    ),
)

_client = LinkedInBridgeClient()

_COMPANY_SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}$")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _as_json(payload: Dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _error_payload(exc: Exception) -> str:
    if isinstance(exc, ChallengeGateError):
        return _as_json(
            {
                "ok": False,
                "error_type": "challenge_gate",
                "reason": exc.reason,
                "url": exc.url,
                "action_required": "LinkedIn showed a login/verification gate. Please complete it manually in Chrome before retrying.",
            }
        )
    if isinstance(exc, BridgeError):
        return _as_json({"ok": False, "error_type": "bridge_error", "message": str(exc)})
    return _as_json({"ok": False, "error_type": type(exc).__name__, "message": str(exc)})


@mcp.tool()
def linkedin_status() -> str:
    """Check whether the Chrome MV3 extension bridge is connected and an authenticated LinkedIn tab is available."""
    try:
        tab = _client.find_tab(refresh=True)
        probe = _client.extract(mode="auto")
        return _as_json(
            {
                "ok": True,
                "fetched_at": _utc_now_iso(),
                "tab_id": tab.get("tab_id"),
                "url": probe.get("url") or tab.get("url"),
                "title": probe.get("title") or tab.get("title"),
                "challenge_detected": bool(probe.get("challenge_detected")),
                "scroll_container": probe.get("scroll"),
            }
        )
    except Exception as exc:
        return _error_payload(exc)


@mcp.tool()
def linkedin_get_person(
    profile: str,
    include_experience_detail: bool = False,
    include_posts: bool = False,
    max_posts: int = 5,
) -> str:
    """Read a cleaned, structured LinkedIn person profile by username/slug or /in/ URL.

    Follows the 'one section = one navigation' principle:
    - Base call navigates once to /in/<slug>/ and scrolls to hydrate About & Experience.
    - Set include_experience_detail=True to also navigate to /in/<slug>/details/experience/ for full untruncated tenure history.
    - Set include_posts=True to also navigate to /in/<slug>/recent-activity/all/ for recent authored posts.
    """
    try:
        slug = resolve_person_slug(profile)
        base_url = f"https://www.linkedin.com/in/{slug}/"
        overview_raw = _client.navigate_and_extract(base_url, mode="person", scroll_steps=2, scroll_delta_y=900)

        experience_raw = None
        if include_experience_detail:
            exp_url = f"https://www.linkedin.com/in/{slug}/details/experience/"
            experience_raw = _client.navigate_and_extract(exp_url, mode="person", scroll_steps=1, scroll_delta_y=900)

        posts_raw = None
        if include_posts:
            posts_url = f"https://www.linkedin.com/in/{slug}/recent-activity/all/"
            scrolls = 1 if max_posts <= 5 else 2
            posts_raw = _client.navigate_and_extract(
                posts_url,
                mode="posts",
                scroll_steps=scrolls,
                scroll_delta_y=1000,
                options={"max_posts": max(1, min(max_posts, 20))},
            )

        cleaned = parse_person_profile(
            overview_raw=overview_raw,
            experience_raw=experience_raw,
            posts_raw=posts_raw,
            max_posts=max(1, min(max_posts, 20)),
        )
        return _as_json({"ok": True, "fetched_at": _utc_now_iso(), "person": cleaned})
    except Exception as exc:
        return _error_payload(exc)


@mcp.tool()
def linkedin_get_company(
    company: str,
    include_posts: bool = False,
    max_posts: int = 5,
) -> str:
    """Read a cleaned, structured LinkedIn company profile by slug or /company/ URL.

    - Base call navigates to /company/<slug>/about/ to retrieve verified About, industry, size, headquarters, and website.
    - Set include_posts=True to also navigate to /company/<slug>/posts/?feedView=all for recent official company updates.
    """
    try:
        slug = resolve_company_slug(company)
        about_url = f"https://www.linkedin.com/company/{slug}/about/"
        about_raw = _client.navigate_and_extract(about_url, mode="company", scroll_steps=1, scroll_delta_y=700)

        posts_raw = None
        if include_posts:
            posts_url = f"https://www.linkedin.com/company/{slug}/posts/?feedView=all"
            scrolls = 1 if max_posts <= 5 else 2
            posts_raw = _client.navigate_and_extract(
                posts_url,
                mode="posts",
                scroll_steps=scrolls,
                scroll_delta_y=1000,
                options={"max_posts": max(1, min(max_posts, 20))},
            )

        cleaned = parse_company_profile(
            about_raw=about_raw,
            posts_raw=posts_raw,
            max_posts=max(1, min(max_posts, 20)),
        )
        return _as_json({"ok": True, "fetched_at": _utc_now_iso(), "company": cleaned})
    except Exception as exc:
        return _error_payload(exc)


@mcp.tool()
def linkedin_search_posts(
    keywords: str,
    sort_by: str = "relevance",
    date_posted: str = "",
    max_scrolls: int = 2,
    limit: int = 12,
) -> str:
    """Search LinkedIn's content/posts stream by topic or keywords and return noise-free posts with real author /in/ URLs.

    Args:
        keywords: Search phrase or boolean query (e.g., '"Zespri" marketing', 'AI agent supply chain').
        sort_by: 'relevance' (default) or 'date_posted' (latest).
        date_posted: Optional recency filter: '', 'past-24h', 'past-week', or 'past-month'.
        max_scrolls: Number of inner-container scroll steps (0-5) to load additional posts.
        limit: Maximum number of cleaned posts to return (1-25).
    """
    try:
        q = (keywords or "").strip()
        if not q:
            raise ValueError("keywords must be non-empty")

        sort_norm = (sort_by or "relevance").strip().lower()
        if sort_norm not in {"relevance", "date_posted"}:
            raise ValueError("sort_by must be 'relevance' or 'date_posted'")

        date_norm = (date_posted or "").strip().lower()
        if date_norm and date_norm not in {"past-24h", "past-week", "past-month"}:
            raise ValueError("date_posted must be '', 'past-24h', 'past-week', or 'past-month'")

        params: Dict[str, str] = {"keywords": q, "sortBy": sort_norm}
        if date_norm:
            params["datePosted"] = date_norm

        url = f"https://www.linkedin.com/search/results/content/?{urllib.parse.urlencode(params)}"
        bounded_scrolls = max(0, min(int(max_scrolls), 5))
        bounded_limit = max(1, min(int(limit), 25))

        raw = _client.navigate_and_extract(
            url,
            mode="posts",
            scroll_steps=bounded_scrolls,
            scroll_delta_y=1100,
            options={"max_posts": bounded_limit + 5},
        )
        posts = parse_posts_stream(raw, limit=bounded_limit)
        return _as_json(
            {
                "ok": True,
                "fetched_at": _utc_now_iso(),
                "query": q,
                "sort_by": sort_norm,
                "date_posted": date_norm or None,
                "count": len(posts),
                "posts": posts,
            }
        )
    except Exception as exc:
        return _error_payload(exc)


@mcp.tool()
def linkedin_search_companies(keywords: str, limit: int = 8) -> str:
    """Search LinkedIn company pages by name/keyword to resolve exact /company/<slug>/ URLs before deep-reading."""
    try:
        q = (keywords or "").strip()
        if not q:
            raise ValueError("keywords must be non-empty")
        bounded_limit = max(1, min(int(limit), 20))
        url = f"https://www.linkedin.com/search/results/companies/?{urllib.parse.urlencode({'keywords': q})}"
        raw = _client.navigate_and_extract(
            url,
            mode="company_search",
            scroll_steps=1,
            scroll_delta_y=800,
            options={"max_results": bounded_limit + 4},
        )
        companies = parse_company_search(raw, limit=bounded_limit)
        return _as_json({"ok": True, "fetched_at": _utc_now_iso(), "query": q, "count": len(companies), "companies": companies})
    except Exception as exc:
        return _error_payload(exc)


@mcp.tool()
def linkedin_search_people(
    keywords: str = "",
    company: str = "",
    max_scrolls: int = 1,
    limit: int = 10,
    include_anonymous: bool = False,
) -> str:
    """Search LinkedIn people or discover employees/decision-makers at a target company (strictly read-only).

    Smart read-only routing:
    - When `company` is a canonical company slug (e.g., 'microsoft') or `/company/<slug>/` URL,
      navigates directly to `/company/<slug>/people/` (with `?keywords=...` if `keywords` is set),
      which surfaces real named `/in/<slug>/` profiles associated with that company.
    - Otherwise navigates to `/search/results/people/?keywords=...`.
    - Returns cleaned candidate cards with `extra_lines` preserved so the calling agent can perform
      semantic role/current-vs-past disambiguation before calling `linkedin_get_person`.
    """
    try:
        q = (keywords or "").strip()
        co = (company or "").strip()
        if not q and not co:
            raise ValueError("At least one of 'keywords' or 'company' must be non-empty")

        bounded_scrolls = max(0, min(int(max_scrolls), 5))
        bounded_limit = max(1, min(int(limit), 25))

        route_used = "global_people_search"
        resolved_company_slug = ""

        if co and ("linkedin.com/company/" in co.lower() or _COMPANY_SLUG_RE.match(co)):
            resolved_company_slug = resolve_company_slug(co)
            route_used = "company_people"
            url = f"https://www.linkedin.com/company/{urllib.parse.quote(resolved_company_slug)}/people/"
            if q:
                url = f"{url}?{urllib.parse.urlencode({'keywords': q})}"
        else:
            combined_q = " ".join(part for part in (co, q) if part).strip()
            url = f"https://www.linkedin.com/search/results/people/?{urllib.parse.urlencode({'keywords': combined_q})}"

        raw = _client.navigate_and_extract(
            url,
            mode="people_search",
            scroll_steps=bounded_scrolls,
            scroll_delta_y=950,
            options={"max_results": bounded_limit + 15},
        )
        parsed = parse_people_search(raw, limit=bounded_limit, include_anonymous=bool(include_anonymous))
        people = parsed["people"]
        return _as_json(
            {
                "ok": True,
                "fetched_at": _utc_now_iso(),
                "route_used": route_used,
                "url": raw.get("url") or url,
                "query": q or None,
                "company": resolved_company_slug or (co or None),
                "associated_members": parsed["associated_members"] or None,
                "count": len(people),
                "anonymous_omitted_count": parsed["anonymous_omitted_count"],
                "people": people,
            }
        )
    except Exception as exc:
        return _error_payload(exc)


@mcp.tool()
def linkedin_get_post_comments(
    post_url: str,
    max_scrolls: int = 1,
    limit: int = 20,
) -> str:
    """Read a LinkedIn post and its visible comments (strictly read-only, zero clicks).

    Accepts a canonical `/feed/update/urn:li:.../` URL, a `/posts/...` URL, or a bare
    `urn:li:activity:...` / `urn:li:ugcPost:...` identifier. Returns the cleaned post body
    plus deduplicated visible comments with commenter `/in/<slug>/` links and external URLs
    so the calling agent can analyze buyer pain points and active discussants.
    """
    try:
        target_url = resolve_post_url(post_url)
        bounded_scrolls = max(0, min(int(max_scrolls), 5))
        bounded_limit = max(1, min(int(limit), 50))

        raw = _client.navigate_and_extract(
            target_url,
            mode="post_comments",
            scroll_steps=bounded_scrolls,
            scroll_delta_y=950,
            options={"max_comments": bounded_limit + 10},
        )
        parsed = parse_post_comments(raw, limit=bounded_limit)
        comments = parsed["comments"]
        return _as_json(
            {
                "ok": True,
                "fetched_at": _utc_now_iso(),
                "post_url": parsed["post_url"] or target_url,
                "post": parsed["post"],
                "comment_count": len(comments),
                "comments": comments,
            }
        )
    except Exception as exc:
        return _error_payload(exc)


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
