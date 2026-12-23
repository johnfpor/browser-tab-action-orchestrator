async function extractActiveTabExcerpt(tabId) {
  try {
    const results = await chrome.scripting.executeScript({
      target: { tabId },
      func: () => {
        const selection = window.getSelection()?.toString()?.trim();
        if (selection) return selection.slice(0, 800);
        const metaDesc = document.querySelector('meta[name="description"]')?.content || "";
        const bodyText = (document.body?.innerText || "").replace(/\s+/g, " ").trim().slice(0, 600);
        return [metaDesc, bodyText].filter(Boolean).join(" — ").slice(0, 800);
      }
    });
    return results?.[0]?.result || "";
  } catch {
    return "";
  }
}

document.getElementById("export-btn").addEventListener("click", async () => {
  const statusEl = document.getElementById("status");
  statusEl.textContent = "Capturing active window tabs...";

  const tabs = await chrome.tabs.query({ currentWindow: true });
  const nowIso = new Date().toISOString();
  const sessionId = `session-${nowIso.slice(0, 10)}`;

  const capturedTabs = [];
  for (const tab of tabs) {
    if (!tab.url || tab.url.startsWith("chrome://")) continue;
    const excerpt = tab.active && tab.id ? await extractActiveTabExcerpt(tab.id) : "";
    capturedTabs.push({
      tab_id: `tab-${tab.id}`,
      window_id: tab.windowId,
      url: tab.url,
      title: tab.title || tab.url,
      dom_excerpt: excerpt,
      is_pinned: Boolean(tab.pinned),
      captured_at: nowIso
    });
  }

  const payload = {
    session_id: sessionId,
    browser: "chrome",
    captured_at: nowIso,
    tabs: capturedTabs
  };

  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
  const objectUrl = URL.createObjectURL(blob);
  await chrome.downloads.download({
    url: objectUrl,
    filename: `${sessionId}-tabs.json`,
    saveAs: false
  });

  statusEl.textContent = `Exported ${capturedTabs.length} tabs to ${sessionId}-tabs.json`;
});
