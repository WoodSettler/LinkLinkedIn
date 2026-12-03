// LinkedIn 2026 Read-Only Semantic DOM Sensor (MV3 ISOLATED World).
// Design principles (from GitHub research + LinkedIn 2026 StyleX/SDUI live verification):
// 1. Zero hardcoded hashed CSS classes — rely solely on semantic tags, ARIA roles, href patterns, and DOM geometry.
// 2. Zero DOM mutation — pure read-only recursive walker that:
//    - preserves `display: contents` SDUI wrappers (whose own getBoundingClientRect is 0x0 while children are visible);
//    - preserves visible text inside `<span aria-hidden="true">`;
//    - skips `.visually-hidden` / `1px×1px` screen-reader duplicates and UI control subtrees.
// 3. Adaptive inner scroll-container discovery (fixes LinkedIn 2026 window.scrollY === 0).

(() => {
  const SKIP_TAGS = new Set([
    "SCRIPT", "STYLE", "NOSCRIPT", "TEMPLATE", "SVG", "PATH", "IFRAME",
    "NAV", "FOOTER", "ASIDE", "BUTTON", "INPUT", "SELECT", "TEXTAREA", "FORM"
  ]);
  const SKIP_ROLES = new Set([
    "button", "navigation", "dialog", "menu", "menubar", "menuitem",
    "toolbar", "tablist", "tab", "alert", "status", "complementary", "banner"
  ]);
  const BLOCK_TAGS = new Set([
    "ADDRESS", "ARTICLE", "BLOCKQUOTE", "DD", "DIV", "DL", "DT", "FIELDSET",
    "FIGCAPTION", "FIGURE", "H1", "H2", "H3", "H4", "H5", "H6", "HEADER",
    "HR", "LI", "MAIN", "OL", "P", "PRE", "SECTION", "TABLE", "TR", "UL"
  ]);
  const SR_ONLY_CLASS_RE = /(?:^|\s)(?:visually-hidden|sr-only|a11y-text|screen-reader)(?:\s|$)/i;
  const CHALLENGE_URL_RE = /\/(?:checkpoint|authwall|challenge|uas\/login|login)(?:\/|\?|$)/i;

  function isHiddenOrSrOnly(el) {
    if (!el || el.nodeType !== 1) return true;
    if (el.hidden) return true;
    const cls = typeof el.className === "string" ? el.className : "";
    if (cls && SR_ONLY_CLASS_RE.test(cls)) return true;

    const st = typeof window.getComputedStyle === "function" ? window.getComputedStyle(el) : null;
    if (st) {
      if (st.display === "none" || st.visibility === "hidden" || st.opacity === "0") {
        return true;
      }
      // Standard CSS visually-hidden / sr-only clip box
      if (
        st.position === "absolute" &&
        st.overflow === "hidden" &&
        (st.clip === "rect(0px, 0px, 0px, 0px)" || st.clipPath === "inset(50%)")
      ) {
        return true;
      }
      // LinkedIn 2026 SDUI relies heavily on `display: contents` wrapper divs whose own rect is 0x0
      if (st.display === "contents") {
        return false;
      }
    }

    if (typeof el.getBoundingClientRect === "function") {
      const r = el.getBoundingClientRect();
      const hasElementChildren = Boolean(el.children && el.children.length > 0);
      if (r.width === 0 && r.height === 0) {
        // Never discard container wrappers with element children unless clipped by overflow:hidden
        if (!hasElementChildren || (st && st.overflow === "hidden")) {
          return true;
        }
      }
      if (r.width <= 1 && r.height <= 1) {
        if (st && (st.overflow === "hidden" || st.position === "absolute")) {
          return true;
        }
      }
    }
    return false;
  }

  function shouldSkipElement(el, opts = {}) {
    if (!el || el.nodeType !== 1) return true;
    if (SKIP_TAGS.has(el.tagName)) return true;
    const role = (el.getAttribute("role") || "").toLowerCase();
    if (role && SKIP_ROLES.has(role) && !(opts.allowArticleRole && role === "article")) {
      return true;
    }
    if (isHiddenOrSrOnly(el)) return true;
    return false;
  }

  function extractCleanLines(root, maxLines = 200) {
    if (!root) return [];
    const lines = [];
    let currentBuf = "";

    function flush() {
      const cleaned = currentBuf.replace(/\s+/g, " ").trim();
      currentBuf = "";
      if (cleaned && lines.length < maxLines) {
        lines.push(cleaned);
      }
    }

    function walk(node) {
      if (lines.length >= maxLines || !node) return;
      if (node.nodeType === 3) {
        const txt = (node.nodeValue || "").replace(/\s+/g, " ");
        if (txt.trim()) {
          currentBuf += (currentBuf && !currentBuf.endsWith(" ") && !txt.startsWith(" ") ? " " : "") + txt;
        }
        return;
      }
      if (node.nodeType !== 1) return;
      if (node !== root && shouldSkipElement(node)) return;

      const isBlock = BLOCK_TAGS.has(node.tagName);
      if (node.tagName === "BR") {
        flush();
        return;
      }
      if (isBlock) flush();

      const children = node.childNodes;
      for (let i = 0; i < children.length && lines.length < maxLines; i += 1) {
        walk(children[i]);
      }

      if (isBlock) flush();
    }

    walk(root);
    flush();
    return lines;
  }

  function resolveUrl(rawHref) {
    if (!rawHref) return "";
    try {
      return new URL(rawHref, window.location.href).href;
    } catch {
      return rawHref;
    }
  }

  function extractLinks(root, maxLinks = 60) {
    if (!root) return [];
    const out = [];
    const seen = new Set();
    const anchors = root.querySelectorAll("a[href]");
    for (let i = 0; i < anchors.length && out.length < maxLinks; i += 1) {
      const a = anchors[i];
      if (isHiddenOrSrOnly(a)) continue;
      const href = resolveUrl(a.getAttribute("href") || a.href || "");
      if (!href || href.startsWith("javascript:") || href.startsWith("#")) continue;
      const textLines = extractCleanLines(a, 4);
      const text = textLines.join(" ").trim().slice(0, 180);
      const key = `${href}|${text}`;
      if (seen.has(key)) continue;
      seen.add(key);
      out.push({ href, text });
    }
    return out;
  }

  function detectChallenge() {
    const route = `${window.location.pathname || ""}${window.location.search || ""}`;
    if (CHALLENGE_URL_RE.test(route)) {
      return { detected: true, reason: `CHALLENGE_URL:${route}` };
    }
    const captchaSelectors = [
      "iframe[src*='captcha']",
      "iframe[src*='arkoselabs']",
      "form[action*='checkpoint']",
      "#captcha-internal"
    ];
    for (const sel of captchaSelectors) {
      const node = document.querySelector(sel);
      if (node && !isHiddenOrSrOnly(node)) {
        return { detected: true, reason: `CHALLENGE_DOM:${sel}` };
      }
    }
    return { detected: false, reason: null };
  }

  function findScrollContainer() {
    const main = document.querySelector("main");
    const candidates = [];

    let cur = main;
    while (cur && cur !== document.body && cur !== document.documentElement) {
      candidates.push(cur);
      cur = cur.parentElement;
    }

    const allDivs = document.querySelectorAll("main, div");
    for (let i = 0; i < allDivs.length && candidates.length < 120; i += 1) {
      const el = allDivs[i];
      if (el.scrollHeight > el.clientHeight + 60 && el.clientHeight >= 250 && el.clientWidth >= 300) {
        candidates.push(el);
      }
    }

    let best = null;
    let bestScore = -1;
    const seen = new Set();

    for (const el of candidates) {
      if (!el || seen.has(el)) continue;
      seen.add(el);
      const st = typeof window.getComputedStyle === "function" ? window.getComputedStyle(el) : null;
      if (!st) continue;
      if (!/auto|scroll|overlay/i.test(st.overflowY || "")) continue;
      const scrollable = (el.scrollHeight || 0) - (el.clientHeight || 0);
      if (scrollable < 40) continue;
      const containsMain = main ? (el === main || el.contains(main)) : false;
      const score = scrollable + (containsMain ? 100000 : 0) + (el.clientHeight || 0);
      if (score > bestScore) {
        bestScore = score;
        best = el;
      }
    }

    return best || document.scrollingElement || document.documentElement || document.body;
  }

  function getScrollMetrics(container) {
    const isDoc =
      container === document.documentElement ||
      container === document.body ||
      container === document.scrollingElement;
    const scrollTop = isDoc
      ? Math.round(window.scrollY || (container ? container.scrollTop : 0) || 0)
      : Math.round(container ? container.scrollTop : 0);
    const scrollHeight = Math.round(container ? container.scrollHeight : 0);
    const clientHeight = Math.round(
      isDoc ? (window.innerHeight || (container ? container.clientHeight : 0)) : (container ? container.clientHeight : 0)
    );
    return {
      is_inner_container: !isDoc,
      scroll_top: scrollTop,
      scroll_height: scrollHeight,
      client_height: clientHeight,
      at_bottom: scrollHeight > 0 && scrollTop + clientHeight >= scrollHeight - 24
    };
  }

  function scrollPageContainer(deltaY = 900, settleMs = 800, cb = null) {
    const container = findScrollContainer();
    const before = getScrollMetrics(container);
    const isDoc = !before.is_inner_container;
    if (isDoc) {
      window.scrollBy({ top: deltaY, behavior: "smooth" });
    } else if (typeof container.scrollBy === "function") {
      container.scrollBy({ top: deltaY, behavior: "smooth" });
    } else {
      container.scrollTop += deltaY;
    }

    setTimeout(() => {
      const after = getScrollMetrics(container);
      const res = {
        ok: true,
        moved_px: after.scroll_top - before.scroll_top,
        before,
        after
      };
      if (cb) cb(res);
    }, settleMs);
  }

  function getMainRoot() {
    return document.querySelector("main") || document.body;
  }

  function extractSectionHeading(sec) {
    const headings = sec.querySelectorAll("h1, h2");
    for (let i = 0; i < headings.length; i += 1) {
      const h = headings[i];
      if (isHiddenOrSrOnly(h)) continue;
      const lines = extractCleanLines(h, 2);
      const txt = lines.join(" ").trim();
      if (txt) return txt.slice(0, 160);
    }
    return "";
  }

  function extractListItemsFromContainer(container, maxItems = 40) {
    const items = [];
    const seen = new Set();
    const listNodes = container.querySelectorAll("li");
    for (let i = 0; i < listNodes.length && items.length < maxItems; i += 1) {
      const li = listNodes[i];
      if (isHiddenOrSrOnly(li)) continue;
      const parentLi = li.parentElement ? li.parentElement.closest("li") : null;
      if (parentLi && container.contains(parentLi)) {
        continue;
      }

      // Detect grouped multi-role experience item (e.g., 1 company with nested <ul> of roles)
      const nestedLis = Array.from(li.querySelectorAll("ul > li, ol > li")).filter((n) => !isHiddenOrSrOnly(n));
      if (nestedLis.length >= 2) {
        const allLines = extractCleanLines(li, 80);
        const subItems = [];
        for (const sub of nestedLis) {
          const subLines = extractCleanLines(sub, 20);
          if (subLines.length > 0) subItems.push(subLines);
        }
        const firstSubLine = subItems.length > 0 ? subItems[0][0] : "";
        const headerLines = [];
        for (const ln of allLines) {
          if (firstSubLine && ln === firstSubLine) break;
          headerLines.push(ln);
        }
        const sig = `GROUP|${headerLines.join("|")}|${subItems.length}`;
        if (!seen.has(sig) && subItems.length > 0) {
          seen.add(sig);
          items.push({
            lines: allLines,
            group_header: headerLines,
            sub_items: subItems,
            links: extractLinks(li, 12)
          });
          continue;
        }
      }

      const lines = extractCleanLines(li, 30);
      if (lines.length === 0) continue;
      const sig = lines.join("|");
      if (seen.has(sig)) continue;
      seen.add(sig);
      items.push({
        lines,
        links: extractLinks(li, 10)
      });
    }
    return items;
  }

  function extractPersonPage() {
    const main = getMainRoot();
    const rawSections = Array.from(main.querySelectorAll("section")).filter((s) => !isHiddenOrSrOnly(s));
    const sections = [];

    for (let i = 0; i < rawSections.length && sections.length < 25; i += 1) {
      const sec = rawSections[i];
      const parentSec = sec.parentElement ? sec.parentElement.closest("section") : null;
      if (parentSec && main.contains(parentSec)) continue;

      const heading = extractSectionHeading(sec);
      const lines = extractCleanLines(sec, 120);
      if (lines.length === 0) continue;

      const items = extractListItemsFromContainer(sec, 30);
      const links = extractLinks(sec, 30);
      sections.push({
        heading,
        lines,
        items,
        links
      });
    }

    const fallbackItems = sections.length === 0 ? extractListItemsFromContainer(main, 40) : [];

    return {
      mode: "person",
      url: window.location.href,
      title: document.title || "",
      sections,
      fallback_items: fallbackItems
    };
  }

  function extractCompanyPage() {
    const main = getMainRoot();
    const topHeadings = Array.from(main.querySelectorAll("h1, h2"))
      .filter((h) => !isHiddenOrSrOnly(h))
      .map((h) => extractCleanLines(h, 2).join(" ").trim())
      .filter(Boolean)
      .slice(0, 10);

    const definitionPairs = [];
    const dts = main.querySelectorAll("dt");
    for (let i = 0; i < dts.length && definitionPairs.length < 30; i += 1) {
      const dt = dts[i];
      if (isHiddenOrSrOnly(dt)) continue;
      const key = extractCleanLines(dt, 2).join(" ").trim();
      const dd = dt.nextElementSibling && dt.nextElementSibling.tagName === "DD" ? dt.nextElementSibling : null;
      const valLines = dd ? extractCleanLines(dd, 12) : [];
      const valLinks = dd ? extractLinks(dd, 6) : [];
      if (key && valLines.length > 0) {
        definitionPairs.push({
          key,
          value: valLines.join(" | "),
          links: valLinks
        });
      }
    }

    const rawSections = Array.from(main.querySelectorAll("section")).filter((s) => !isHiddenOrSrOnly(s));
    const sections = [];
    for (let i = 0; i < rawSections.length && sections.length < 20; i += 1) {
      const sec = rawSections[i];
      const parentSec = sec.parentElement ? sec.parentElement.closest("section") : null;
      if (parentSec && main.contains(parentSec)) continue;
      const heading = extractSectionHeading(sec);
      const lines = extractCleanLines(sec, 100);
      if (lines.length === 0) continue;
      sections.push({
        heading,
        lines,
        links: extractLinks(sec, 25)
      });
    }

    return {
      mode: "company",
      url: window.location.href,
      title: document.title || "",
      top_headings: topHeadings,
      definition_pairs: definitionPairs,
      sections,
      main_lines: sections.length === 0 ? extractCleanLines(main, 120) : []
    };
  }

  function extractEngagementHints(card) {
    const hints = [];
    const nodes = card.querySelectorAll("button, a, span[aria-hidden='true']");
    for (let i = 0; i < nodes.length && hints.length < 20; i += 1) {
      const n = nodes[i];
      if (isHiddenOrSrOnly(n)) continue;
      const aria = (n.getAttribute("aria-label") || "").trim();
      const txt = (n.textContent || "").replace(/\s+/g, " ").trim();
      for (const candidate of [aria, txt]) {
        if (!candidate || candidate.length > 60) continue;
        if (/^\d[\d,.kKmM万]*\s*(?:reactions?|likes?|comments?|reposts?|shares?|次?赞|条?评论|次?转发|件のリアクション|件のコメント|件の再投稿|reaktionen|kommentare|réactions|commentaires|partages|reacciones|comentarios|reações|comentários|reacties|reazioni|commenti)?$/i.test(candidate) ||
            /\b\d[\d,.kKmM]*\s+(?:reactions?|likes?|comments?|reposts?|shares?|reaktionen|kommentare|réactions|commentaires|partages|reacciones|comentarios|reações|comentários|reacties|reazioni|commenti)\b/i.test(candidate) ||
            /\d[\d,.万]*\s*(?:次?赞|条?评论|次?转发|件のリアクション|件のコメント|件の再投稿)/.test(candidate)) {
          if (!hints.includes(candidate)) hints.push(candidate);
        }
      }
    }
    return hints;
  }

  function findPostCards(main) {
    const cards = [];
    const seen = new Set();

    function addCard(el) {
      if (!el || seen.has(el) || isHiddenOrSrOnly(el)) return;
      for (const existing of seen) {
        if (existing.contains(el)) return;
      }
      seen.add(el);
      cards.push(el);
    }

    // Priority 1: Classic Voyager URN / explicit feed update landmarks
    const primarySelectors = [
      "[data-urn*='urn:li:activity:']",
      "[data-urn*='urn:li:ugcPost:']",
      "[data-view-name='feed-full-update']",
      "article",
      "[role='article']"
    ];
    for (const sel of primarySelectors) {
      const nodes = main.querySelectorAll(sel);
      for (let i = 0; i < nodes.length; i += 1) {
        addCard(nodes[i]);
      }
      if (cards.length >= 2) return cards;
    }

    // Priority 2: LinkedIn 2026 SDUI search results (`[role="list"] > [role="listitem"]`)
    const listItems = main.querySelectorAll("[role='listitem']");
    for (let i = 0; i < listItems.length; i += 1) {
      const item = listItems[i];
      if (item.querySelector("[role='listitem']")) continue;
      const hasActor = Boolean(item.querySelector("a[href*='/in/'], a[href*='/company/'], a[href*='/feed/update/']"));
      const textLen = (item.textContent || "").trim().length;
      if (hasActor && textLen >= 50) {
        addCard(item);
      }
    }
    if (cards.length >= 1) return cards;

    // Priority 3: Bounded ancestor walk from actor links (never climb up to a multi-post container)
    const authorLinks = main.querySelectorAll("a[href*='/in/'], a[href*='/company/']");
    for (let i = 0; i < authorLinks.length; i += 1) {
      const a = authorLinks[i];
      if (isHiddenOrSrOnly(a)) continue;
      let cur = a.parentElement;
      let chosen = null;
      for (let depth = 0; depth < 8 && cur && cur !== main && cur !== document.body; depth += 1) {
        const textLen = (cur.textContent || "").trim().length;
        const distinctActors = new Set(
          Array.from(cur.querySelectorAll("a[href*='/in/'], a[href*='/company/']"))
            .map((x) => (x.getAttribute("href") || "").split("?")[0])
        ).size;
        if (distinctActors > 4 || textLen > 8000) break;
        if (textLen >= 80 && (cur.tagName === "LI" || cur.getAttribute("role") === "listitem" || cur.getAttribute("data-view-name") || cur.getAttribute("componentkey"))) {
          chosen = cur;
        }
        cur = cur.parentElement;
      }
      if (chosen) addCard(chosen);
    }
    return cards;
  }

  function extractPostsFeed(maxPosts = 30) {
    const main = getMainRoot();
    const cards = findPostCards(main);
    const posts = [];

    for (let i = 0; i < cards.length && posts.length < maxPosts; i += 1) {
      const card = cards[i];
      const urn =
        card.getAttribute("data-urn") ||
        card.getAttribute("data-chameleon-result-urn") ||
        (card.querySelector("[data-urn]") ? card.querySelector("[data-urn]").getAttribute("data-urn") : "") ||
        "";
      const lines = extractCleanLines(card, 80);
      if (lines.length === 0) continue;
      const links = extractLinks(card, 30);
      const engagementHints = extractEngagementHints(card);

      posts.push({
        urn,
        lines,
        links,
        engagement_hints: engagementHints
      });
    }

    return {
      mode: "posts",
      url: window.location.href,
      title: document.title || "",
      posts
    };
  }

  function extractCompanySearch(maxResults = 20) {
    const main = getMainRoot();
    const results = [];
    const seenContainers = new Set();
    const compLinks = main.querySelectorAll("a[href*='/company/']");

    for (let i = 0; i < compLinks.length && results.length < maxResults; i += 1) {
      const a = compLinks[i];
      if (isHiddenOrSrOnly(a)) continue;
      const card =
        a.closest("[role='listitem'], li, [data-chameleon-result-urn], [data-view-name]") ||
        a.parentElement;
      if (!card || seenContainers.has(card) || card === main) continue;
      seenContainers.add(card);

      const lines = extractCleanLines(card, 20);
      const links = extractLinks(card, 8);
      if (lines.length === 0 && links.length === 0) continue;
      results.push({ lines, links });
    }

    return {
      mode: "company_search",
      url: window.location.href,
      title: document.title || "",
      results
    };
  }

  function extractPeopleSearch(maxResults = 30) {
    const main = getMainRoot();
    const pathname = (window.location.pathname || "").toLowerCase();
    const isCompanyPeople = /\/company\/[^/]+\/people/.test(pathname);
    const results = [];
    const seenContainers = new Set();
    let associatedMembers = "";

    function pushCard(card) {
      if (!card || seenContainers.has(card) || card === main || isHiddenOrSrOnly(card)) return;
      for (const existing of seenContainers) {
        if (existing.contains(card)) return;
      }
      const lines = extractCleanLines(card, 16);
      const links = extractLinks(card, 8);
      if (lines.length === 0 && links.length === 0) return;
      seenContainers.add(card);
      results.push({ lines, links });
    }

    if (isCompanyPeople) {
      const rawSections = Array.from(main.querySelectorAll("section")).filter((s) => !isHiddenOrSrOnly(s));
      for (let i = 0; i < rawSections.length && results.length < maxResults; i += 1) {
        const sec = rawSections[i];
        const parentSec = sec.parentElement ? sec.parentElement.closest("section") : null;
        if (parentSec && main.contains(parentSec)) continue;
        const heading = extractSectionHeading(sec);
        if (heading) {
          if (/\d[\d,.]*\s*(?:associated\s+members?|employees?|名员工|位员工|关联成员|人の社員|beschäftigte|employés|empleados)/i.test(heading)) {
            associatedMembers = heading;
          }
          continue;
        }
        const hasProfileLink = Boolean(sec.querySelector("a[href*='/in/']"));
        const lines = extractCleanLines(sec, 12);
        if (hasProfileLink || (lines.length >= 2 && lines.length <= 10)) {
          pushCard(sec);
        }
      }
    }

    if (results.length === 0) {
      // Priority 1: Named /in/ links inside standard listitem/li/card containers
      const profileLinks = main.querySelectorAll("a[href*='/in/']");
      for (let i = 0; i < profileLinks.length && results.length < maxResults; i += 1) {
        const a = profileLinks[i];
        if (isHiddenOrSrOnly(a)) continue;
        const card =
          a.closest("[role='listitem'], li, [data-chameleon-result-urn], [data-view-name]") ||
          a.parentElement;
        if (card && card !== main) {
          pushCard(card);
        }
      }

      // Priority 2: LinkedIn 2026 SDUI flat search results where each card is an <a> inside <section>
      // (including both named /in/ anchors and anonymous LinkedIn Member anchors pointing to "/")
      const anchors = main.querySelectorAll("section a[href]");
      for (let i = 0; i < anchors.length && results.length < maxResults; i += 1) {
        const a = anchors[i];
        if (isHiddenOrSrOnly(a)) continue;
        const href = resolveUrl(a.getAttribute("href") || a.href || "");
        const lines = extractCleanLines(a, 10);
        if (lines.length < 2) continue;
        if (/\/in\//i.test(href) || /^https:\/\/www\.linkedin\.com\/?$/i.test(href)) {
          if (seenContainers.has(a)) continue;
          let insideExisting = false;
          for (const existing of seenContainers) {
            if (existing.contains(a)) {
              insideExisting = true;
              break;
            }
          }
          if (insideExisting) continue;
          seenContainers.add(a);
          results.push({
            lines,
            links: [{ href, text: lines.join(" ").slice(0, 180) }]
          });
        }
      }
    }

    return {
      mode: "people_search",
      url: window.location.href,
      title: document.title || "",
      associated_members: associatedMembers,
      results
    };
  }

  function extractPostComments(maxComments = 30) {
    const main = getMainRoot();
    const postCards = findPostCards(main);
    const mainPostCard = postCards.length > 0 ? postCards[0] : null;

    let post = null;
    if (mainPostCard) {
      const urn =
        mainPostCard.getAttribute("data-urn") ||
        mainPostCard.getAttribute("data-chameleon-result-urn") ||
        (mainPostCard.querySelector("[data-urn]") ? mainPostCard.querySelector("[data-urn]").getAttribute("data-urn") : "") ||
        "";
      post = {
        urn,
        lines: extractCleanLines(mainPostCard, 100),
        links: extractLinks(mainPostCard, 30),
        engagement_hints: extractEngagementHints(mainPostCard)
      };
    }

    const commentRoot = (mainPostCard && mainPostCard.closest("section")) || main;
    const comments = [];
    const seen = new Set();

    function addCommentNode(el) {
      if (!el || seen.has(el) || el === main || el === commentRoot || isHiddenOrSrOnly(el)) return;
      if (mainPostCard && (el === mainPostCard || el.contains(mainPostCard) || mainPostCard.contains(el))) return;
      for (const existing of seen) {
        if (existing.contains(el)) return;
      }
      const lines = extractCleanLines(el, 30);
      if (lines.length < 2) return;
      seen.add(el);
      comments.push({
        urn: el.getAttribute("data-id") || el.getAttribute("data-urn") || "",
        lines,
        links: extractLinks(el, 12),
        engagement_hints: extractEngagementHints(el)
      });
    }

    // Priority 1: Explicit semantic comment landmarks within the post's section
    const commentSelectors = [
      "[data-id*='urn:li:comment:']",
      "[data-urn*='urn:li:comment:']",
      "[data-view-name*='comment-item']",
      "[data-view-name*='comment-container']",
      "[data-view-name*='feed-comment']",
      "article",
      "[role='article']"
    ];
    for (const sel of commentSelectors) {
      const nodes = commentRoot.querySelectorAll(sel);
      for (let i = 0; i < nodes.length && comments.length < maxComments; i += 1) {
        addCommentNode(nodes[i]);
      }
      if (comments.length >= 1) break;
    }

    // Priority 2: LinkedIn 2026 SDUI bounded ancestor walk from actor links inside post's section outside mainPostCard
    if (comments.length === 0) {
      const actorLinks = commentRoot.querySelectorAll("a[href*='/in/'], a[href*='/company/'], a[href*='/showcase/']");
      for (let i = 0; i < actorLinks.length && comments.length < maxComments; i += 1) {
        const a = actorLinks[i];
        if (isHiddenOrSrOnly(a)) continue;
        if (mainPostCard && mainPostCard.contains(a)) continue;

        let cur = a.parentElement;
        let chosen = null;
        for (let depth = 0; depth < 7 && cur && cur !== commentRoot && cur !== main && cur !== document.body; depth += 1) {
          if (mainPostCard && (cur === mainPostCard || cur.contains(mainPostCard))) break;
          const lines = extractCleanLines(cur, 20);
          const textLen = lines.join(" ").length;
          if (textLen > 3500) break;
          if (lines.length >= 2 && textLen >= 12) {
            chosen = cur;
            if (cur.tagName === "ARTICLE" || cur.tagName === "LI" || cur.getAttribute("role") === "listitem" || cur.getAttribute("data-view-name") || cur.getAttribute("componentkey")) {
              break;
            }
          }
          cur = cur.parentElement;
        }
        if (chosen) addCommentNode(chosen);
      }
    }

    // Priority 3: Tail lines & links inside the post's enclosing section after mainPostCard
    let tailLines = [];
    let tailLinks = [];
    if (comments.length === 0) {
      const container = (mainPostCard && mainPostCard.closest("section")) || main.querySelector("section") || main;
      const allLines = extractCleanLines(container, 200);
      const postLineCount = post ? post.lines.length : 0;
      if (postLineCount > 0 && allLines.length > postLineCount) {
        tailLines = allLines.slice(postLineCount);
      }
      const postHrefs = new Set((post ? post.links : []).map((l) => `${l.href}|${l.text}`));
      tailLinks = extractLinks(container, 60).filter((l) => !postHrefs.has(`${l.href}|${l.text}`));
    }

    return {
      mode: "post_comments",
      url: window.location.href,
      title: document.title || "",
      post,
      comments,
      tail_lines: tailLines,
      tail_links: tailLinks
    };
  }

  function detectAutoMode() {
    const p = (window.location.pathname || "").toLowerCase();
    if (p.includes("/feed/update/") || p.startsWith("/posts/")) return "post_comments";
    if (p.includes("/search/results/content")) return "posts";
    if (p.includes("/search/results/companies")) return "company_search";
    if (p.includes("/search/results/people") || /\/company\/[^/]+\/people/.test(p)) return "people_search";
    if (p.includes("/recent-activity/") || /\/company\/[^/]+\/posts/.test(p)) return "posts";
    if (p.startsWith("/company/")) return "company";
    if (p.startsWith("/in/")) return "person";
    return "posts";
  }

  function extractLinkedIn(mode = "auto", options = {}) {
    const challenge = detectChallenge();
    const scrollMeta = getScrollMetrics(findScrollContainer());
    if (challenge.detected) {
      return {
        challenge_detected: true,
        challenge_reason: challenge.reason,
        url: window.location.href,
        title: document.title || "",
        scroll: scrollMeta
      };
    }

    const resolvedMode = mode === "auto" ? detectAutoMode() : mode;
    let payload;
    if (resolvedMode === "person") {
      payload = extractPersonPage();
    } else if (resolvedMode === "company") {
      payload = extractCompanyPage();
    } else if (resolvedMode === "company_search") {
      payload = extractCompanySearch(Number(options.max_results || 20));
    } else if (resolvedMode === "people_search") {
      payload = extractPeopleSearch(Number(options.max_results || 30));
    } else if (resolvedMode === "post_comments") {
      payload = extractPostComments(Number(options.max_comments || 30));
    } else {
      payload = extractPostsFeed(Number(options.max_posts || 30));
    }

    return Object.assign(
      {
        challenge_detected: false,
        challenge_reason: null,
        scroll: scrollMeta
      },
      payload
    );
  }

  globalThis.__linkedinMcpSensor = {
    extractLinkedIn,
    extractCleanLines,
    findScrollContainer,
    detectChallenge
  };

  if (typeof chrome !== "undefined" && chrome.runtime && chrome.runtime.onMessage) {
    chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
      if (!msg || typeof msg.type !== "string") return false;
      try {
        if (msg.type === "EXTRACT_LINKEDIN") {
          sendResponse(extractLinkedIn(msg.mode || "auto", msg.options || {}));
          return false;
        }
        if (msg.type === "SCROLL_CONTAINER") {
          scrollPageContainer(
            Number(msg.delta_y || 900),
            Number(msg.settle_ms || 850),
            (res) => sendResponse(res)
          );
          return true;
        }
      } catch (err) {
        sendResponse({ error: err && err.message ? err.message : String(err) });
      }
      return false;
    });

    if (typeof chrome.runtime.sendMessage === "function") {
      chrome.runtime.sendMessage({ type: "SENSOR_READY", url: window.location.href }, () => {
        if (chrome.runtime.lastError) {
          // Ignore transient SW cold-start error
        }
      });
    }
  }
})();
