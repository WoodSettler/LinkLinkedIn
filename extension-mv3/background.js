// MV3 Service Worker: Read-only bridge between Local Native Host and logged-in LinkedIn tabs.
// Zero chrome.debugger usage, zero main-world script injection, zero write/click actions.

const NATIVE_HOST_NAME = "com.local.lead_scout_host";
const LINKEDIN_PATTERNS = ["https://www.linkedin.com/*"];

let nativePort = null;
let lastKnownTabId = null;
let keepaliveTimer = null;

function startKeepalive() {
  if (keepaliveTimer) clearInterval(keepaliveTimer);
  keepaliveTimer = setInterval(() => {
    if (nativePort) {
      try {
        nativePort.postMessage({ type: "PING", timestamp_ms: Date.now() });
      } catch {
        nativePort = null;
      }
    } else {
      ensureNativePort();
    }
  }, 20000);
}

function ensureNativePort() {
  if (nativePort) return nativePort;
  try {
    const port = chrome.runtime.connectNative(NATIVE_HOST_NAME);
    nativePort = port;
    port.onMessage.addListener(handleHostCommand);
    port.onDisconnect.addListener(() => {
      nativePort = null;
    });
    startKeepalive();
  } catch (err) {
    console.warn("[LinkedInMCPSW] Native host unavailable:", err);
    nativePort = null;
  }
  return nativePort;
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function isAllowedLinkedInUrl(rawUrl) {
  try {
    const u = new URL(String(rawUrl || ""));
    return u.protocol === "https:" && (u.hostname === "www.linkedin.com" || u.hostname === "linkedin.com");
  } catch {
    return false;
  }
}

async function resolveLinkedInTabId(explicitTabId = null) {
  if (typeof explicitTabId === "number") {
    try {
      const t = await chrome.tabs.get(explicitTabId);
      if (t && isAllowedLinkedInUrl(t.url)) return t.id;
    } catch {
      // Fall through to query
    }
  }
  const matched = await chrome.tabs.query({ url: LINKEDIN_PATTERNS });
  if (Array.isArray(matched) && matched.length > 0) {
    const activeMatch = matched.find((t) => t.active) || matched[0];
    if (typeof activeMatch.id === "number") {
      lastKnownTabId = activeMatch.id;
      return activeMatch.id;
    }
  }
  return null;
}

function waitForTabComplete(tabId, timeoutMs = 15000) {
  return new Promise((resolve) => {
    let settled = false;
    const finish = (tabObj) => {
      if (settled) return;
      settled = true;
      chrome.tabs.onUpdated.removeListener(onUpdated);
      clearTimeout(timer);
      resolve(tabObj || null);
    };
    const onUpdated = (updatedId, changeInfo, tab) => {
      if (updatedId === tabId && changeInfo.status === "complete") {
        finish(tab);
      }
    };
    const timer = setTimeout(() => {
      chrome.tabs.get(tabId, (t) => finish(t));
    }, timeoutMs);
    chrome.tabs.onUpdated.addListener(onUpdated);
  });
}

function replyHost(reqId, ok, dataOrErr) {
  const p = ensureNativePort();
  if (!p) return;
  if (ok) {
    p.postMessage({ type: "SENSOR_RESPONSE", request_id: reqId, ok: true, data: dataOrErr });
  } else {
    p.postMessage({ type: "SENSOR_RESPONSE", request_id: reqId, ok: false, error: String(dataOrErr) });
  }
}

function sendTabMessageAsync(tabId, msg) {
  return new Promise((resolve) => {
    chrome.tabs.sendMessage(tabId, msg, (resp) => {
      if (chrome.runtime.lastError) {
        resolve({ _sendError: chrome.runtime.lastError.message || "TAB_SEND_FAILED" });
        return;
      }
      resolve({ _resp: resp });
    });
  });
}

async function handleHostCommand(msg) {
  if (!msg || typeof msg !== "object") return;
  const reqId = msg.request_id || null;
  if (!reqId) return;

  try {
    if (msg.type === "FIND_TAB") {
      const tabId = await resolveLinkedInTabId(msg.tab_id ?? null);
      if (tabId === null) {
        replyHost(reqId, false, "NO_LINKEDIN_TAB_OPEN");
        return;
      }
      const tab = await chrome.tabs.get(tabId);
      replyHost(reqId, true, { tab_id: tab.id, url: tab.url || "", title: tab.title || "" });
      return;
    }

    if (msg.type === "NAVIGATE_TAB") {
      if (!isAllowedLinkedInUrl(msg.url)) {
        replyHost(reqId, false, `DISALLOWED_URL:${msg.url}`);
        return;
      }
      const tabId = await resolveLinkedInTabId(msg.tab_id ?? null);
      if (tabId === null) {
        replyHost(reqId, false, "NO_LINKEDIN_TAB_OPEN");
        return;
      }
      await chrome.tabs.update(tabId, { url: msg.url });
      const doneTab = await waitForTabComplete(tabId, Number(msg.timeout_ms || 15000));
      await sleep(Number(msg.settle_ms || 1400));
      replyHost(reqId, true, {
        tab_id: tabId,
        url: doneTab && doneTab.url ? doneTab.url : msg.url,
        title: doneTab && doneTab.title ? doneTab.title : ""
      });
      return;
    }

    if (msg.type === "EXTRACT_LINKEDIN" || msg.type === "SCROLL_CONTAINER") {
      const tabId = await resolveLinkedInTabId(msg.tab_id ?? null);
      if (tabId === null) {
        replyHost(reqId, false, "NO_LINKEDIN_TAB_OPEN");
        return;
      }
      let attempt = await sendTabMessageAsync(tabId, msg);
      if (attempt._sendError && /Receiving end does not exist/i.test(attempt._sendError)) {
        await chrome.tabs.reload(tabId);
        await waitForTabComplete(tabId, 15000);
        await sleep(1400);
        attempt = await sendTabMessageAsync(tabId, msg);
      }
      if (attempt._sendError) {
        replyHost(reqId, false, attempt._sendError);
        return;
      }
      replyHost(reqId, true, attempt._resp);
      return;
    }

    replyHost(reqId, false, `UNSUPPORTED_CMD:${msg.type}`);
  } catch (err) {
    replyHost(reqId, false, err && err.message ? err.message : String(err));
  }
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (sender && sender.tab && typeof sender.tab.id === "number") {
    lastKnownTabId = sender.tab.id;
  }
  if (message && message.type === "SENSOR_READY") {
    ensureNativePort();
    sendResponse({ ok: true });
    return false;
  }
  sendResponse({ ok: true });
  return false;
});

if (chrome.runtime.onStartup) {
  chrome.runtime.onStartup.addListener(() => ensureNativePort());
}
if (chrome.runtime.onInstalled) {
  chrome.runtime.onInstalled.addListener(() => ensureNativePort());
}

ensureNativePort();
