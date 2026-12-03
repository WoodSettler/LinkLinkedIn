#!/usr/bin/env python3
"""Deterministic JSON CLI for LinkLinkedIn (strictly read-only).

Wraps the exact same 5 read-only handlers exposed by `linkedin_mcp.server` so MCP clients,
coding agents, and terminal scripts share a single source of truth.

Exit codes:
  0 — Operation succeeded (`ok: true`)
  1 — Runtime / bridge / challenge-gate error (`ok: false`)
  2 — Invalid CLI arguments or input validation error (`ValueError`)
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Optional, Sequence

from linkedin_mcp import server as mcp_handlers


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="linklinkedin-cli",
        description="Strictly read-only LinkedIn intelligence CLI over the LinkLinkedIn Chrome MV3 bridge.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit compact machine-parseable JSON output (stdout is always valid JSON).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def _add_json_flag(p: argparse.ArgumentParser) -> None:
        p.add_argument(
            "--json",
            dest="sub_json",
            action="store_true",
            help="Emit machine-parseable JSON output.",
        )

    p_status = sub.add_parser("status", help="Check Chrome extension bridge health and active LinkedIn tab.")
    _add_json_flag(p_status)

    p_person = sub.add_parser("get-person", help="Read a cleaned LinkedIn person profile by slug or /in/ URL.")
    p_person.add_argument("profile", help="LinkedIn username/slug or https://www.linkedin.com/in/<slug>/ URL")
    p_person.add_argument(
        "--include-experience-detail",
        action="store_true",
        help="Also navigate to /details/experience/ for full untruncated tenure history.",
    )
    p_person.add_argument(
        "--include-posts",
        action="store_true",
        help="Also navigate to /recent-activity/all/ for recent authored posts.",
    )
    p_person.add_argument("--max-posts", type=int, default=5, help="Max posts when --include-posts is set (1-20).")
    _add_json_flag(p_person)

    p_company = sub.add_parser("get-company", help="Read a cleaned LinkedIn company profile by slug or /company/ URL.")
    p_company.add_argument("company", help="LinkedIn company slug or https://www.linkedin.com/company/<slug>/ URL")
    p_company.add_argument(
        "--include-posts",
        action="store_true",
        help="Also navigate to /posts/?feedView=all for recent official company updates.",
    )
    p_company.add_argument("--max-posts", type=int, default=5, help="Max posts when --include-posts is set (1-20).")
    _add_json_flag(p_company)

    p_posts = sub.add_parser("search-posts", help="Search LinkedIn content/posts by topic or keywords.")
    p_posts.add_argument("keywords", help="Search phrase or boolean query.")
    p_posts.add_argument(
        "--sort-by",
        choices=("relevance", "date_posted"),
        default="relevance",
        help="Sort order (default: relevance).",
    )
    p_posts.add_argument(
        "--date-posted",
        choices=("", "past-24h", "past-week", "past-month"),
        default="",
        help="Optional recency filter.",
    )
    p_posts.add_argument("--max-scrolls", type=int, default=2, help="Inner-container scroll steps (0-5).")
    p_posts.add_argument("--limit", type=int, default=12, help="Max cleaned posts to return (1-25).")
    _add_json_flag(p_posts)

    p_companies = sub.add_parser("search-companies", help="Search LinkedIn companies to resolve canonical /company/<slug>/ URLs.")
    p_companies.add_argument("keywords", help="Company name or keyword.")
    p_companies.add_argument("--limit", type=int, default=8, help="Max company results (1-20).")
    _add_json_flag(p_companies)

    p_people = sub.add_parser(
        "search-people",
        help="Search LinkedIn people or discover employees/decision-makers at a company slug/URL.",
    )
    p_people.add_argument("keywords", nargs="?", default="", help="Role or search keywords (optional when --company is set).")
    p_people.add_argument("--company", default="", help="Company slug, /company/ URL, or company name.")
    p_people.add_argument("--max-scrolls", type=int, default=1, help="Inner-container scroll steps (0-5).")
    p_people.add_argument("--limit", type=int, default=10, help="Max people results to return (1-25).")
    p_people.add_argument(
        "--include-anonymous",
        action="store_true",
        help="Include obfuscated 'LinkedIn Member' cards without /in/ URLs.",
    )
    _add_json_flag(p_people)

    p_comments = sub.add_parser(
        "get-post-comments",
        help="Read a LinkedIn post and its visible comments by /feed/update/ URL, /posts/ URL, or URN.",
    )
    p_comments.add_argument("post_url", help="LinkedIn post URL or urn:li:activity:... / urn:li:ugcPost:... identifier.")
    p_comments.add_argument("--max-scrolls", type=int, default=1, help="Inner-container scroll steps (0-5).")
    p_comments.add_argument("--limit", type=int, default=20, help="Max visible comments to return (1-50).")
    _add_json_flag(p_comments)

    return parser


def _dispatch(args: argparse.Namespace) -> str:
    if args.command == "status":
        return mcp_handlers.linkedin_status()
    if args.command == "get-person":
        return mcp_handlers.linkedin_get_person(
            profile=args.profile,
            include_experience_detail=args.include_experience_detail,
            include_posts=args.include_posts,
            max_posts=args.max_posts,
        )
    if args.command == "get-company":
        return mcp_handlers.linkedin_get_company(
            company=args.company,
            include_posts=args.include_posts,
            max_posts=args.max_posts,
        )
    if args.command == "search-posts":
        return mcp_handlers.linkedin_search_posts(
            keywords=args.keywords,
            sort_by=args.sort_by,
            date_posted=args.date_posted,
            max_scrolls=args.max_scrolls,
            limit=args.limit,
        )
    if args.command == "search-companies":
        return mcp_handlers.linkedin_search_companies(
            keywords=args.keywords,
            limit=args.limit,
        )
    if args.command == "search-people":
        return mcp_handlers.linkedin_search_people(
            keywords=args.keywords,
            company=args.company,
            max_scrolls=args.max_scrolls,
            limit=args.limit,
            include_anonymous=args.include_anonymous,
        )
    if args.command == "get-post-comments":
        return mcp_handlers.linkedin_get_post_comments(
            post_url=args.post_url,
            max_scrolls=args.max_scrolls,
            limit=args.limit,
        )
    raise ValueError(f"Unknown command: {args.command}")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    raw = _dispatch(args)

    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        print(raw)
        return 1

    print(json.dumps(payload, ensure_ascii=False, indent=2))
    if payload.get("ok") is True:
        return 0
    if payload.get("error_type") == "ValueError":
        return 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
