import { readSse } from "./sse.js";
import { visible, oneLine } from "./visible.js";
import { setupPanels, usageLine, saveFile } from "./panels.js";

// The start link carries the key after "#"; this tab keeps it and takes it out of the address bar.
if (location.hash.startsWith("#key=")) {
  sessionStorage.setItem("key", location.hash.slice(5));
  history.replaceState(null, "", "/");
}
const $ = (id) => document.getElementById(id);
const state = { current: null, streamingEl: null, running: false, looked: new Set() };

// Neutral names: a step may have been refused or failed; its result says what happened.
const TOOL_LABELS = {
  read_file: "File read", write_file: "File write", edit_file: "File change", find_text: "File search", web_search: "Web search", fetch_page: "Web page",
  run_shell: "Command", remember: "Memory save", recall: "Memory lookup", forget: "Memory forget",
  search_documents: "Document search", read_document: "Document read", use_skill: "Skill",
  save_skill: "Skill save", render_page: "Page in Chrome", send_message: "Message",
  delegate: "Helper", browser_open: "Browser page", browser_read: "Browser read", browser_click: "Browser click",
  browser_type: "Browser typing", browser_choose: "Browser list choice",
};
const ASK_LABELS = {
  browser_open: "AgentCoreo wants to open this page in its own browser", browser_click: "AgentCoreo wants to click this",
  browser_type: "AgentCoreo wants to type this", browser_choose: "AgentCoreo wants to choose this in a list",
  remember: "AgentCoreo wants to remember this, after reading text that is not yours",
  fetch_page: "AgentCoreo wants to open this link, which you did not type", write_file: "AgentCoreo wants to write this file", edit_file: "AgentCoreo wants to change this in a file", run_shell: "AgentCoreo wants to run this command", forget: "AgentCoreo wants to forget this fact",
  save_skill: "AgentCoreo wants to save this skill", render_page: "AgentCoreo wants to open this page in Chrome",
  send_message: "AgentCoreo wants to send this message" };

async function api(method, path, body) {
  const res = await fetch(path, {
    method,
    headers: {
      "X-AgentCoreo-Key": sessionStorage.getItem("key") || "",
      ...(body === undefined ? {} : { "Content-Type": "application/json" }),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }));
    throw new Error(err.error || res.statusText);
  }
  return res;
}
const getJson = async (path) => (await api("GET", path)).json();

function showError(message) {
  $("error").textContent = message || "";
  $("error").hidden = !message;
}

function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
}

function scrollDown() { $("messages").scrollTop = $("messages").scrollHeight; }

// conversations -----------------------------------------------------------
async function loadConversations() {
  const list = await getJson("/api/conversations");
  const nav = $("conversations");
  nav.replaceChildren();
  for (const c of list) {
    const a = el("a", c.id === state.current ? "active" : "", c.title);
    a.href = "#" + c.id;
    nav.append(a);
  }
  return list;
}

let searchTurn = 0;
async function searchChats() {
  const q = $("search").value.trim();
  const turn = ++searchTurn;
  if (!q) { await loadConversations(); return; }
  const hits = await getJson("/api/search?q=" + encodeURIComponent(q));
  if (turn !== searchTurn) return; // a newer search has started
  const nav = $("conversations");
  nav.replaceChildren();
  if (!hits.length) nav.append(el("p", "muted", "No chats match."));
  for (const h of hits) {
    const a = el("a", "", h.title);
    a.href = "#" + h.conversation_id;
    a.append(el("span", "muted", h.content));
    nav.append(a);
  }
}

async function openConversation(id) {
  state.current = id;
  state.streamingEl = null;
  showError("");
  const conv = await getJson("/api/conversations/" + id);
  $("chat-title").textContent = conv.title;
  $("export-chat").hidden = false;
  $("close-chat").hidden = false;
  $("open-rename").hidden = false;
  showUsage((await getJson("/api/usage")).chats[id]);
  const box = $("messages");
  box.replaceChildren();
  const toolNames = {};
  for (const m of conv.messages) {
    renderMessage(m, toolNames);
    for (const p of conv.problems) if (p.after_message_id === m.id) renderProblem(p);
  }
  for (const a of conv.approvals) renderApproval(a);
  setRunning(conv.running);
  await loadConversations();
  scrollDown();
}

function renderMessage(m, toolNames) {
  const box = $("messages");
  if (m.role === "user") {
    state.looked.clear();
    const node = el("div", "msg user", m.content);
    const actions = el("div", "actions");
    const edit = el("button", "link", "Edit and resend");
    edit.type = "button";
    edit.onclick = () => editAndResend(m);
    actions.append(edit);
    node.append(actions);
    box.append(node);
  } else if (m.role === "assistant") {
    if (m.content) {
      const node = el("div", "msg assistant", m.content);
      const actions = el("div", "actions");
      if (window.speechSynthesis) {
        const read = el("button", "link", "Read aloud");
        read.type = "button";
        read.onclick = () => readAloud(m.content);
        actions.append(read);
      }
      const fork = el("button", "link", "Fork from here");
      fork.type = "button";
      fork.onclick = () => forkAt(m);
      actions.append(fork);
      if (!m.tool_calls.length && state.looked.size) node.append(el("div", "muted", "Looked at: " + [...state.looked].map(oneLine).join(", ")));
      node.append(actions);
      box.append(node);
    }
    for (const c of m.tool_calls || []) toolNames[c.id] = c;
  } else if (m.role === "tool") {
    if (m.source) state.looked.add(m.source);
    const call = toolNames[m.tool_call_id] || { name: "tool", arguments: {} };
    const d = el("details", "tool");
    d.append(el("summary", "", TOOL_LABELS[call.name] || call.name));
    d.append(el("pre", "", describeArgs(call) + "\n\n" + m.content));
    box.append(d);
  }
}

if (window.speechSynthesis) speechSynthesis.getVoices(); // voices load in the background; ask early
// Only a voice that runs on this computer is used, so the text never leaves it.
function localVoice() {
  return speechSynthesis.getVoices().find((v) => v.localService && v.lang.startsWith(navigator.language.slice(0, 2)));
}
function readAloud(text) {
  if (speechSynthesis.speaking) { speechSynthesis.cancel(); return; }
  const voice = localVoice();
  if (!voice) { showError("There is no voice for your language on this computer."); return; }
  const speech = new SpeechSynthesisUtterance(text);
  speech.voice = voice;
  speechSynthesis.speak(speech);
}

function showUsage(u) {
  $("chat-usage").textContent = u ? usageLine(u) : "";
  $("chat-usage").classList.toggle("warn", Boolean(u && u.over_warning));
  if (u && u.over_warning) $("chat-usage").textContent += ". More than your warning amount of $" + u.warning + ".";
}

function renderProblem(p) {
  const box = el("div", "notice");
  if (p.partial) box.append(el("div", "msg", p.partial), el("div", "muted", "Unfinished answer."));
  box.append(el("div", "", p.message));
  if (p.explanation) box.append(el("div", "muted", p.explanation));
  if (p.kind === "declined") box.append(el("div", "muted", "To go on without this message, use Edit and resend on it."));
  $("messages").append(box);
  scrollDown();
}

function describeArgs(call) {
  const a = call.arguments || {};
  if (call.name === "run_shell") return "$ " + a.command + (a["may change"] ? "\nMay change: " + a["may change"] : "") +
    (a["may use the network"] ? "\nMay use the network: " + a["may use the network"] : "") +
    (a["may read"] ? "\nMay read: " + a["may read"] : "");
  if (call.name === "write_file") return oneLine(a.path) + (a.replaces ? "\nReplaces: " + a.replaces : "") + "\n\n" + a.content;
  if (call.name === "edit_file") return oneLine(a.path) + "\n\nRemove:\n" + a.old + "\n\nPut in its place:\n" + a.new;
  return Object.entries(a).map(([k, v]) => oneLine(k) + ": " + (k === "url" || k === "page" || k === "on" || k === "option" || k === "channel" || k === "name" ? oneLine(v) : v)).join("\n");
}

function renderApproval(a) {
  const card = el("div", "approval");
  card.dataset.id = a.id;
  card.append(el("strong", "", (a.helper ? "Asked by a helper. " : "") + (ASK_LABELS[a.tool] || "AgentCoreo wants to use " + a.tool)));
  card.append(el("pre", "", visible(describeArgs({ name: a.tool, arguments: a.arguments }))));
  const row = el("div", "row");
  const yes = el("button", "primary", "Yes, do it");
  const no = el("button", "", "No");
  yes.type = no.type = "button";
  const answer = async (approved) => {
    yes.disabled = no.disabled = true;
    try {
      await api("POST", "/api/approvals/" + a.id, { approved });
      row.replaceWith(el("span", "muted", approved ? "You said yes." : "You said no."));
    } catch (e) { showError(e.message); }
  };
  yes.onclick = () => answer(true);
  no.onclick = () => answer(false);
  row.append(yes, no);
  card.append(row);
  $("messages").append(card);
  scrollDown();
}

// sending -----------------------------------------------------------------
function setRunning(on) {
  state.running = on;
  $("send").hidden = on;
  $("stop").hidden = !on;
}

async function send(text) {
  if (!text.trim() || state.running) return;
  showError("");
  if (!state.current) {
    const c = await (await api("POST", "/api/conversations", {})).json();
    state.current = c.id;
    history.replaceState(null, "", "#" + c.id);
  }
  const id = state.current;
  const toolNames = {};
  setRunning(true);
  try {
    const res = await api("POST", "/api/conversations/" + id + "/messages", { text });
    await readSse(res, (kind, data) => {
      if (state.current !== id) return;
      if (kind === "text") {
        if (!state.streamingEl) {
          state.streamingEl = el("div", "msg assistant", "");
          $("messages").append(state.streamingEl);
        }
        state.streamingEl.textContent += data.text;
        scrollDown();
      } else if (kind === "message") {
        if (state.streamingEl) { state.streamingEl.remove(); state.streamingEl = null; }
        renderMessage(data, toolNames);
        scrollDown();
      } else if (kind === "approval") {
        renderApproval(data);
      } else if (kind === "error") {
        if (data.after_message_id) {
          if (state.streamingEl) { state.streamingEl.remove(); state.streamingEl = null; }
          renderProblem(data);
        } else showError(data.message);
      } else if (kind === "notice") {
        renderProblem(data);
      } else if (kind === "usage") {
        if (state.current === id) showUsage(data);
      } else if (kind === "goal") {
        $("messages").append(el("div", "muted", data.status === "passed" ? "Goal reached: the check passed." : "Goal still open. Send a message to continue."));
      } else if (kind === "stopped") {
        for (const row of document.querySelectorAll(".approval .row")) row.replaceWith(el("span", "muted", "Stopped. It did not run."));
        $("messages").append(el("div", "muted", "Stopped."));
      }
    });
  } catch (e) {
    showError(e.message);
  } finally {
    if (state.current === id) { state.streamingEl = null; setRunning(false); }
    const list = await loadConversations();
    const conv = list.find((c) => c.id === id);
    if (conv && state.current === id) $("chat-title").textContent = conv.title;
  }
}

async function forkAt(m) {
  const c = await (await api("POST", "/api/conversations/" + state.current + "/fork", { message_id: m.id, include_message: true })).json();
  location.hash = c.id;
}

async function editAndResend(m) {
  const text = prompt("Edit your message. It is sent in a copy of this chat; the original stays as it is.", m.content);
  if (text === null || !text.trim()) return;
  const c = await (await api("POST", "/api/conversations/" + state.current + "/fork", { message_id: m.id, include_message: false })).json();
  location.hash = c.id;
  await openConversation(c.id);
  await send(text);
}

// settings and memory -------------------------------------------------------
async function loadSettings() {
  const s = await getJson("/api/settings");
  $("s-provider").value = s.settings.provider;
  $("s-model").value = s.settings.model;
  $("s-base").value = s.settings.base_url;
  $("s-key").value = "";
  const saved = Object.entries(s.keys_saved).filter(([, v]) => v).map(([k]) => k);
  $("s-key-state").textContent = saved.length ? "Keys saved for: " + saved.join(", ") : "No keys saved.";
  $("s-workspace").textContent = "Workspace folder: " + s.workspace;
  $("s-confined").checked = s.settings.commands_confined;
  $("s-confined").disabled = !s.sandbox;
  $("s-offline").checked = s.settings.commands_offline;
  $("s-offline").disabled = !s.sandbox;
  $("s-private").checked = s.settings.commands_private;
  $("s-private").disabled = !s.sandbox;
  $("s-sandbox").textContent = s.sandbox ? "" : "This computer cannot limit commands, so approved commands have your full rights and the network.";
  $("model-label").textContent = s.settings.provider === "fake" ? "test mode" : s.settings.provider + " " + s.settings.model;
}

async function saveSettings() {
  const body = { commands_confined: $("s-confined").checked, commands_offline: $("s-offline").checked, commands_private: $("s-private").checked, provider: $("s-provider").value, model: $("s-model").value.trim(), base_url: $("s-base").value.trim() };
  if ($("s-key").value) body.api_key = $("s-key").value;
  try { await api("PUT", "/api/settings", body); await loadSettings(); }
  catch (e) { showError(e.message); }
}

$("search").addEventListener("input", () => searchChats().catch((e) => showError(e.message)));

// wiring --------------------------------------------------------------------
$("composer").addEventListener("submit", (e) => {
  e.preventDefault();
  const text = $("input").value;
  $("input").value = "";
  send(text);
});
$("input").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("composer").requestSubmit(); }
});
$("stop").onclick = () => state.current && api("POST", "/api/conversations/" + state.current + "/stop", {});
function newChat() {
  state.current = null;
  state.streamingEl = null;
  setRunning(false);
  showError("");
  history.replaceState(null, "", "#");
  $("messages").replaceChildren();
  $("chat-title").textContent = "New chat";
  $("export-chat").hidden = true;
  $("close-chat").hidden = true;
  $("open-rename").hidden = true;
  showUsage(null);
  loadConversations();
  $("input").focus();
}
$("new-chat").onclick = newChat;
$("open-rename").onclick = () => { $("rename-title").value = $("chat-title").textContent; $("rename").showModal(); };
$("rename-form").addEventListener("submit", async (e) => {
  if (!e.submitter || e.submitter.value !== "save") return;
  try {
    await api("PATCH", "/api/conversations/" + state.current, { title: $("rename-title").value });
    $("chat-title").textContent = $("rename-title").value.trim();
    await loadConversations();
  } catch (err) { showError(err.message); }
});
$("close-chat").onclick = async () => {
  try { await api("POST", "/api/conversations/" + state.current + "/close", {}); newChat(); } catch (e) { showError(e.message); }
};
$("export-chat").onclick = () => state.current && saveFile(api, "/api/conversations/" + state.current + "/export",
  ($("chat-title").textContent || "chat").replace(/[^\p{L}\p{N} _-]/gu, "").trim().slice(0, 60) + ".md").catch((e) => showError(e.message));
setupPanels({ api, getJson, showError, reload: loadConversations, openChat: (id) => { location.hash = id; }, runInNewChat: (text) => { newChat(); return send(text); } });
$("open-settings").onclick = async () => { await loadSettings(); $("settings").showModal(); };
$("settings-form").addEventListener("submit", (e) => { if (e.submitter && e.submitter.value === "save") saveSettings(); });
window.addEventListener("hashchange", () => {
  const id = location.hash.slice(1);
  if (id && id !== state.current) openConversation(id).catch((e) => showError(e.message));
});

(async () => {
  try {
    await loadSettings();
    await loadConversations();
    const id = location.hash.slice(1);
    if (id) await openConversation(id);
  } catch (e) { showError(e.message); }
})();
