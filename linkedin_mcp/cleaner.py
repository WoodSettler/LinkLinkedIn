"""Pure-function LinkedIn 2026 DOM payload de-noising and structured normalization.

Zero browser/network dependencies — supports multi-language LinkedIn UIs
(EN / ZH / JA / DE / FR / ES / PT / NL / IT) and deterministic offline fixture testing.
"""

from __future__ import annotations

import re
import urllib.parse
from typing import Any, Dict, Iterable, List, Optional, Tuple

TRACKING_QUERY_KEYS = {
    "lipi",
    "licu",
    "trk",
    "trkinfo",
    "miniprofileurn",
    "minicompanyurn",
    "originalsubdomain",
    "refid",
    "trackingid",
    "rcm",
    "e",
    "midtoken",
    "midsig",
    "otptoken",
}

VERIFY_BANNER_RE = re.compile(
    r"(?:[\w\s.'-]{1,60}\s+has a verification\.\s*)?"
    r"(?:You can add one too\.\s*)?"
    r"Verify for free in \d+ minutes to build credibility\.?\s*(?:Verify now)?",
    re.IGNORECASE,
)
DEGREE_BADGE_RE = re.compile(
    r"(?:^|\s)[•·]?\s*(?:(?:1st|2nd|3rd\+?|\d+(?:st|nd|rd|th)\+?)(?:\s+degree\s+connection)?|"
    r"[123]度\+?人脉|[123]度\+?|[123]次\+?)\s*$",
    re.IGNORECASE,
)
PRONOUN_RE = re.compile(r"\b(?:He/Him|She/Her|They/Them|Ze/Zir|He/They|She/They)\b", re.IGNORECASE)
INLINE_CONTACT_INFO_RE = re.compile(
    r"\s*[·•]\s*(?:Contact info|联系方式|連絡先|Kontaktinfo|Coordonnées|Información de contacto|Informações de contato|Contactgegevens|Informazioni di contatto)\b.*$",
    re.IGNORECASE,
)
TITLE_NOTIF_PREFIX_RE = re.compile(r"^\(\d+\+?\)\s*")
HASHTAG_SPACE_RE = re.compile(r"(?:^|(?<=\s))#\s+([A-Za-z0-9_\u4e00-\u9fff\u3040-\u30ff]+)")

UI_CHROME_EXACT = {
    # English
    "connect", "message", "follow", "following", "unfollow", "pending", "more", "contact info",
    "like", "celebrate", "support", "love", "insightful", "funny", "comment", "repost", "send",
    "reply", "replies", "most relevant", "most recent", "load more comments", "view more comments",
    "share", "save", "report", "copy link", "see more", "...more", "…more", "...see more",
    "…see more", "show more", "show less", "view profile", "subscribe", "visit website",
    "open to", "add profile section", "enhance profile", "resources", "0 notifications",
    "notifications", "feed post", "promoted", "sponsored", "verify now", "verified page",
    "all", "posts", "comments", "videos", "images", "documents", "articles", "newsletters", "events",
    # Chinese (ZH-CN / ZH-TW)
    "加为好友", "建立联系", "发消息", "发送消息", "关注", "已关注", "取消关注", "更多", "联系方式",
    "赞", "评论", "回复", "最相关", "最新", "加载更多评论", "转发", "发送", "分享", "保存", "举报", "展开", "收起", "查看更多", "显示更多",
    "查看个人资料", "访问网站", "推广", "赞助", "全部", "动态", "帖子", "文章", "视频", "图片", "文档", "活动",
    # Japanese
    "つながりを申請", "メッセージ", "フォロー", "フォロー中", "その他", "連絡先",
    "いいね！", "いいね", "コメント", "返信", "再投稿", "送信", "もっと見る", "プロフィールを表示", "プロモーション",
    # German
    "vernetzen", "nachricht", "folgen", "gefolgt", "mehr", "kontaktinfo",
    "gefällt mir", "kommentieren", "antworten", "teilen", "senden", "mehr anzeigen", "anzeige",
    # French
    "se connecter", "suivre", "suivi", "plus", "coordonnées",
    "j’aime", "j'aime", "commenter", "répondre", "republier", "envoyer", "voir plus", "sponsorisé",
    # Spanish / Portuguese
    "conectar", "enviar mensaje", "mensagem", "seguir", "siguiendo", "seguindo", "más", "mais",
    "información de contacto", "informações de contato", "recomendar", "gostar", "comentar", "responder",
    "compartir", "compartilhar", "enviar", "ver más", "ver mais", "promocionado", "patrocinado",
    # Dutch / Italian
    "connectie maken", "bericht", "volgen", "volgend", "contactgegevens", "interessant",
    "commentaar", "opnieuw posten", "verzenden", "collegati", "messaggio", "segui", "segui già",
    "altro", "informazioni di contatto", "consiglia", "commenta", "rispondi", "diffondi", "invia",
    # Separators
    "·", "•", "|", "-",
}

UI_CHROME_LINE_RE = re.compile(
    r"^(?:"
    r"show all \d*.*|see all \d*.*|load more.*|查看全部.*|すべて表示.*|alle \d*.* anzeigen|voir les \d*.*|"
    r"\d+\s+(?:notifications?|条通知|件のお知らせ|benachrichtigungen)|"
    r"\d[\d,]*\s+(?:results?|条结果|件の結果|ergebnisse|résultats|resultados)|"
    r"(?:1st|2nd|3rd\+?)\s+degree\s+connection|"
    r"[•·]\s*(?:1st|2nd|3rd\+?|[123]度\+?|[123]次\+?)|"
    r"(?:he/him|she/her|they/them)|"
    r"visible to anyone on or off linkedin|"
    r"feed post number \d+|"
    r"activate to view larger image.*|"
    r"linkedin corporation\s*©\s*\d{4}|"
    r"hash?tag|"
    r"follow\s+.*"
    r")$",
    re.IGNORECASE,
)

FOLLOWERS_TOKEN = (
    r"(?:followers?|connections?|位关注者|个关注者|位好友|位联系人|フォロワー|つながり|"
    r"kontakte|abonnés|relations|seguidores|contactos|conexões|volgers|connecties|collegamenti)"
)
FOLLOWERS_ONLY_RE = re.compile(rf"^[\d,.]+[kKmM万]?\+?\s*{FOLLOWERS_TOKEN}$", re.IGNORECASE)

TIME_UNIT_RE = (
    r"(?:\d+\s*(?:s|m|h|d|w|mo|yr|min|mins|hr|hrs|day|days|wk|wks|month|months|year|years|"
    r"秒|分钟|小时|天|周|个月|年|時間|日|週間|か月|ヶ月|"
    r"std\.?|tg\.?|wo\.?|mon\.?|sem\.?|mois|j|u|mnd\.?)|"
    r"now|just now|刚刚|たった今|gerade eben|à l'instant|ahora|agora)"
)
POST_TIME_RE = re.compile(
    rf"^({TIME_UNIT_RE})(?:\s*[•·]\s*(?:edited|已编辑|編集済み|bearbeitet|modifié|editado|visible to.*)?)?[\s•·]*$",
    re.IGNORECASE,
)
PACKED_ACTOR_TIME_RE = re.compile(
    rf"^(.+?)\s+([\d,.]+[kKmM万]?\+?\s*{FOLLOWERS_TOKEN})\s+({TIME_UNIT_RE})(?:\s*[•·].*)?$",
    re.IGNORECASE,
)
TRAILING_TIME_RE = re.compile(
    rf"^(.+?)\s+({TIME_UNIT_RE})(?:\s*[•·]\s*(?:edited|已编辑|編集済み|bearbeitet|modifié|editado|visible to.*)?)?[\s•·]*$",
    re.IGNORECASE,
)
COLLAB_LEADIN_RE = re.compile(
    r"^(.+?)\s*(?:collaborated on this|reposted this|liked this|commented on this|"
    r"转发了|赞了|评论了|が再投稿しました|が「いいね！」しました|hat dies geteilt|a republié ceci|compartió esto)$",
    re.IGNORECASE,
)

MONTH_NAME = (
    r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec|"
    r"Mär|Mai|Okt|Dez|"
    r"janv\.?|févr\.?|mars|avr\.?|juin|juil\.?|août|oct\.?|nov\.?|déc\.?|"
    r"ene\.?|abr\.?|ago\.?|dic\.?|mag|giu|lug|set|ott)"
)
CURRENT_WORD = (
    r"(?:Present|Current|Now|Heute|Aktuell|Aujourd'hui|Aujourd’hui|Actualidad|Actualmente|Atual|Momento|Heden|Presente|至今|现在|現在)"
)
DATE_RANGE_RE = re.compile(
    rf"(?:\b(?:{MONTH_NAME}\s+)?(?:19|20)\d{{2}}|(?:19|20)\d{{2}}年(?:\d{{1,2}}月)?)\s*[-–—~～至]\s*"
    rf"(?:{CURRENT_WORD}|(?:\b(?:{MONTH_NAME}\s+)?(?:19|20)\d{{2}}|(?:19|20)\d{{2}}年(?:\d{{1,2}}月)?))",
    re.IGNORECASE,
)
CURRENT_DATE_RE = re.compile(rf"\b(?:present|current|now|heute|aktuell|aujourd'hui|aujourd’hui|actualidad|actualmente|atual|momento|heden|presente)\b|至今|现在|現在", re.IGNORECASE)

LOCATION_HINT_RE = re.compile(
    r"(?:,|metropolitan area|\barea\b|\bregion\b|\bremote\b|\bhybrid\b|\bon-site\b|"
    r"远程|混合办公|现场办公|リモート|ハイブリッド|オンサイト|中国|北京|上海|深圳|广州|杭州|香港|台湾|新加坡|日本|东京|"
    r"\b(?:singapore|hong kong|taiwan|japan|new zealand|united states|united kingdom|china|germany|france|australia|canada|netherlands|denmark|spain|italy|india)\b)",
    re.IGNORECASE,
)

EMPLOYMENT_TYPES = {
    "full-time", "part-time", "self-employed", "freelance", "contract", "internship", "apprenticeship", "seasonal",
    "全职", "兼职", "自雇", "自由职业", "合同工", "实习",
    "正社員", "契約社員", "業務委託", "インターン", "パートタイム",
    "vollzeit", "teilzeit", "freiberuflich", "praktikum",
    "temps plein", "temps partiel", "indépendant", "stage", "cdi", "cdd",
    "jornada completa", "tiempo parcial", "autónomo", "prácticas",
    "tempo integral", "meio período", "voltijds", "deeltijds", "a tempo pieno",
}

ABOUT_HEADINGS = {"about", "简介", "关于", "自己紹介", "info", "infos", "à propos", "acerca de", "sobre", "informazioni", "overview", "概述", "概要"}
EXPERIENCE_HEADINGS = {"experience", "experiences", "工作经历", "经历", "職歴", "berufserfahrung", "expérience", "experiencia", "experiência", "werkervaring", "esperienza"}
EDUCATION_HEADINGS = {"education", "教育背景", "学历", "学歴", "ausbildung", "formation", "educación", "formação acadêmica", "opleiding", "formazione"}
IGNORED_PROFILE_SECTIONS = {
    "people also viewed", "people you may know", "more profiles for you", "explore premium profiles",
    "you might like", "highlights", "analytics", "resources", "interests",
    "看了又看", "你可能认识的人", "更多推荐个人资料", "猜你喜欢", "数据分析", "兴趣",
    "他のユーザーも閲覧", "知り合いかも", "おすすめプロフィール",
    "weitere profile für sie", "personen, die sie vielleicht kennen",
    "autres pages consultées", "connaissez-vous",
    "otras personas también vieron", "pessoas também viram",
}
OTHER_KNOWN_HEADINGS = {
    "activity", "动态", "アクティビティ", "aktivitäten", "activité", "actividad",
    "featured", "精选", "おすすめ", "im fokus", "ma sélection", "destacado",
    "skills", "技能", "スキル", "kenntnisse", "compétences", "aptitudes",
    "licenses & certifications", "资格认证", "資格", "lizenzen und zertifikate",
    "projects", "项目", "プロジェクト", "projekte", "projets",
    "honors & awards", "荣誉奖项", "languages", "语言", "volunteering", "recommendations", "推荐信",
}

COMPANY_DT_MAP = {
    "website": ("website", "网站", "官网", "ウェブサイト", "webseite", "site web", "sitio web", "sito web"),
    "phone": ("phone", "电话", "電話", "telefon", "téléphone", "teléfono", "telefone", "telefoon", "telefono"),
    "industry": ("industry", "行业", "業界", "branche", "secteur", "sector", "setor", "bedrijfstak", "settore"),
    "company_size": ("company size", "size", "公司规模", "规模", "会社規模", "unternehmensgröße", "taille de l", "tamaño de la empresa", "tamanho da empresa", "bedrijfsgrootte", "dimensioni dell"),
    "headquarters": ("headquarters", "总部", "本社", "hauptsitz", "siège social", "sede", "hoofdkantoor"),
    "founded": ("founded", "创立时间", "成立时间", "設立", "gegründet", "fondée en", "fundación", "fundada em", "opgericht", "fondazione"),
    "specialties": ("specialties", "领域", "专长", "専門分野", "spezialgebiete", "spécialisations", "especialidades", "specialismen", "specializzazioni"),
}

ANONYMOUS_MEMBER_NAMES = {
    "linkedin member",
    "领英会员",
    "linkedin メンバー",
    "linkedin-mitglied",
    "utilisateur linkedin",
    "miembro de linkedin",
    "usuário do linkedin",
    "linkedin-lid",
    "utente di linkedin",
}

AUTHOR_BADGE_WORDS = {
    "author",
    "作者",
    "投稿者",
    "autor",
    "auteur",
    "autore",
}
TRAILING_AUTHOR_BADGE_RE = re.compile(
    r"\s+(?:author|作者|投稿者|autor|auteur|autore)\s*$",
    re.IGNORECASE,
)

CURRENT_SUMMARY_RE = re.compile(
    r"^(?:Current|现任|現在|Aktuell|Actuellement|Actual|Atual|Huidig|Attuale)\s*[:：]\s*",
    re.IGNORECASE,
)


def _extract_slug_from_url(url: str, kind: str) -> str:
    if not url:
        return ""
    try:
        return resolve_person_slug(url) if kind == "in" else resolve_company_slug(url)
    except ValueError:
        return ""


def normalize_url(url: str) -> str:
    """Canonicalizes LinkedIn URLs and strips tracking query parameters from external links."""
    raw = (url or "").strip()
    if not raw:
        return ""
    parsed = urllib.parse.urlparse(raw)
    if not parsed.scheme:
        return raw

    host = parsed.netloc.lower()
    if host in {"linkedin.com", "www.linkedin.com"} or host.endswith(".linkedin.com"):
        path = parsed.path or "/"
        if path.lower().startswith("/safety/go"):
            qs_map = urllib.parse.parse_qs(parsed.query)
            if qs_map.get("url"):
                return normalize_url(qs_map["url"][0])
        m_in = re.match(r"^(/in/[^/]+)", path, re.IGNORECASE)
        if m_in and "/details/" not in path and "/recent-activity/" not in path and "/overlay/" not in path:
            return f"https://www.linkedin.com{m_in.group(1).rstrip('/')}/"
        m_co = re.match(r"^(/company/[^/]+)", path, re.IGNORECASE)
        if m_co:
            return f"https://www.linkedin.com{m_co.group(1).rstrip('/')}/"
        m_sh = re.match(r"^(/showcase/[^/]+)", path, re.IGNORECASE)
        if m_sh:
            return f"https://www.linkedin.com{m_sh.group(1).rstrip('/')}/"
        m_upd = re.match(r"^(/feed/update/urn:li:[^/]+)", path, re.IGNORECASE)
        if m_upd:
            return f"https://www.linkedin.com{m_upd.group(1).rstrip('/')}/"
        return f"https://www.linkedin.com{path.rstrip('/')}/"

    qs = urllib.parse.parse_qsl(parsed.query, keep_blank_values=False)
    clean_qs = [
        (k, v)
        for k, v in qs
        if not k.lower().startswith("utm_") and k.lower() not in TRACKING_QUERY_KEYS
    ]
    new_query = urllib.parse.urlencode(clean_qs)
    return urllib.parse.urlunparse((parsed.scheme, parsed.netloc, parsed.path, parsed.params, new_query, ""))


def resolve_person_slug(profile_or_slug: str) -> str:
    raw = (profile_or_slug or "").strip()
    if not raw:
        raise ValueError("profile must be a non-empty LinkedIn username/slug or /in/ URL")
    if "linkedin.com" in raw.lower():
        parsed = urllib.parse.urlparse(raw)
        m = re.search(r"/in/([^/?#]+)", parsed.path, re.IGNORECASE)
        if not m:
            raise ValueError(f"Could not extract /in/<slug> from URL: {raw}")
        return urllib.parse.unquote(m.group(1)).strip("/")
    return raw.strip("/").removeprefix("in/").strip("/")


def resolve_post_url(post_url_or_urn: str) -> str:
    raw = (post_url_or_urn or "").strip()
    if not raw:
        raise ValueError("post_url must be a non-empty LinkedIn post URL or activity/ugcPost URN")
    if raw.startswith("urn:li:activity:") or raw.startswith("urn:li:ugcPost:"):
        return f"https://www.linkedin.com/feed/update/{raw.strip('/')}/"
    parsed = urllib.parse.urlparse(raw)
    host = parsed.netloc.lower()
    path = parsed.path or ""
    if parsed.scheme != "https" or host not in {"www.linkedin.com", "linkedin.com"}:
        raise ValueError(f"Only https://www.linkedin.com post URLs are permitted, got: {raw}")
    if not (path.startswith("/feed/update/") or path.startswith("/posts/")):
        raise ValueError(f"Expected a LinkedIn /feed/update/ or /posts/ URL, got: {raw}")
    return normalize_url(raw)


def resolve_company_slug(company_or_slug: str) -> str:
    raw = (company_or_slug or "").strip()
    if not raw:
        raise ValueError("company must be a non-empty LinkedIn company slug or /company/ URL")
    if "linkedin.com" in raw.lower():
        parsed = urllib.parse.urlparse(raw)
        m = re.search(r"/company/([^/?#]+)", parsed.path, re.IGNORECASE)
        if not m:
            raise ValueError(f"Could not extract /company/<slug> from URL: {raw}")
        return urllib.parse.unquote(m.group(1)).strip("/")
    return raw.strip("/").removeprefix("company/").strip("/")


def collapse_inline_duplicate(text: str) -> str:
    """Collapses exact doubled text caused by visual + screen-reader sibling spans."""
    s = re.sub(r"\s+", " ", text).strip()
    if not s:
        return ""
    parts = s.split(" ")
    if len(parts) >= 2 and len(parts) % 2 == 0:
        half = len(parts) // 2
        if parts[:half] == parts[half:]:
            return " ".join(parts[:half])
    m = re.match(r"^(\d[\d,.kKmM万]*)\s*(reactions?|likes?|comments?|reposts?|shares?|次?赞|条?评论|次?转发)\s+\1$", s, re.IGNORECASE)
    if m:
        return f"{m.group(1)} {m.group(2)}"
    return s


def sanitize_line(raw: str) -> str:
    s = (raw or "").replace("\u00a0", " ").replace("\u200b", "")
    s = VERIFY_BANNER_RE.sub("", s)
    s = INLINE_CONTACT_INFO_RE.sub("", s)
    s = HASHTAG_SPACE_RE.sub(r"#\1", s)
    s = re.sub(r"\s+", " ", s).strip()
    if not s:
        return ""
    s = collapse_inline_duplicate(s)
    low = s.lower().strip(" ·•|-")
    if not low or low in UI_CHROME_EXACT:
        return ""
    if UI_CHROME_LINE_RE.match(s):
        return ""
    return s


def clean_lines(lines: Iterable[str]) -> List[str]:
    cleaned: List[str] = []
    for raw in lines:
        for sub in str(raw or "").splitlines():
            s = sanitize_line(sub)
            if not s:
                continue
            if cleaned and cleaned[-1].lower() == s.lower():
                continue
            cleaned.append(s)
    return cleaned


def clean_person_name(raw: str) -> str:
    s = TITLE_NOTIF_PREFIX_RE.sub("", str(raw or "").strip())
    s = sanitize_line(s)
    s = DEGREE_BADGE_RE.sub("", s)
    s = PRONOUN_RE.sub("", s)
    s = re.sub(r"\s*[·•]\s*$", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return collapse_inline_duplicate(s)


def _parse_count_number(text: str) -> Optional[int]:
    m = re.search(r"(\d[\d,]*(?:\.\d+)?)\s*([kKmM万])?", text)
    if not m:
        return None
    val = float(m.group(1).replace(",", ""))
    suffix = (m.group(2) or "").lower()
    if suffix == "k":
        val *= 1000
    elif suffix == "m":
        val *= 1000000
    elif suffix == "万":
        val *= 10000
    return int(round(val))


def parse_engagement(hints: Iterable[str]) -> Dict[str, Optional[int]]:
    reactions: Optional[int] = None
    comments: Optional[int] = None
    reposts: Optional[int] = None

    for raw in hints:
        s = collapse_inline_duplicate(str(raw or ""))
        if not s:
            continue
        low = s.lower()
        num = _parse_count_number(s)
        if num is None:
            continue
        if any(tok in low for tok in ("comment", "评论", "コメント", "kommentar", "comentario", "comentário", "commenti")):
            comments = max(comments or 0, num)
        elif any(tok in low for tok in ("repost", "share", "转发", "再投稿", "partage", "compartid", "compartilh", "diffus")):
            reposts = max(reposts or 0, num)
        elif any(tok in low for tok in ("reaction", "like", "赞", "リアクション", "reaktion", "réaction", "reaccion", "reaç", "reactie", "reazion")):
            reactions = max(reactions or 0, num)
        elif re.fullmatch(r"\d[\d,.kKmM万]*", s) and reactions is None:
            reactions = num

    return {"reactions": reactions, "comments": comments, "reposts": reposts}


def _parse_experience_item(lines: List[str], inherited_company: str = "") -> Optional[Dict[str, Any]]:
    clean = clean_lines(lines)
    if not clean:
        return None

    date_idx: Optional[int] = None
    for i, ln in enumerate(clean):
        if DATE_RANGE_RE.search(ln):
            date_idx = i
            break

    title = ""
    company = inherited_company
    employment_type = ""
    date_range = ""
    location = ""
    desc_lines: List[str] = []

    if date_idx is not None:
        date_range = clean[date_idx]
        before = clean[:date_idx]
        after = clean[date_idx + 1 :]
        if len(before) >= 2:
            title = before[0]
            comp_line = before[1]
            if comp_line.lower() in EMPLOYMENT_TYPES:
                employment_type = comp_line
            elif "·" in comp_line:
                parts = [p.strip() for p in comp_line.split("·") if p.strip()]
                if parts[0].lower() in EMPLOYMENT_TYPES:
                    employment_type = parts[0]
                else:
                    company = parts[0]
                    if len(parts) > 1 and parts[1].lower() in EMPLOYMENT_TYPES:
                        employment_type = parts[1]
            else:
                company = comp_line
        elif len(before) == 1:
            title = before[0]

        if after:
            first_after = after[0]
            if len(first_after) <= 75 and not first_after.endswith(".") and LOCATION_HINT_RE.search(first_after):
                location = first_after
                desc_lines = after[1:]
            else:
                desc_lines = after
    else:
        if len(clean) < 2:
            return None
        title = clean[0]
        if clean[1].lower() in EMPLOYMENT_TYPES:
            employment_type = clean[1]
        else:
            company = clean[1]
        desc_lines = clean[2:]

    title = collapse_inline_duplicate(title)
    company = collapse_inline_duplicate(company)
    if not title and not company:
        return None

    return {
        "title": title,
        "company": company,
        "employment_type": employment_type,
        "date_range": date_range,
        "location": location,
        "is_current": bool(CURRENT_DATE_RE.search(date_range)),
        "description": "\n".join(desc_lines).strip(),
    }


def _parse_flat_experience_lines(raw_lines: List[str]) -> List[Dict[str, Any]]:
    """Splits LinkedIn 2026 SDUI flat Experience lines (no <li> wrappers) using date-range anchors."""
    clean = [ln for ln in clean_lines(raw_lines) if ln.lower() not in EXPERIENCE_HEADINGS]
    date_indices = [i for i, ln in enumerate(clean) if DATE_RANGE_RE.search(ln)]
    if not date_indices:
        return []

    out: List[Dict[str, Any]] = []
    for pos, d_idx in enumerate(date_indices):
        prev_d = date_indices[pos - 1] if pos > 0 else -1
        start = max(prev_d + 1, d_idx - 2)
        if pos + 1 < len(date_indices):
            end = max(d_idx + 1, date_indices[pos + 1] - 2)
        else:
            end = len(clean)

        block = [
            ln
            for k, ln in enumerate(clean[start:end])
            if not (start + k > d_idx and CURRENT_DATE_RE.fullmatch(ln))
        ]
        parsed = _parse_experience_item(block)
        if parsed:
            out.append(parsed)
    return out


def _extract_experiences_from_raw(raw_page: Dict[str, Any]) -> List[Dict[str, Any]]:
    experiences: List[Dict[str, Any]] = []
    seen: set[Tuple[str, str, str]] = set()

    candidate_items: List[Dict[str, Any]] = []
    flat_sections: List[List[str]] = []
    is_exp_url = "/details/experience" in (raw_page.get("url") or "").lower()

    for sec in raw_page.get("sections", []):
        heading = (sec.get("heading") or "").strip().lower()
        sec_lines = sec.get("lines") or []
        inferred_heading = heading or (sec_lines[0].strip().lower() if sec_lines else "")
        if inferred_heading in IGNORED_PROFILE_SECTIONS:
            continue
        if inferred_heading in EXPERIENCE_HEADINGS or (is_exp_url and not inferred_heading):
            items = sec.get("items") or []
            if items:
                candidate_items.extend(items)
            elif sec_lines:
                flat_sections.append(sec_lines)
    candidate_items.extend(raw_page.get("fallback_items", []))

    def add_exp(parsed: Optional[Dict[str, Any]]) -> None:
        if not parsed:
            return
        key = (parsed["title"].lower(), parsed["company"].lower(), parsed["date_range"].lower())
        if key in seen:
            return
        seen.add(key)
        experiences.append(parsed)

    for item in candidate_items:
        sub_items = item.get("sub_items")
        if sub_items:
            hdr = clean_lines(item.get("group_header") or [])
            inherited_co = hdr[0] if hdr else ""
            for sub_lines in sub_items:
                add_exp(_parse_experience_item(sub_lines, inherited_company=inherited_co))
            continue
        add_exp(_parse_experience_item(item.get("lines", [])))

    if not experiences:
        for flines in flat_sections:
            for parsed in _parse_flat_experience_lines(flines):
                add_exp(parsed)

    return experiences


def parse_person_profile(
    overview_raw: Dict[str, Any],
    experience_raw: Optional[Dict[str, Any]] = None,
    posts_raw: Optional[Dict[str, Any]] = None,
    max_posts: int = 5,
) -> Dict[str, Any]:
    """Parses raw sensor output from /in/<slug>/ (+ optional sub-pages) into clean person intelligence."""
    url = normalize_url(overview_raw.get("url") or "")
    sections = overview_raw.get("sections") or []

    name = ""
    headline = ""
    location = ""
    followers_or_connections = ""
    about = ""
    education: List[str] = []
    top_card_lines: List[str] = []

    known_section_headings = ABOUT_HEADINGS | EXPERIENCE_HEADINGS | EDUCATION_HEADINGS | OTHER_KNOWN_HEADINGS | IGNORED_PROFILE_SECTIONS

    for sec in sections:
        sec_lines = clean_lines(sec.get("lines", []))
        heading_raw = (sec.get("heading") or "").strip() or (sec_lines[0] if sec_lines else "")
        heading_low = heading_raw.lower()

        if heading_low in IGNORED_PROFILE_SECTIONS:
            continue

        if not name and heading_raw and heading_low not in known_section_headings:
            cand_name = clean_person_name(heading_raw)
            if cand_name and cand_name.lower() not in {"0 notifications", "notifications"}:
                name = cand_name
                top_card_lines = sec_lines
                continue

        if heading_low in ABOUT_HEADINGS and not about:
            body_lines = [ln for ln in sec_lines if ln.lower() not in ABOUT_HEADINGS]
            about = "\n".join(body_lines).strip()
        elif heading_low in EDUCATION_HEADINGS and not education:
            for item in sec.get("items", []):
                ilines = clean_lines(item.get("lines", []))
                if ilines:
                    education.append(" | ".join(ilines[:3]))

    if top_card_lines:
        body: List[str] = []
        for ln in top_card_lines:
            cleaned_as_name = clean_person_name(ln)
            if name and cleaned_as_name.lower() == name.lower():
                continue
            if PRONOUN_RE.fullmatch(ln) or DEGREE_BADGE_RE.fullmatch(ln):
                continue
            if FOLLOWERS_ONLY_RE.match(ln):
                if not followers_or_connections:
                    followers_or_connections = ln
                continue
            body.append(ln)

        if body:
            headline = body[0]
        for ln in body[1:]:
            if not location and LOCATION_HINT_RE.search(ln):
                location = ln
                break

    if not name:
        title_str = TITLE_NOTIF_PREFIX_RE.sub("", (overview_raw.get("title") or "").strip())
        if title_str:
            name = clean_person_name(re.sub(r"\s*\|\s*LinkedIn.*$", "", title_str, flags=re.IGNORECASE))

    experiences = _extract_experiences_from_raw(experience_raw) if experience_raw else []
    if not experiences:
        experiences = _extract_experiences_from_raw(overview_raw)

    current_exp = next((e for e in experiences if e.get("is_current")), None)
    current_title = current_exp["title"] if current_exp else ""
    current_company = current_exp["company"] if current_exp else ""

    if not current_company and headline:
        m_at = re.search(r"^(.+?)\s+(?:at|@|bei|chez|en)\s+([^|–—-]+)", headline, re.IGNORECASE)
        if m_at:
            current_title = current_title or m_at.group(1).strip(" |-·,")
            current_company = m_at.group(2).strip(" |-·,")

    result: Dict[str, Any] = {
        "slug": _extract_slug_from_url(url, "in"),
        "profile_url": url,
        "name": name,
        "headline": headline,
        "location": location,
        "current_title": current_title,
        "current_company": current_company,
        "network_metric": followers_or_connections,
        "about": about,
        "experiences": experiences,
        "education": education,
    }
    if posts_raw is not None:
        result["recent_posts"] = parse_posts_stream(posts_raw, limit=max_posts)
    return result


def _match_company_dt_field(key: str) -> Optional[str]:
    low = key.lower().strip(" :：")
    for field_name, aliases in COMPANY_DT_MAP.items():
        if any(alias in low for alias in aliases):
            return field_name
    return None


def parse_company_profile(
    about_raw: Dict[str, Any],
    posts_raw: Optional[Dict[str, Any]] = None,
    max_posts: int = 5,
) -> Dict[str, Any]:
    """Parses raw sensor output from /company/<slug>/about/ (+ optional /posts/) into clean company intelligence."""
    url = normalize_url(about_raw.get("url") or "")
    top_headings = clean_lines(about_raw.get("top_headings", []))
    name = top_headings[0] if top_headings else ""
    if not name:
        title_str = TITLE_NOTIF_PREFIX_RE.sub("", (about_raw.get("title") or "").strip())
        name = re.sub(r"\s*[:|]\s*(?:Overview|About|Posts|概述|简介|动态)?\s*\|?\s*LinkedIn.*$", "", title_str, flags=re.IGNORECASE).strip()

    fields: Dict[str, str] = {}
    website = ""
    for pair in about_raw.get("definition_pairs", []):
        k = sanitize_line(pair.get("key") or "")
        v = sanitize_line(pair.get("value") or "")
        if not k or not v:
            continue
        mapped = _match_company_dt_field(k)
        if mapped == "website":
            links = pair.get("links") or []
            website = normalize_url(links[0]["href"]) if links else v
            fields["website"] = website
        elif mapped:
            fields[mapped] = v

    all_dt_stop_keys = {alias for aliases in COMPANY_DT_MAP.values() for alias in aliases} | {"verified page"}
    tagline = ""
    followers = ""
    about = ""
    for sec in about_raw.get("sections", []):
        heading = (sec.get("heading") or "").strip().lower()
        lines = clean_lines(sec.get("lines", []))
        if not lines:
            continue
        if heading in ABOUT_HEADINGS and not about:
            body_lines = [ln for ln in lines if ln.lower() not in ABOUT_HEADINGS]
            about_chunks: List[str] = []
            for ln in body_lines:
                if ln.lower().strip(" :：") in all_dt_stop_keys:
                    break
                about_chunks.append(ln)
            about = "\n".join(about_chunks).strip()
        elif name and lines[0].lower() == name.lower():
            for ln in lines[1:]:
                if FOLLOWERS_ONLY_RE.match(ln):
                    followers = followers or ln
                elif not tagline and len(ln) <= 220:
                    tagline = ln

    result: Dict[str, Any] = {
        "slug": _extract_slug_from_url(url, "company"),
        "company_url": url,
        "name": name,
        "tagline": tagline,
        "industry": fields.get("industry", ""),
        "company_size": fields.get("company_size", ""),
        "headquarters": fields.get("headquarters", ""),
        "website": fields.get("website", website),
        "phone": fields.get("phone", ""),
        "founded": fields.get("founded", ""),
        "specialties": fields.get("specialties", ""),
        "followers": followers,
        "about": about,
    }
    if posts_raw is not None:
        result["recent_posts"] = parse_posts_stream(posts_raw, limit=max_posts)
    return result


def parse_posts_stream(raw_feed: Dict[str, Any], limit: int = 15) -> List[Dict[str, Any]]:
    """Extracts clean, deduplicated posts with real author links, timestamps, engagement, and external links."""
    out: List[Dict[str, Any]] = []
    seen_keys: set[str] = set()

    for card in raw_feed.get("posts", []):
        if len(out) >= limit:
            break
        raw_lines = clean_lines(card.get("lines", []))
        if not raw_lines:
            continue

        links = card.get("links") or []
        author_name = ""
        author_url = ""
        author_type = ""
        post_url = ""
        external_links: List[str] = []
        seen_ext: set[str] = set()

        urn = (card.get("urn") or "").strip()
        if urn and ("urn:li:activity:" in urn or "urn:li:ugcPost:" in urn):
            post_url = f"https://www.linkedin.com/feed/update/{urn}/"

        for lk in links:
            href = (lk.get("href") or "").strip()
            txt = (lk.get("text") or "").strip()
            if not href:
                continue
            low_href = href.lower()
            if ("/in/" in low_href or "/company/" in low_href or "/showcase/" in low_href) and "/overlay/" not in low_href and "/details/" not in low_href:
                norm = normalize_url(href)
                if "/in/" in norm or "/company/" in norm or "/showcase/" in norm:
                    if not author_url:
                        author_url = norm
                        author_type = "person" if "/in/" in norm else "company"
                    if not author_name and norm == author_url:
                        cand = clean_person_name(
                            re.sub(rf"\s+[\d,.]+[kKmM万]?\+?\s*{FOLLOWERS_TOKEN}.*$", "", txt, flags=re.IGNORECASE)
                        )
                        if cand and cand.lower() not in {"linkedin member", "view profile", "领英会员"}:
                            author_name = cand
            elif not post_url and ("/feed/update/" in low_href or "/posts/" in low_href):
                if "/company/" not in low_href or "/feed/update/" in low_href:
                    post_url = normalize_url(href)
            elif "linkedin.com" not in low_href or "lnkd.in" in low_href or "/safety/go" in low_href:
                clean_ext = normalize_url(href)
                if clean_ext and not clean_ext.startswith("mailto:") and clean_ext not in seen_ext:
                    seen_ext.add(clean_ext)
                    external_links.append(clean_ext)

        posted_at = ""
        author_headline = ""
        body_start_idx = 0

        for idx, ln in enumerate(raw_lines[:6]):
            if COLLAB_LEADIN_RE.match(ln):
                body_start_idx = idx + 1
                continue

            m_packed = PACKED_ACTOR_TIME_RE.match(ln)
            if m_packed:
                author_name = clean_person_name(m_packed.group(1))
                posted_at = m_packed.group(3).strip()
                body_start_idx = idx + 1
                break

            m_time = POST_TIME_RE.match(ln)
            if m_time:
                posted_at = m_time.group(1).strip()
                body_start_idx = idx + 1
                break

            if not author_name:
                m_trail = TRAILING_TIME_RE.match(ln)
                if m_trail:
                    author_name = clean_person_name(m_trail.group(1))
                    posted_at = m_trail.group(2).strip()
                    body_start_idx = idx + 1
                    break
                author_name = clean_person_name(ln)
                body_start_idx = max(body_start_idx, idx + 1)
                continue

            if author_name and clean_person_name(ln).lower() == author_name.lower():
                body_start_idx = max(body_start_idx, idx + 1)
                continue

            if FOLLOWERS_ONLY_RE.match(ln):
                body_start_idx = max(body_start_idx, idx + 1)
                continue

            has_upcoming_time = any(POST_TIME_RE.match(x) for x in raw_lines[idx + 1 : idx + 3])
            if has_upcoming_time and not author_headline and len(ln) <= 180:
                author_headline = ln
                body_start_idx = max(body_start_idx, idx + 1)
                continue

            break

        body_lines: List[str] = []
        for ln in raw_lines[body_start_idx:]:
            if re.fullmatch(
                r"\d[\d,.kKmM万]*\s*(?:reactions?|likes?|comments?|reposts?|shares?|次?赞|条?评论|次?转发|reaktionen|kommentare|réactions|commentaires|reacciones|comentarios)",
                ln,
                re.IGNORECASE,
            ):
                continue
            body_lines.append(ln)

        text = "\n".join(body_lines).strip()
        if not text and not author_name:
            continue

        dedup_key = post_url or f"{author_url}|{text[:120].lower()}"
        if dedup_key in seen_keys:
            continue
        seen_keys.add(dedup_key)

        out.append(
            {
                "author_name": author_name,
                "author_type": author_type or ("person" if "/in/" in author_url else "company" if "/company/" in author_url else ""),
                "author_headline": author_headline,
                "author_url": author_url,
                "posted_at": posted_at,
                "text": text,
                "engagement": parse_engagement(card.get("engagement_hints") or []),
                "post_url": post_url,
                "external_links": external_links,
            }
        )

    return out


def parse_company_search(raw_search: Dict[str, Any], limit: int = 10) -> List[Dict[str, Any]]:
    """Extracts deduplicated company search candidates with canonical /company/<slug>/ URLs."""
    out: List[Dict[str, Any]] = []
    seen: set[str] = set()

    for card in raw_search.get("results", []):
        if len(out) >= limit:
            break
        company_url = ""
        name_candidates: List[str] = []
        for lk in card.get("links", []):
            href = (lk.get("href") or "").strip()
            if "/company/" in href.lower():
                if not company_url:
                    company_url = normalize_url(href)
                cand_name = sanitize_line(lk.get("text") or "")
                if cand_name:
                    name_candidates.append(cand_name)
        if not company_url or company_url in seen:
            continue
        seen.add(company_url)

        name = min(name_candidates, key=len) if name_candidates else ""
        lines = clean_lines(card.get("lines", []))
        if not name and lines:
            name = lines[0]

        rest = [ln for ln in lines if ln.lower() != name.lower()]
        followers = ""
        meta = ""
        summary_lines: List[str] = []
        for ln in rest:
            if FOLLOWERS_ONLY_RE.match(ln):
                followers = followers or ln
            elif not meta:
                meta = ln
            else:
                summary_lines.append(ln)

        out.append(
            {
                "slug": _extract_slug_from_url(company_url, "company"),
                "name": name,
                "company_url": company_url,
                "industry_and_location": meta,
                "followers": followers,
                "summary": " ".join(summary_lines).strip(),
            }
        )

    return out


def parse_people_search(
    raw_search: Dict[str, Any],
    limit: int = 15,
    include_anonymous: bool = False,
) -> Dict[str, Any]:
    """Extracts deduplicated people search candidates while preserving clean extra_lines for Agent judgment."""
    people: List[Dict[str, Any]] = []
    seen_urls: set[str] = set()
    seen_anon: set[Tuple[str, str]] = set()
    anonymous_omitted = 0

    for card in raw_search.get("results", []):
        profile_url = ""
        name_candidates: List[str] = []
        for lk in card.get("links", []):
            href = (lk.get("href") or "").strip()
            low_href = href.lower()
            if "/in/" in low_href and "/overlay/" not in low_href and "/details/" not in low_href:
                norm = normalize_url(href)
                if "/in/" in norm:
                    if not profile_url:
                        profile_url = norm
                    cand = clean_person_name(lk.get("text") or "")
                    if cand and cand.lower() not in ANONYMOUS_MEMBER_NAMES and len(cand) <= 80:
                        name_candidates.append(cand)

        lines = clean_lines(card.get("lines", []))
        if not lines and not profile_url:
            continue

        name = min(name_candidates, key=len) if name_candidates else ""
        if not name and lines:
            name = clean_person_name(lines[0])

        is_anonymous = (not profile_url) or (name.lower() in ANONYMOUS_MEMBER_NAMES)
        if is_anonymous:
            profile_url = ""
            if not include_anonymous:
                anonymous_omitted += 1
                continue

        if profile_url:
            if profile_url in seen_urls:
                continue
            seen_urls.add(profile_url)

        rest: List[str] = []
        for idx, ln in enumerate(lines):
            if idx == 0 and name and clean_person_name(ln).lower() == name.lower():
                continue
            if DEGREE_BADGE_RE.fullmatch(ln) or PRONOUN_RE.fullmatch(ln):
                continue
            if FOLLOWERS_ONLY_RE.match(ln):
                continue
            rest.append(ln)

        headline = ""
        location = ""
        current_summary = ""
        extra_lines: List[str] = []

        for ln in rest:
            if not headline:
                headline = ln
            elif not current_summary and CURRENT_SUMMARY_RE.match(ln):
                current_summary = ln
            elif not location and len(ln) <= 80 and not ln.endswith(".") and LOCATION_HINT_RE.search(ln):
                location = ln
            else:
                extra_lines.append(ln)

        if is_anonymous:
            anon_key = (headline.lower(), current_summary.lower())
            if anon_key in seen_anon:
                continue
            seen_anon.add(anon_key)

        if len(people) >= limit:
            continue

        people.append(
            {
                "name": name,
                "slug": _extract_slug_from_url(profile_url, "in") if profile_url else "",
                "profile_url": profile_url,
                "headline": headline,
                "location": location,
                "current_summary": current_summary,
                "extra_lines": extra_lines,
                "is_anonymous": is_anonymous,
            }
        )

    return {
        "associated_members": sanitize_line(raw_search.get("associated_members") or ""),
        "anonymous_omitted_count": anonymous_omitted,
        "people": people,
    }


def _parse_single_comment_card(card: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    raw_lines = clean_lines(card.get("lines", []))
    if not raw_lines:
        return None

    author_name = ""
    author_url = ""
    author_type = ""
    is_author_reply = False
    external_links: List[str] = []
    seen_ext: set[str] = set()

    for lk in card.get("links", []):
        href = (lk.get("href") or "").strip()
        txt = (lk.get("text") or "").strip()
        if not href:
            continue
        low_href = href.lower()
        if ("/in/" in low_href or "/company/" in low_href or "/showcase/" in low_href) and "/overlay/" not in low_href and "/details/" not in low_href:
            norm = normalize_url(href)
            if "/in/" in norm or "/company/" in norm or "/showcase/" in norm:
                if not author_url:
                    author_url = norm
                    author_type = "person" if "/in/" in norm else "company"
                if not author_name and norm == author_url:
                    stripped_txt = re.sub(rf"\s+[\d,.]+[kKmM万]?\+?\s*{FOLLOWERS_TOKEN}.*$", "", txt, flags=re.IGNORECASE)
                    if TRAILING_AUTHOR_BADGE_RE.search(stripped_txt):
                        is_author_reply = True
                        stripped_txt = TRAILING_AUTHOR_BADGE_RE.sub("", stripped_txt)
                    cand = clean_person_name(stripped_txt)
                    if cand and cand.lower() not in ANONYMOUS_MEMBER_NAMES and cand.lower() != "view profile":
                        author_name = cand
        elif "linkedin.com" not in low_href or "lnkd.in" in low_href or "/safety/go" in low_href:
            clean_ext = normalize_url(href)
            if clean_ext and not clean_ext.startswith("mailto:") and clean_ext not in seen_ext:
                seen_ext.add(clean_ext)
                external_links.append(clean_ext)

    posted_at = ""
    author_headline = ""
    body_start_idx = 0

    for idx, ln in enumerate(raw_lines[:6]):
        if ln.lower() in AUTHOR_BADGE_WORDS:
            is_author_reply = True
            body_start_idx = max(body_start_idx, idx + 1)
            continue

        m_packed = PACKED_ACTOR_TIME_RE.match(ln)
        if m_packed:
            author_name = author_name or clean_person_name(m_packed.group(1))
            posted_at = m_packed.group(3).strip()
            body_start_idx = idx + 1
            break

        m_time = POST_TIME_RE.match(ln)
        if m_time:
            posted_at = m_time.group(1).strip()
            body_start_idx = idx + 1
            break

        if not author_name:
            m_trail = TRAILING_TIME_RE.match(ln)
            if m_trail:
                author_name = clean_person_name(m_trail.group(1))
                posted_at = m_trail.group(2).strip()
                body_start_idx = idx + 1
                break
            author_name = clean_person_name(ln)
            body_start_idx = max(body_start_idx, idx + 1)
            continue

        if author_name and clean_person_name(ln).lower() == author_name.lower():
            body_start_idx = max(body_start_idx, idx + 1)
            continue

        if FOLLOWERS_ONLY_RE.match(ln):
            body_start_idx = max(body_start_idx, idx + 1)
            continue

        has_upcoming_time = any(POST_TIME_RE.match(x) for x in raw_lines[idx + 1 : idx + 4])
        if has_upcoming_time and not author_headline and len(ln) <= 180:
            author_headline = ln
            body_start_idx = max(body_start_idx, idx + 1)
            continue

        break

    body_lines: List[str] = []
    for ln in raw_lines[body_start_idx:]:
        if re.fullmatch(
            r"\d[\d,.kKmM万]*\s*(?:reactions?|likes?|comments?|replies|reposts?|次?赞|条?评论|条?回复)",
            ln,
            re.IGNORECASE,
        ):
            continue
        body_lines.append(ln)

    text = "\n".join(body_lines).strip()
    if not text:
        return None

    for m_url in re.findall(r"https?://[^\s<>\"']+", text):
        cleaned_inline = normalize_url(m_url.rstrip(".,);"))
        if cleaned_inline and "linkedin.com" not in cleaned_inline.lower() and cleaned_inline not in seen_ext:
            seen_ext.add(cleaned_inline)
            external_links.append(cleaned_inline)

    return {
        "author_name": author_name,
        "author_slug": _extract_slug_from_url(author_url, "in") if "/in/" in author_url else _extract_slug_from_url(author_url, "company") if "/company/" in author_url else "",
        "author_type": author_type or ("person" if "/in/" in author_url else "company" if ("/company/" in author_url or "/showcase/" in author_url) else ""),
        "author_url": author_url,
        "author_headline": author_headline,
        "is_author_reply": is_author_reply,
        "posted_at": posted_at,
        "text": text,
        "engagement": parse_engagement(card.get("engagement_hints") or []),
        "external_links": external_links,
    }


def _split_tail_lines_into_comment_cards(tail_lines: List[str], tail_links: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Splits flat 2026 SDUI tail comment lines (after the main post) into individual comment cards using time anchors."""
    clean = clean_lines(tail_lines)
    if not clean:
        return []
    time_indices = [i for i, ln in enumerate(clean) if POST_TIME_RE.match(ln)]
    if not time_indices:
        return [{"lines": clean, "links": tail_links, "engagement_hints": []}] if len(clean) >= 2 else []

    cards: List[Dict[str, Any]] = []
    for pos, t_idx in enumerate(time_indices):
        prev_t = time_indices[pos - 1] if pos > 0 else -1
        # Look back up to 3 lines before timestamp for author / badge / headline (without crossing previous comment body)
        start = max(prev_t + 2 if prev_t >= 0 else 0, t_idx - 3)
        if pos + 1 < len(time_indices):
            next_t = time_indices[pos + 1]
            end = max(t_idx + 2, next_t - 3)
        else:
            end = len(clean)
        block = clean[start:end]
        if len(block) < 2:
            continue
        block_low = " ".join(block).lower()
        matched_links = [
            lk for lk in tail_links
            if (lk.get("text") and lk["text"].strip().lower() in block_low)
        ]
        cards.append({"lines": block, "links": matched_links, "engagement_hints": []})
    return cards


def parse_post_comments(raw_page: Dict[str, Any], limit: int = 25) -> Dict[str, Any]:
    """Parses a LinkedIn post detail page into the cleaned post and visible deduplicated comments."""
    page_url = normalize_url(raw_page.get("url") or "")
    post_obj: Optional[Dict[str, Any]] = None
    raw_post = raw_page.get("post")
    if isinstance(raw_post, dict):
        parsed_posts = parse_posts_stream({"posts": [raw_post]}, limit=1)
        if parsed_posts:
            post_obj = parsed_posts[0]
            if not post_obj.get("post_url") and page_url:
                post_obj["post_url"] = page_url

    raw_cards = list(raw_page.get("comments") or [])
    if not raw_cards and raw_page.get("tail_lines"):
        raw_cards = _split_tail_lines_into_comment_cards(
            raw_page.get("tail_lines") or [],
            raw_page.get("tail_links") or [],
        )

    comments: List[Dict[str, Any]] = []
    seen: set[Tuple[str, str]] = set()
    for card in raw_cards:
        if len(comments) >= limit:
            break
        parsed = _parse_single_comment_card(card)
        if not parsed:
            continue
        if post_obj and not parsed["author_url"] and parsed["author_name"] and parsed["author_name"].lower() == (post_obj.get("author_name") or "").lower():
            parsed["author_url"] = post_obj.get("author_url", "")
            parsed["author_type"] = post_obj.get("author_type", "")
        key = ((parsed["author_url"] or parsed["author_name"]).lower(), parsed["text"][:120].lower())
        if key in seen:
            continue
        seen.add(key)
        comments.append(parsed)

    return {
        "post_url": (post_obj or {}).get("post_url") or page_url,
        "post": post_obj,
        "comments": comments,
    }
