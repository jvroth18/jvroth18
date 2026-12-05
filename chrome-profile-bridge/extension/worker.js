let port;
let reconnectTimer;

function connect() {
  if (port) return;
  const connection = chrome.runtime.connectNative("com.jvroth18.t3_chrome_bridge");
  port = connection;
  connection.onDisconnect.addListener(() => {
    if (chrome.runtime.lastError) console.warn(chrome.runtime.lastError.message);
    port = undefined;
    if (!reconnectTimer) {
      reconnectTimer = setTimeout(() => {
        reconnectTimer = undefined;
        connect();
      }, 2000);
    }
  });
  connection.onMessage.addListener(async request => {
    let response;
    try {
      response = {result: await dispatch(request)};
    } catch (error) {
      response = {error: error.message};
    }
    if (port === connection) connection.postMessage(response);
  });
}

chrome.alarms.onAlarm.addListener(({name}) => {
  if (name === "reconnect") connect();
});
function start() {
  chrome.alarms.create("reconnect", {periodInMinutes: 0.5});
  connect();
}

chrome.runtime.onInstalled.addListener(start);
chrome.runtime.onStartup.addListener(start);
start();

function sitePattern(value) {
  const url = new URL(value);
  if (!["http:", "https:"].includes(url.protocol) || url.username || url.password) {
    throw new Error("Use an HTTP or HTTPS URL without embedded credentials.");
  }
  return `${url.protocol}//${url.hostname}/*`;
}

async function requireSite(url) {
  if (!await chrome.permissions.contains({origins: [sitePattern(url)]})) {
    throw new Error("Grant access on this site using the T3 Chrome Bridge toolbar button.");
  }
}

async function dispatch({owner, command, args}) {
  if (command === "status") return "Connected through Chrome Native Messaging";
  if (!/^[a-zA-Z0-9:_-]{1,128}$/.test(owner)) throw new Error("Invalid thread ID.");
  const key = `tab:${owner}`;
  const {[key]: tabId} = await chrome.storage.session.get(key);

  if (command === "open") {
    if (tabId !== undefined) throw new Error("Close the thread's current tab first.");
    await requireSite(args[0]);
    const tab = await chrome.tabs.create({url: args[0], active: false});
    await chrome.storage.session.set({[key]: tab.id});
    return {id: tab.id};
  }
  if (command === "view" && tabId === undefined) {
    return {tab_focused: false};
  }
  if (tabId === undefined) throw new Error("Open a tab for this thread first.");
  if (command === "close") {
    await chrome.tabs.remove(tabId);
    await chrome.storage.session.remove(key);
    return "Closed";
  }
  const tab = await chrome.tabs.get(tabId);
  if (command === "view" || command === "signin") {
    const url = command === "signin" ? new URL(tab.url) : null;
    if (url) sitePattern(url.href);
    await chrome.tabs.update(tabId, {active: true});
    await chrome.windows.update(tab.windowId, {focused: true});
    return url ? {site: url.origin} : {tab_focused: true};
  }
  if (!["snapshot", "click", "type"].includes(command)) throw new Error("Unknown command.");
  await requireSite(tab.url);
  const [{result}] = await chrome.scripting.executeScript({
    target: {tabId},
    func: operatePage,
    args: [command, args],
  });
  if (result.error) throw new Error(result.error);
  return result;
}

chrome.tabs.onRemoved.addListener(async tabId => {
  const entries = Object.entries(await chrome.storage.session.get(null));
  await chrome.storage.session.remove(entries.filter(([, id]) => id === tabId).map(([key]) => key));
});

function operatePage(command, args) {
  const selector = 'a[href], button, input:not([type=hidden]), textarea, select, [contenteditable=true], [role=button]';
  if (command === "snapshot") {
    const visible = [...document.querySelectorAll(selector)].filter(element => element.getClientRects().length);
    globalThis.t3ChromeBridgeRefs = visible.slice(0, 100);
    return {
      title: document.title,
      url: location.href,
      text: document.body?.innerText.slice(0, 6000) ?? "",
      elements: globalThis.t3ChromeBridgeRefs.map((element, index) => ({
        ref: `@${index + 1}`,
        tag: element.localName,
        label: (element.getAttribute("aria-label") || element.innerText || element.placeholder || "").trim().slice(0, 150),
      })),
    };
  }
  const reference = args[0]?.match(/^@([1-9][0-9]*)$/);
  const element = reference && globalThis.t3ChromeBridgeRefs?.[Number(reference[1]) - 1];
  if (!element?.isConnected) return {error: "Run snapshot again and use a current @reference."};
  if (command === "click") {
    element.click();
    return "Clicked";
  }
  const prototype = element instanceof HTMLInputElement ? HTMLInputElement.prototype :
    element instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : null;
  if (!prototype || element.type === "file" || element.disabled || element.readOnly) {
    return {error: "Choose an editable text field."};
  }
  element.focus();
  Object.getOwnPropertyDescriptor(prototype, "value").set.call(element, args[1]);
  element.dispatchEvent(new Event("input", {bubbles: true}));
  element.dispatchEvent(new Event("change", {bubbles: true}));
  return "Typed";
}
