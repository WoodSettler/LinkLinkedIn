import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";

const sensorPath = path.resolve("extension-mv3/content_sensor.js");
const code = fs.readFileSync(sensorPath, "utf8");

function makeText(v) {
  return { nodeType: 3, nodeValue: v };
}

function makeEl(tag, opts = {}, children = []) {
  const el = {
    nodeType: 1,
    tagName: tag.toUpperCase(),
    className: opts.className || "",
    hidden: Boolean(opts.hidden),
    attrs: opts.attrs || {},
    styleObj: opts.style || {
      display: "block",
      visibility: "visible",
      opacity: "1",
      overflowY: "visible",
    },
    rect: opts.rect || { width: 200, height: 24 },
    scrollHeight: opts.scrollHeight || 24,
    clientHeight: opts.clientHeight || 24,
    clientWidth: opts.clientWidth || 200,
    scrollTop: opts.scrollTop || 0,
    childNodes: children,
    parentElement: null,
    getAttribute(k) {
      return this.attrs[k] || null;
    },
    getBoundingClientRect() {
      return this.rect;
    },
    querySelector() {
      return null;
    },
    querySelectorAll() {
      return [];
    },
    closest(sel) {
      let cur = this;
      const target = sel.toUpperCase();
      while (cur) {
        if (cur.tagName === target) return cur;
        cur = cur.parentElement;
      }
      return null;
    },
    contains(other) {
      if (other === this) return true;
      return this.childNodes.some((c) => c.nodeType === 1 && c.contains(other));
    },
  };
  for (const c of children) {
    if (c.nodeType === 1) c.parentElement = el;
  }
  return el;
}

const visibleAriaSpan = makeEl(
  "span",
  { attrs: { "aria-hidden": "true" } },
  [makeText("VP of Marketing")]
);
const srDupSpan = makeEl(
  "span",
  {
    className: "visually-hidden",
    rect: { width: 1, height: 1 },
    style: {
      position: "absolute",
      overflow: "hidden",
      display: "block",
      visibility: "visible",
      opacity: "1",
    },
  },
  [makeText("VP of Marketing")]
);
const connectBtn = makeEl("button", {}, [makeText("Connect")]);
const hiddenDiv = makeEl(
  "div",
  { style: { display: "none", visibility: "visible", opacity: "1" } },
  [makeText("Hidden Text")]
);
const contentsWrapper = makeEl(
  "div",
  {
    rect: { width: 0, height: 0 },
    style: { display: "contents", visibility: "visible", opacity: "1", overflowY: "visible" },
  },
  [makeEl("p", {}, [makeText("SDUI Display Contents Text")])]
);
contentsWrapper.children = contentsWrapper.childNodes.filter((c) => c.nodeType === 1);
const innerScroller = makeEl(
  "div",
  {
    style: { overflowY: "auto", display: "block", visibility: "visible", opacity: "1" },
    scrollHeight: 3200,
    clientHeight: 800,
    clientWidth: 1200,
  },
  []
);
const mainEl = makeEl("main", { rect: { width: 900, height: 700 } }, [
  visibleAriaSpan,
  srDupSpan,
  connectBtn,
  hiddenDiv,
  contentsWrapper,
]);
mainEl.children = mainEl.childNodes.filter((c) => c.nodeType === 1);
innerScroller.childNodes.push(mainEl);
mainEl.parentElement = innerScroller;

const sandbox = {
  window: {
    location: {
      href: "https://www.linkedin.com/in/test-user/",
      pathname: "/in/test-user/",
      search: "",
    },
    getComputedStyle: (el) => el.styleObj,
    innerHeight: 800,
    scrollY: 0,
  },
  document: {
    title: "Test User | LinkedIn",
    body: innerScroller,
    documentElement: makeEl("html", { scrollHeight: 800, clientHeight: 800 }),
    scrollingElement: makeEl("html", { scrollHeight: 800, clientHeight: 800 }),
    querySelector: (sel) => (sel === "main" ? mainEl : null),
    querySelectorAll: () => [innerScroller, mainEl],
  },
  URL,
};
sandbox.globalThis = sandbox;
vm.runInNewContext(code, sandbox);

// 1. Keeps visible aria-hidden="true" text & display:contents SDUI subtree, drops .visually-hidden duplicate, button, and display:none
const lines = Array.from(sandbox.__linkedinMcpSensor.extractCleanLines(mainEl, 20));
assert.deepEqual(lines, ["VP of Marketing", "SDUI Display Contents Text"]);

// 2. Detects inner overflow-y:auto scroll container instead of documentElement
const scroller = sandbox.__linkedinMcpSensor.findScrollContainer();
assert.equal(scroller, innerScroller);

// 3. Detects checkpoint challenge URL
sandbox.window.location.pathname = "/checkpoint/challenge/123";
const ch = sandbox.__linkedinMcpSensor.detectChallenge();
assert.equal(ch.detected, true);

// 4. Extracts company people cards in auto mode on /company/<slug>/people/
const statsHeading = makeEl("h2", {}, [makeText("30,345 associated members")]);
const statsSection = makeEl("section", {}, [statsHeading]);
statsSection.querySelectorAll = (sel) => (sel === "h1, h2" ? [statsHeading] : []);

const personAnchor = makeEl("a", { attrs: { href: "https://www.linkedin.com/in/elena-gomez?miniProfileUrn=123" } }, [
  makeText("Elena Gomez"),
]);
const personSection = makeEl("section", {}, [
  personAnchor,
  makeEl("div", {}, [makeText("VP of Marketing at Acme")]),
]);
personSection.querySelector = (sel) => (sel === "a[href*='/in/']" ? personAnchor : null);
personSection.querySelectorAll = (sel) => (sel === "a[href]" ? [personAnchor] : []);

const anonSection = makeEl("section", {}, [
  makeEl("div", {}, [makeText("LinkedIn Member")]),
  makeEl("div", {}, [makeText("Marketing Director")]),
]);

const peopleMain = makeEl("main", { rect: { width: 900, height: 700 } }, [statsSection, personSection, anonSection]);
peopleMain.querySelectorAll = (sel) => (sel === "section" ? [statsSection, personSection, anonSection] : []);
sandbox.window.location.href = "https://www.linkedin.com/company/acme/people/?keywords=marketing";
sandbox.window.location.pathname = "/company/acme/people/";
sandbox.document.querySelector = (sel) => (sel === "main" ? peopleMain : null);

const peopleSnap = sandbox.__linkedinMcpSensor.extractLinkedIn("auto", { max_results: 10 });
assert.equal(peopleSnap.mode, "people_search");
assert.equal(peopleSnap.associated_members, "30,345 associated members");
assert.equal(peopleSnap.results.length, 2);
assert.equal(peopleSnap.results[0].links[0].href, "https://www.linkedin.com/in/elena-gomez?miniProfileUrn=123");

// 5. Extracts post and visible comments in auto mode on /feed/update/urn:li:activity:...
const postCard = makeEl("div", { attrs: { "data-view-name": "feed-full-update" } }, [
  makeEl("p", {}, [makeText("Acme Corp")]),
  makeEl("p", {}, [makeText("1h")]),
  makeEl("p", {}, [makeText("Main post body about greenhouse automation.")]),
]);
const commenterAnchor = makeEl("a", { attrs: { href: "https://www.linkedin.com/in/maya-chen/" } }, [
  makeText("Maya Chen"),
]);
const commentArticle = makeEl("article", { attrs: { "data-id": "urn:li:comment:123" } }, [
  commenterAnchor,
  makeEl("p", {}, [makeText("20m")]),
  makeEl("p", {}, [makeText("Great telemetry results!")]),
]);
commentArticle.querySelectorAll = (sel) => (sel === "a[href]" ? [commenterAnchor] : []);

const postSection = makeEl("section", {}, [postCard, commentArticle]);
postSection.querySelectorAll = (sel) => {
  if (sel === "[data-id*='urn:li:comment:']") return [commentArticle];
  return [];
};
const sidebarMiniCard = makeEl("div", {}, [
  makeEl("a", { attrs: { href: "https://www.linkedin.com/in/self-user/" } }, [makeText("Self User")]),
  makeEl("p", {}, [makeText("Experience")]),
]);
const postMain = makeEl("main", { rect: { width: 900, height: 700 } }, [sidebarMiniCard, postSection]);
postMain.querySelectorAll = (sel) => {
  if (sel === "[data-view-name='feed-full-update']") return [postCard];
  if (sel === "[data-id*='urn:li:comment:']") return [commentArticle];
  return [];
};
sandbox.window.location.href = "https://www.linkedin.com/feed/update/urn:li:activity:7534267833531256832/";
sandbox.window.location.pathname = "/feed/update/urn:li:activity:7534267833531256832/";
sandbox.document.querySelector = (sel) => (sel === "main" ? postMain : null);

const commentsSnap = sandbox.__linkedinMcpSensor.extractLinkedIn("auto", { max_comments: 10 });
assert.equal(commentsSnap.mode, "post_comments");
assert.equal(commentsSnap.post.lines[0], "Acme Corp");
assert.equal(commentsSnap.comments.length, 1);
assert.equal(commentsSnap.comments[0].urn, "urn:li:comment:123");
assert.equal(commentsSnap.comments[0].links[0].href, "https://www.linkedin.com/in/maya-chen/");

console.log("content_sensor.js DOM denoising & inner-scroller tests PASSED");
