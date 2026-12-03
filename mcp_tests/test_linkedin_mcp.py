"""Offline unit tests for LinkLinkedIn cleaning purity, multi-language support, security guards, and MCP surface."""

from __future__ import annotations

import asyncio
import unittest
from pathlib import Path

from linkedin_mcp.bridge_client import validate_linkedin_url
from linkedin_mcp.cleaner import (
    clean_lines,
    normalize_url,
    parse_company_profile,
    parse_company_search,
    parse_engagement,
    parse_people_search,
    parse_person_profile,
    parse_post_comments,
    parse_posts_stream,
    resolve_company_slug,
    resolve_person_slug,
    resolve_post_url,
)
from linkedin_mcp.server import mcp
from scout.web_adapter.install_host import derive_extension_id

REPO_ROOT = Path(__file__).resolve().parents[1]


class TestLinkedInCleaner(unittest.TestCase):
    def test_url_normalization_and_slug_resolution(self) -> None:
        self.assertEqual(
            normalize_url("https://www.linkedin.com/in/jane-doe/?miniProfileUrn=urn%3Ali%3Afsd_profile%3A123&trk=foo"),
            "https://www.linkedin.com/in/jane-doe/",
        )
        self.assertEqual(
            normalize_url("https://www.linkedin.com/company/acme-agtech/about/?lipi=abc"),
            "https://www.linkedin.com/company/acme-agtech/",
        )
        self.assertEqual(
            normalize_url("https://example.com/report?id=42&utm_source=linkedin&trk=feed"),
            "https://example.com/report?id=42",
        )
        self.assertEqual(resolve_person_slug("https://www.linkedin.com/in/jane-doe/details/experience/"), "jane-doe")
        self.assertEqual(resolve_person_slug("jane-doe"), "jane-doe")
        self.assertEqual(resolve_company_slug("https://www.linkedin.com/company/acme-agtech/posts/"), "acme-agtech")
        self.assertEqual(resolve_company_slug("acme-agtech"), "acme-agtech")

    def test_denoising_strips_banners_badges_and_duplicates(self) -> None:
        noisy = [
            "0 notifications",
            "Jane Doe · 3rd+",
            "He/Him",
            "Jane has a verification. You can add one too. Verify for free in 2 minutes to build credibility. Verify now",
            "VP of Marketing VP of Marketing",
            "VP of Marketing",
            "Singapore · Contact info",
            "Connect",
            "Message",
            "More",
            "Follow",
            "3 reactions 3",
            "Show all 12 experiences",
        ]
        cleaned = clean_lines(noisy)
        self.assertEqual(cleaned, ["Jane Doe · 3rd+", "VP of Marketing", "Singapore", "3 reactions"])

    def test_person_profile_2026_stylex_fixture(self) -> None:
        overview_raw = {
            "url": "https://www.linkedin.com/in/alex-rivera/?miniProfileUrn=urn:li:123",
            "title": "Alex Rivera | LinkedIn",
            "sections": [
                {
                    "heading": "0 notifications",
                    "lines": ["0 notifications"],
                    "items": [],
                    "links": [],
                },
                {
                    "heading": "Alex Rivera • 3rd+",
                    "lines": [
                        "Alex Rivera • 3rd+",
                        "He/Him",
                        "Alex has a verification. You can add one too. Verify for free in 2 minutes to build credibility. Verify now",
                        "VP of Product & Sustainability at Acme AgTech",
                        "Singapore · Contact info",
                        "500+ connections",
                        "Connect",
                        "Message",
                        "More",
                    ],
                    "items": [],
                    "links": [],
                },
                {
                    "heading": "About",
                    "lines": [
                        "About",
                        "Product leader building climate-resilient sensing platforms for modern horticulture.",
                        "...see more",
                    ],
                    "items": [],
                    "links": [],
                },
                {
                    "heading": "People also viewed",
                    "lines": ["People also viewed", "Random Unrelated Person", "Connect"],
                    "items": [],
                    "links": [],
                },
            ],
        }
        experience_raw = {
            "url": "https://www.linkedin.com/in/alex-rivera/details/experience/",
            "sections": [
                {
                    "heading": "Experience",
                    "lines": ["Experience"],
                    "items": [
                        {
                            "lines": [
                                "VP of Product & Sustainability",
                                "VP of Product & Sustainability",
                                "Acme AgTech · Full-time",
                                "Apr 2021 - Present · 5 yrs 8 mos",
                                "Singapore · Hybrid",
                                "Leading global product strategy, sensor roadmap, and sustainability.",
                            ],
                            "links": [],
                        },
                        {
                            "lines": [
                                "Director of Product",
                                "Contoso Foods · Full-time",
                                "Jan 2016 - Mar 2021 · 5 yrs 3 mos",
                                "Singapore",
                            ],
                            "links": [],
                        },
                    ],
                }
            ],
        }

        prof = parse_person_profile(overview_raw, experience_raw=experience_raw)
        self.assertEqual(prof["slug"], "alex-rivera")
        self.assertEqual(prof["profile_url"], "https://www.linkedin.com/in/alex-rivera/")
        self.assertEqual(prof["name"], "Alex Rivera")
        self.assertEqual(prof["headline"], "VP of Product & Sustainability at Acme AgTech")
        self.assertEqual(prof["location"], "Singapore")
        self.assertEqual(prof["current_title"], "VP of Product & Sustainability")
        self.assertEqual(prof["current_company"], "Acme AgTech")
        self.assertEqual(prof["about"], "Product leader building climate-resilient sensing platforms for modern horticulture.")
        self.assertEqual(len(prof["experiences"]), 2)
        self.assertTrue(prof["experiences"][0]["is_current"])
        self.assertFalse(prof["experiences"][1]["is_current"])
        self.assertNotIn("Verify for free", str(prof))
        self.assertNotIn("Random Unrelated Person", str(prof))

    def test_company_profile_fixture(self) -> None:
        about_raw = {
            "url": "https://www.linkedin.com/company/acme-agtech/about/",
            "title": "Acme AgTech: About | LinkedIn",
            "top_headings": ["Acme AgTech", "Overview"],
            "definition_pairs": [
                {"key": "Website", "value": "https://www.acme-agtech.example", "links": [{"href": "https://www.acme-agtech.example/?utm_source=li", "text": "acme-agtech.example"}]},
                {"key": "Phone", "value": "+1-555-0100", "links": []},
                {"key": "Industry", "value": "Industrial Automation", "links": []},
                {"key": "Company size", "value": "51-200 employees", "links": []},
                {"key": "Headquarters", "value": "Rotterdam, South Holland", "links": []},
                {"key": "Founded", "value": "2018", "links": []},
            ],
            "sections": [
                {
                    "heading": "Acme AgTech",
                    "lines": ["Acme AgTech", "Real-time sensing and automation for greenhouse growers.", "12,000 followers", "Follow"],
                    "links": [],
                },
                {
                    "heading": "Overview",
                    "lines": [
                        "Overview",
                        "Acme AgTech provides remote crop monitoring and irrigation telemetry for commercial greenhouses.",
                        "Website",
                        "https://www.acme-agtech.example",
                    ],
                    "links": [],
                },
            ],
        }
        co = parse_company_profile(about_raw)
        self.assertEqual(co["slug"], "acme-agtech")
        self.assertEqual(co["company_url"], "https://www.linkedin.com/company/acme-agtech/")
        self.assertEqual(co["name"], "Acme AgTech")
        self.assertEqual(co["industry"], "Industrial Automation")
        self.assertEqual(co["website"], "https://www.acme-agtech.example/")
        self.assertEqual(co["phone"], "+1-555-0100")
        self.assertEqual(co["headquarters"], "Rotterdam, South Holland")
        self.assertEqual(co["followers"], "12,000 followers")
        self.assertIn("remote crop monitoring", co["about"])
        self.assertNotIn("Website", co["about"])

    def test_posts_stream_and_engagement_dedup(self) -> None:
        raw_feed = {
            "url": "https://www.linkedin.com/search/results/content/?keywords=automation",
            "posts": [
                {
                    "urn": "urn:li:activity:7123456789012345678",
                    "lines": [
                        "Jordan Lee • 3rd+",
                        "Head of Robotics at Acme AgTech",
                        "2d • Edited",
                        "Follow",
                        "Excited to share our Q4 greenhouse automation benchmark across 12 grower sites!",
                        "Full report below.",
                        "…more",
                        "3 reactions 3",
                        "Like",
                        "Comment",
                        "Repost",
                        "Send",
                    ],
                    "links": [
                        {"href": "https://www.linkedin.com/in/jordan-lee?miniProfileUrn=abc", "text": "Jordan Lee • 3rd+"},
                        {"href": "https://example.org/case-study?utm_medium=social&id=9", "text": "Case Study"},
                    ],
                    "engagement_hints": ["3 reactions 3", "12 comments", "4 reposts"],
                },
                {
                    "urn": "urn:li:activity:7123456789012345678",
                    "lines": ["Jordan Lee", "2d", "Excited to share our Q4 greenhouse automation benchmark across 12 grower sites!"],
                    "links": [{"href": "https://www.linkedin.com/in/jordan-lee", "text": "Jordan Lee"}],
                    "engagement_hints": ["3 reactions"],
                },
            ],
        }
        posts = parse_posts_stream(raw_feed, limit=10)
        self.assertEqual(len(posts), 1)
        p = posts[0]
        self.assertEqual(p["author_name"], "Jordan Lee")
        self.assertEqual(p["author_url"], "https://www.linkedin.com/in/jordan-lee/")
        self.assertEqual(p["author_headline"], "Head of Robotics at Acme AgTech")
        self.assertEqual(p["posted_at"], "2d")
        self.assertEqual(
            p["text"],
            "Excited to share our Q4 greenhouse automation benchmark across 12 grower sites!\nFull report below.",
        )
        self.assertEqual(p["engagement"], {"reactions": 3, "comments": 12, "reposts": 4})
        self.assertEqual(p["post_url"], "https://www.linkedin.com/feed/update/urn:li:activity:7123456789012345678/")
        self.assertEqual(p["external_links"], ["https://example.org/case-study?id=9"])
        self.assertEqual(parse_engagement(["1.2K reactions", "45 comments", "10 reposts"]), {"reactions": 1200, "comments": 45, "reposts": 10})

    def test_company_search_parser(self) -> None:
        raw = {
            "results": [
                {
                    "lines": ["Acme AgTech", "Industrial Automation • Rotterdam", "12K followers", "Follow", "Smart crop telemetry."],
                    "links": [{"href": "https://www.linkedin.com/company/acme-agtech/?trk=search", "text": "Acme AgTech"}],
                }
            ]
        }
        res = parse_company_search(raw)
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]["slug"], "acme-agtech")
        self.assertEqual(res[0]["company_url"], "https://www.linkedin.com/company/acme-agtech/")
        self.assertEqual(res[0]["followers"], "12K followers")
        self.assertEqual(res[0]["summary"], "Smart crop telemetry.")

    def test_live_2026_regressions_packed_posts_and_grouped_experience(self) -> None:
        feed = {
            "posts": [
                {
                    "urn": "urn:li:activity:7534167774491811840",
                    "lines": [
                        "Acme AgTech 5,789 followers 1h •",
                        "When did your first irrigation cycle start this morning?",
                        "A new irrigation module is coming soon.",
                        "# irrigation # cropsteering",
                    ],
                    "links": [
                        {"href": "https://www.linkedin.com/company/acme-agtech/posts", "text": "Acme AgTech 5,789 followers"},
                    ],
                    "engagement_hints": [],
                },
                {
                    "urn": "urn:li:activity:7530562138344669184",
                    "lines": [
                        "NorthStar Robotics collaborated on this",
                        "Partner Greenhouse Co 1,040 followers 1w • Edited •",
                        "Our Robotics Tech Tour has just wrapped up!",
                    ],
                    "links": [
                        {"href": "https://www.linkedin.com/company/northstar-robotics/", "text": "NorthStar Robotics"},
                    ],
                    "engagement_hints": ["17 reactions", "3 comments"],
                },
            ]
        }
        posts = parse_posts_stream(feed, limit=5)
        self.assertEqual(len(posts), 2)
        self.assertEqual(posts[0]["author_name"], "Acme AgTech")
        self.assertEqual(posts[0]["author_url"], "https://www.linkedin.com/company/acme-agtech/")
        self.assertEqual(posts[0]["author_headline"], "")
        self.assertEqual(posts[0]["posted_at"], "1h")
        self.assertTrue(posts[0]["text"].startswith("When did your first irrigation cycle start this morning?"))
        self.assertIn("#irrigation #cropsteering", posts[0]["text"])
        self.assertEqual(posts[1]["author_name"], "Partner Greenhouse Co")
        self.assertEqual(posts[1]["posted_at"], "1w")

        prof = parse_person_profile(
            overview_raw={"url": "https://www.linkedin.com/in/sam-chen/", "title": "(4) Sam Chen | LinkedIn", "sections": []},
            experience_raw={
                "url": "https://www.linkedin.com/in/sam-chen/details/experience/",
                "sections": [
                    {
                        "heading": "Experience",
                        "items": [
                            {
                                "group_header": ["Contoso Foods", "5 yrs 11 mos"],
                                "sub_items": [
                                    ["Senior Director of Marketing", "Full-time", "Aug 2020 - Oct 2021 · 1 yr 3 mos", "Los Angeles Metropolitan Area"],
                                ],
                                "lines": [],
                            }
                        ],
                    }
                ],
            },
        )
        self.assertEqual(prof["name"], "Sam Chen")
        self.assertEqual(prof["experiences"][0]["company"], "Contoso Foods")
        self.assertEqual(prof["experiences"][0]["employment_type"], "Full-time")
        self.assertEqual(prof["experiences"][0]["location"], "Los Angeles Metropolitan Area")

        cs = parse_company_search(
            {
                "results": [
                    {
                        "lines": ["1 result"],
                        "links": [
                            {"href": "https://www.linkedin.com/company/acme-agtech/", "text": "Acme AgTech IT Services Rotterdam long snippet"},
                            {"href": "https://www.linkedin.com/company/acme-agtech/", "text": "Acme AgTech"},
                        ],
                    }
                ]
            }
        )
        self.assertEqual(cs[0]["name"], "Acme AgTech")
        self.assertEqual(cs[0]["industry_and_location"], "")

    def test_live_2026_sdui_flat_experience_and_repost_avatar_link(self) -> None:
        prof = parse_person_profile(
            overview_raw={"url": "https://www.linkedin.com/in/priya-nair/", "title": "(4) Priya Nair | LinkedIn", "sections": []},
            experience_raw={
                "url": "https://www.linkedin.com/in/priya-nair/details/experience/",
                "sections": [
                    {
                        "heading": "",
                        "lines": [
                            "Experience",
                            "Field Automation Engineer",
                            "NorthStar Robotics · Full-time",
                            "Oct 2025 - Present · 1 yr 3 mos",
                            "Present",
                            "On-site",
                            "Skills: PLC Commissioning",
                            "Controls Specialist",
                            "Fabrikam Systems · Full-time",
                            "Sep 2023 - Oct 2024 · 1 yr 2 mos",
                            "Bengaluru, India · Remote",
                        ],
                        "items": [],
                    },
                    {
                        "heading": "",
                        "lines": ["More profiles for you", "Someone Unrelated"],
                        "items": [],
                    },
                ],
            },
            posts_raw={
                "posts": [
                    {
                        "urn": "",
                        "lines": [
                            "Priya Nair reposted this",
                            "Priya Nair",
                            "• 3rd+",
                            "Field Automation Engineer | PLC & Robotics",
                            "2mo •",
                            "Commissioning our new robotic line this week!",
                        ],
                        "links": [
                            {"href": "https://www.linkedin.com/in/priya-nair/", "text": ""},
                            {"href": "https://www.linkedin.com/in/priya-nair/", "text": "Priya Nair"},
                        ],
                        "engagement_hints": [],
                    }
                ]
            },
        )
        self.assertEqual(len(prof["experiences"]), 2)
        self.assertEqual(prof["current_title"], "Field Automation Engineer")
        self.assertEqual(prof["current_company"], "NorthStar Robotics")
        self.assertTrue(prof["experiences"][0]["is_current"])
        self.assertEqual(prof["experiences"][1]["company"], "Fabrikam Systems")
        self.assertEqual(prof["experiences"][1]["location"], "Bengaluru, India · Remote")
        self.assertEqual(prof["recent_posts"][0]["author_name"], "Priya Nair")
        self.assertEqual(prof["recent_posts"][0]["author_headline"], "Field Automation Engineer | PLC & Robotics")
        self.assertEqual(prof["recent_posts"][0]["posted_at"], "2mo")
        self.assertEqual(prof["recent_posts"][0]["text"], "Commissioning our new robotic line this week!")

    def test_multilanguage_zh_de_ja_extraction(self) -> None:
        zh_prof = parse_person_profile(
            overview_raw={
                "url": "https://www.linkedin.com/in/wei-li/",
                "title": "李伟 | LinkedIn",
                "sections": [
                    {
                        "heading": "李伟 • 3度+",
                        "lines": ["李伟 • 3度+", "农业自动化产品总监", "上海 · 联系方式", "1,200 位关注者", "加为好友", "发消息", "关注", "更多"],
                        "items": [],
                    },
                    {
                        "heading": "简介",
                        "lines": ["简介", "专注温室传感器与灌溉算法。"],
                        "items": [],
                    },
                    {
                        "heading": "看了又看",
                        "lines": ["看了又看", "无关推荐人"],
                        "items": [],
                    },
                ],
            },
            experience_raw={
                "url": "https://www.linkedin.com/in/wei-li/details/experience/",
                "sections": [
                    {
                        "heading": "工作经历",
                        "lines": [
                            "工作经历",
                            "产品总监",
                            "示例智慧农业科技 · 全职",
                            "2022年3月 - 至今",
                            "上海 · 混合办公",
                        ],
                        "items": [],
                    }
                ],
            },
        )
        self.assertEqual(zh_prof["name"], "李伟")
        self.assertEqual(zh_prof["location"], "上海")
        self.assertEqual(zh_prof["about"], "专注温室传感器与灌溉算法。")
        self.assertEqual(zh_prof["current_title"], "产品总监")
        self.assertEqual(zh_prof["current_company"], "示例智慧农业科技")
        self.assertTrue(zh_prof["experiences"][0]["is_current"])
        self.assertEqual(zh_prof["experiences"][0]["employment_type"], "全职")
        self.assertNotIn("无关推荐人", str(zh_prof))

        de_co = parse_company_profile(
            {
                "url": "https://www.linkedin.com/company/acme-gmbh/about/",
                "top_headings": ["Acme Robotics GmbH"],
                "definition_pairs": [
                    {"key": "Webseite", "value": "https://acme.example", "links": [{"href": "https://acme.example/", "text": "acme.example"}]},
                    {"key": "Branche", "value": "Automatisierungstechnik", "links": []},
                    {"key": "Unternehmensgröße", "value": "51–200 Beschäftigte", "links": []},
                    {"key": "Hauptsitz", "value": "München, Bayern", "links": []},
                    {"key": "Gegründet", "value": "2019", "links": []},
                ],
                "sections": [
                    {"heading": "Acme Robotics GmbH", "lines": ["Acme Robotics GmbH", "2.400 Follower", "Folgen", "Mehr"]},
                    {"heading": "Infos", "lines": ["Infos", "Industrielle Robotiklösungen für Gewächshäuser."]},
                ],
            }
        )
        self.assertEqual(de_co["industry"], "Automatisierungstechnik")
        self.assertEqual(de_co["headquarters"], "München, Bayern")
        self.assertEqual(de_co["founded"], "2019")
        self.assertEqual(de_co["about"], "Industrielle Robotiklösungen für Gewächshäuser.")

        self.assertEqual(parse_engagement(["28 次赞", "5 条评论", "2 次转发"]), {"reactions": 28, "comments": 5, "reposts": 2})
        self.assertEqual(parse_engagement(["120 件のリアクション", "9 件のコメント"]), {"reactions": 120, "comments": 9, "reposts": None})

    def test_people_search_company_and_global_sdui_fixtures(self) -> None:
        company_people_raw = {
            "url": "https://www.linkedin.com/company/acme-agtech/people/?keywords=marketing",
            "associated_members": "120 associated members",
            "results": [
                {
                    "lines": ["Elena Gomez • 2nd", "VP of Marketing at Acme AgTech", "Amsterdam, Netherlands", "Connect"],
                    "links": [
                        {"href": "https://www.linkedin.com/in/elena-gomez?miniProfileUrn=urn:li:1", "text": ""},
                        {"href": "https://www.linkedin.com/in/elena-gomez?miniProfileUrn=urn:li:1", "text": "Elena Gomez"},
                    ],
                },
                {
                    "lines": ["LinkedIn Member", "Brand Marketing Director"],
                    "links": [],
                },
                {
                    "lines": ["领英会员", "市场总监"],
                    "links": [],
                },
                {
                    "lines": [
                        "Kenji Sato • 3rd+",
                        "Ex-Marketing Manager at Acme AgTech | Growth Lead",
                        "Tokyo, Japan",
                        "Past: Marketing Manager at Acme AgTech",
                        "Talks about #agtech and #robotics",
                    ],
                    "links": [{"href": "https://www.linkedin.com/in/kenji-sato/?lipi=abc", "text": "Kenji Sato"}],
                },
            ],
        }
        parsed = parse_people_search(company_people_raw, limit=10, include_anonymous=False)
        self.assertEqual(parsed["associated_members"], "120 associated members")
        self.assertEqual(parsed["anonymous_omitted_count"], 2)
        self.assertEqual(len(parsed["people"]), 2)
        self.assertEqual(parsed["people"][0]["slug"], "elena-gomez")
        self.assertEqual(parsed["people"][0]["profile_url"], "https://www.linkedin.com/in/elena-gomez/")
        self.assertEqual(parsed["people"][0]["location"], "Amsterdam, Netherlands")
        self.assertFalse(parsed["people"][0]["is_anonymous"])
        # Preserves Past/extra_lines cleanly for calling-agent semantic disambiguation
        self.assertEqual(parsed["people"][1]["slug"], "kenji-sato")
        self.assertIn("Past: Marketing Manager at Acme AgTech", parsed["people"][1]["extra_lines"])
        self.assertIn("Talks about #agtech and #robotics", parsed["people"][1]["extra_lines"])

        parsed_with_anon = parse_people_search(company_people_raw, limit=10, include_anonymous=True)
        self.assertEqual(parsed_with_anon["anonymous_omitted_count"], 0)
        self.assertEqual(len(parsed_with_anon["people"]), 4)
        self.assertTrue(parsed_with_anon["people"][1]["is_anonymous"])
        self.assertEqual(parsed_with_anon["people"][1]["profile_url"], "")

        global_zh_raw = {
            "url": "https://www.linkedin.com/search/results/people/?keywords=Acme",
            "results": [
                {
                    "lines": ["林敏 • 2度", "华东区市场总监", "上海", "现任：市场总监 - 示例农业科技"],
                    "links": [{"href": "https://www.linkedin.com/in/min-lin/?trk=search", "text": "林敏"}],
                }
            ],
        }
        zh_res = parse_people_search(global_zh_raw, limit=5)
        self.assertEqual(zh_res["people"][0]["name"], "林敏")
        self.assertEqual(zh_res["people"][0]["location"], "上海")
        self.assertEqual(zh_res["people"][0]["current_summary"], "现任：市场总监 - 示例农业科技")

    def test_post_comments_parser_explicit_and_sdui_tail(self) -> None:
        self.assertEqual(
            resolve_post_url("urn:li:activity:7534267833531256832"),
            "https://www.linkedin.com/feed/update/urn:li:activity:7534267833531256832/",
        )
        self.assertEqual(
            resolve_post_url("https://www.linkedin.com/posts/acme_robotics-activity-12345?utm_source=share"),
            "https://www.linkedin.com/posts/acme_robotics-activity-12345/",
        )
        with self.assertRaises(ValueError):
            resolve_post_url("https://www.linkedin.com/in/someone/")
        with self.assertRaises(ValueError):
            resolve_post_url("https://evil.example.com/feed/update/urn:li:activity:1/")

        raw_explicit = {
            "url": "https://www.linkedin.com/feed/update/urn:li:activity:7534267833531256832/",
            "post": {
                "urn": "urn:li:activity:7534267833531256832",
                "lines": ["Feedback Bench by Enterpret", "55m •", "How do people judge personal AI agents?"],
                "links": [{"href": "https://www.linkedin.com/showcase/feedback-bench/", "text": "Feedback Bench by Enterpret"}],
                "engagement_hints": ["46 reactions"],
            },
            "comments": [
                {
                    "urn": "urn:li:comment:1",
                    "lines": [
                        "Maya Chen • 2nd",
                        "VP Engineering at Example Corp",
                        "32m",
                        "Reliability and auditability matter way more than raw benchmark IQ.",
                        "Like",
                        "Reply",
                    ],
                    "links": [{"href": "https://www.linkedin.com/in/maya-chen/?miniProfileUrn=abc", "text": "Maya Chen"}],
                    "engagement_hints": ["5 reactions"],
                },
                {
                    "urn": "urn:li:comment:2",
                    "lines": [
                        "张伟 • 3度+",
                        "作者",
                        "12m",
                        "完全同意，我们也在看评测框架细节 https://example.org/bench?utm_source=li",
                        "赞",
                        "回复",
                    ],
                    "links": [{"href": "https://www.linkedin.com/in/wei-zhang/", "text": "张伟"}],
                    "engagement_hints": ["2 次赞"],
                },
            ],
        }
        parsed = parse_post_comments(raw_explicit, limit=10)
        self.assertEqual(parsed["post"]["author_name"], "Feedback Bench by Enterpret")
        self.assertEqual(parsed["post"]["author_url"], "https://www.linkedin.com/showcase/feedback-bench/")
        self.assertEqual(len(parsed["comments"]), 2)
        c0 = parsed["comments"][0]
        self.assertEqual(c0["author_name"], "Maya Chen")
        self.assertEqual(c0["author_slug"], "maya-chen")
        self.assertEqual(c0["author_url"], "https://www.linkedin.com/in/maya-chen/")
        self.assertEqual(c0["author_headline"], "VP Engineering at Example Corp")
        self.assertFalse(c0["is_author_reply"])
        self.assertEqual(c0["posted_at"], "32m")
        self.assertEqual(c0["engagement"]["reactions"], 5)
        self.assertNotIn("Reply", c0["text"])
        c1 = parsed["comments"][1]
        self.assertTrue(c1["is_author_reply"])
        self.assertEqual(c1["external_links"], ["https://example.org/bench"])

        # LinkedIn 2026 SDUI flat tail fallback (exact structure observed live)
        raw_tail = {
            "url": "https://www.linkedin.com/feed/update/urn:li:activity:7534267833531256832/",
            "post": {
                "urn": "",
                "lines": ["Feedback Bench by Enterpret", "55m •", "How we count is in the comments."],
                "links": [{"href": "https://www.linkedin.com/showcase/feedback-bench/", "text": "Feedback Bench by Enterpret"}],
                "engagement_hints": [],
            },
            "comments": [],
            "tail_lines": [
                "Feedback Bench by Enterpret",
                "Author",
                "45 followers",
                "54m",
                "How Feedback Bench counts: one vote per person, per agent, per week. https://feedbackbench.com/",
            ],
            "tail_links": [],
        }
        parsed_tail = parse_post_comments(raw_tail, limit=10)
        self.assertEqual(len(parsed_tail["comments"]), 1)
        tc = parsed_tail["comments"][0]
        self.assertEqual(tc["author_name"], "Feedback Bench by Enterpret")
        self.assertEqual(tc["author_url"], "https://www.linkedin.com/showcase/feedback-bench/")
        self.assertTrue(tc["is_author_reply"])
        self.assertEqual(tc["posted_at"], "54m")
        self.assertEqual(tc["external_links"], ["https://feedbackbench.com/"])

        # Regression: trailing "Author" badge inside link text must be stripped and not duplicate into author_headline
        raw_glued = {
            "url": "https://www.linkedin.com/feed/update/urn:li:activity:7534267833531256832/",
            "comments": [
                {
                    "urn": "",
                    "lines": ["Feedback Bench by Enterpret", "Author", "45 followers", "1h", "Methodology details."],
                    "links": [
                        {
                            "href": "https://www.linkedin.com/showcase/feedback-bench/",
                            "text": "Feedback Bench by Enterpret Author",
                        }
                    ],
                    "engagement_hints": [],
                }
            ],
        }
        parsed_glued = parse_post_comments(raw_glued, limit=5)
        gc = parsed_glued["comments"][0]
        self.assertEqual(gc["author_name"], "Feedback Bench by Enterpret")
        self.assertEqual(gc["author_headline"], "")
        self.assertTrue(gc["is_author_reply"])
        self.assertEqual(gc["text"], "Methodology details.")


class TestSecurityAndMcpSurface(unittest.TestCase):
    def test_url_allowlist(self) -> None:
        self.assertEqual(validate_linkedin_url("https://www.linkedin.com/in/foo/"), "https://www.linkedin.com/in/foo/")
        with self.assertRaises(ValueError):
            validate_linkedin_url("https://evil.example.com/in/foo/")
        with self.assertRaises(ValueError):
            validate_linkedin_url("http://www.linkedin.com/in/foo/")

    def test_fixed_extension_id_preserved(self) -> None:
        self.assertEqual(derive_extension_id(REPO_ROOT / "extension-mv3" / "manifest.json"), "elbpkghnandifodfdaflccepfchdphie")

    def test_mcp_exposes_strictly_seven_readonly_tools(self) -> None:
        tools = asyncio.run(mcp.list_tools())
        names = {t.name for t in tools}
        self.assertEqual(
            names,
            {
                "linkedin_status",
                "linkedin_get_person",
                "linkedin_get_company",
                "linkedin_search_posts",
                "linkedin_search_companies",
                "linkedin_search_people",
                "linkedin_get_post_comments",
            },
        )

    def test_get_post_comments_handler_and_cli_validation(self) -> None:
        import contextlib
        import io
        import json
        from unittest import mock

        from linkedin_mcp import cli as linkedin_cli
        from linkedin_mcp import server as srv

        fake_raw = {
            "url": "https://www.linkedin.com/feed/update/urn:li:activity:7534267833531256832/",
            "post": {
                "urn": "urn:li:activity:7534267833531256832",
                "lines": ["Acme Corp", "1h", "Launching our new sensor."],
                "links": [{"href": "https://www.linkedin.com/company/acme/", "text": "Acme Corp"}],
                "engagement_hints": [],
            },
            "comments": [
                {
                    "urn": "urn:li:comment:99",
                    "lines": ["Alex Rivera", "30m", "Does it integrate with OPC-UA?"],
                    "links": [{"href": "https://www.linkedin.com/in/alex-rivera/", "text": "Alex Rivera"}],
                    "engagement_hints": [],
                }
            ],
        }
        with mock.patch.object(srv._client, "navigate_and_extract", return_value=fake_raw) as m_nav:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = linkedin_cli.main(["get-post-comments", "urn:li:activity:7534267833531256832", "--json"])
        self.assertEqual(rc, 0)
        out = json.loads(buf.getvalue())
        self.assertTrue(out["ok"])
        self.assertTrue(out["fetched_at"].endswith("Z"))
        self.assertEqual(out["comment_count"], 1)
        self.assertEqual(out["comments"][0]["author_slug"], "alex-rivera")
        self.assertEqual(m_nav.call_args.args[0], "https://www.linkedin.com/feed/update/urn:li:activity:7534267833531256832/")

        buf_err = io.StringIO()
        with contextlib.redirect_stdout(buf_err):
            rc_err = linkedin_cli.main(["get-post-comments", "https://www.linkedin.com/in/not-a-post/", "--json"])
        self.assertEqual(rc_err, 2)
        self.assertEqual(json.loads(buf_err.getvalue())["error_type"], "ValueError")

    def test_search_people_smart_routing_and_fetched_at(self) -> None:
        import json
        from unittest import mock

        from linkedin_mcp import server as srv

        fake_raw = {
            "url": "https://www.linkedin.com/company/acme-agtech/people/?keywords=marketing",
            "associated_members": "50 associated members",
            "results": [
                {
                    "lines": ["Elena Gomez", "VP of Marketing"],
                    "links": [{"href": "https://www.linkedin.com/in/elena-gomez/", "text": "Elena Gomez"}],
                }
            ],
        }
        with mock.patch.object(srv._client, "navigate_and_extract", return_value=fake_raw) as m_nav:
            out = json.loads(srv.linkedin_search_people(keywords="marketing", company="acme-agtech", limit=5))
        self.assertTrue(out["ok"])
        self.assertEqual(out["route_used"], "company_people")
        self.assertTrue(out["fetched_at"].endswith("Z"))
        self.assertEqual(out["count"], 1)
        called_url = m_nav.call_args.args[0]
        self.assertEqual(called_url, "https://www.linkedin.com/company/acme-agtech/people/?keywords=marketing")

        with mock.patch.object(srv._client, "navigate_and_extract", return_value={"url": "https://www.linkedin.com/search/results/people/?keywords=Acme+AgTech+marketing", "results": []}) as m_nav2:
            out2 = json.loads(srv.linkedin_search_people(keywords="marketing", company="Acme AgTech", limit=5))
        self.assertTrue(out2["ok"])
        self.assertEqual(out2["route_used"], "global_people_search")
        self.assertIn("/search/results/people/", m_nav2.call_args.args[0])

        err_out = json.loads(srv.linkedin_search_people(keywords=" ", company=" "))
        self.assertFalse(err_out["ok"])
        self.assertEqual(err_out["error_type"], "ValueError")

    def test_mcp_server_shim_exports_same_instance(self) -> None:
        from linkedin_mcp import mcp_server

        self.assertIs(mcp_server.mcp, mcp)
        self.assertTrue(callable(mcp_server.main))

    def test_deterministic_json_cli_exit_codes(self) -> None:
        import contextlib
        import io
        import json
        from unittest import mock

        from linkedin_mcp import cli as linkedin_cli

        with mock.patch("linkedin_mcp.server.linkedin_status", return_value='{"ok": true, "tab_id": 1}'):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = linkedin_cli.main(["status", "--json"])
            self.assertEqual(rc, 0)
            self.assertTrue(json.loads(buf.getvalue())["ok"])

        with mock.patch(
            "linkedin_mcp.server.linkedin_status",
            return_value='{"ok": false, "error_type": "bridge_error", "message": "offline"}',
        ):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = linkedin_cli.main(["status", "--json"])
            self.assertEqual(rc, 1)
            self.assertEqual(json.loads(buf.getvalue())["error_type"], "bridge_error")

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = linkedin_cli.main(["search-companies", "   ", "--json"])
        self.assertEqual(rc, 2)
        self.assertEqual(json.loads(buf.getvalue())["error_type"], "ValueError")

    def test_stage_host_manifest_keeps_windows_python_exe_out_of_repo(self) -> None:
        import os
        import sys
        import tempfile
        from pathlib import Path
        from unittest import mock

        from scout.web_adapter.install_host import stage_host_manifest

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cfg_dir = tmp_path / "localappdata_cfg"
            out_dir = tmp_path / "host_manifest"
            with mock.patch.dict(os.environ, {"LINKLINKEDIN_CONFIG_DIR": str(cfg_dir)}):
                info = stage_host_manifest(out_dir, python_exe=Path(sys.executable))
            self.assertEqual(info["extension_id"], "elbpkghnandifodfdaflccepfchdphie")
            self.assertTrue((out_dir / "com.local.lead_scout_host.json").exists())
            if os.name == "nt":
                self.assertTrue((cfg_dir / "python_exe").exists())
                self.assertFalse((REPO_ROOT / "scout" / "web_adapter" / ".python_exe").exists())


if __name__ == "__main__":
    unittest.main()
