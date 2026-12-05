// The side dialogs: documents, memory, saved tasks.
const $ = (id) => document.getElementById(id);

function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
}

function button(label, action) {
  const b = el("button", "", label);
  b.type = "button";
  b.onclick = action;
  return b;
}

function toBase64(bytes) {
  let text = "";
  for (let i = 0; i < bytes.length; i += 8192) text += String.fromCharCode(...bytes.subarray(i, i + 8192));
  return btoa(text);
}

function money(usd) {
  return usd === null || usd === undefined ? "" : "$" + (usd < 1 ? usd.toFixed(4) : usd.toFixed(2));
}

export function usageLine(u) {
  const tokens = (u.input_tokens + u.output_tokens).toLocaleString() + " tokens";
  return u.usd === null ? tokens + ", no price entered" : tokens + ", " + money(u.usd);
}

export async function saveFile(api, path, name) {
  const res = await api("GET", path);
  const url = URL.createObjectURL(await res.blob());
  const a = el("a");
  a.href = url;
  a.download = name;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function setupPanels({ api, getJson, showError, runInNewChat, openChat, reload }) {
  function panel(name, load) {
    const note = $(name + "-error");
    const say = (text) => { note.textContent = text || ""; note.hidden = !text; };
    const refresh = () => load($(name + "-list"), act);
    // Runs an action, then shows the list again; a fault is shown inside the dialog.
    async function act(work) {
      try { say(""); await work(); await refresh(); } catch (e) { say(e.message); }
    }
    $("open-" + name).onclick = async () => {
      try { say(""); await refresh(); $(name).showModal(); } catch (e) { showError(e.message); }
    };
    return { act, say };
  }

  function fill(box, items, empty, row) {
    box.replaceChildren();
    if (!items.length) box.append(el("p", "muted", empty));
    for (const item of items) box.append(row(item));
  }

  panel("files", async (box, act) => {
    fill(box, await getJson("/api/files"), "Nothing replaced yet.", (f) => {
      const p = el("p", "entry");
      p.append(el("span", "", f.path + ", as it was before " + new Date(f.created_at * 1000).toLocaleString() + " (" + f.bytes.toLocaleString() + " bytes)"),
        button("Put back", () => act(() => api("POST", "/api/files/" + f.id + "/put-back", {}))));
      return p;
    });
  });

  const documents = panel("documents", async (box) => {
    fill(box, await getJson("/api/documents"), "No documents yet.", (d) => {
      const p = el("p", "entry");
      p.append(el("span", "", d.name), button("Close", () => act(() => api("POST", "/api/documents/" + d.id + "/close", {}))));
      return p;
    });
  });

  panel("closed", async (box, act) => {
    const chats = await getJson("/api/conversations/closed"), docs = await getJson("/api/documents/closed");
    box.replaceChildren(el("h3", "", "Chats"));
    if (!chats.length) box.append(el("p", "muted", "No closed chats."));
    for (const c of chats) {
      const p = el("p", "entry");
      p.append(el("span", "", c.title),
        button("Reopen", () => act(async () => { await api("POST", "/api/conversations/" + c.id + "/reopen", {}); await reload(); })));
      box.append(p);
    }
    box.append(el("h3", "", "Documents"));
    if (!docs.length) box.append(el("p", "muted", "No closed documents."));
    for (const d of docs) {
      const p = el("p", "entry");
      p.append(el("span", "", d.name), button("Reopen", () => act(() => api("POST", "/api/documents/" + d.id + "/reopen", {}))));
      box.append(p);
    }
  });
  $("document-files").addEventListener("change", () => documents.act(async () => {
    const problems = [];
    for (const file of $("document-files").files) {
      const bytes = new Uint8Array(await file.arrayBuffer());
      try { await api("POST", "/api/documents", { name: file.name, base64: toBase64(bytes) }); }
      catch (e) { problems.push(e.message); }
    }
    $("document-files").value = "";
    $("document-problems").textContent = problems.join(" ");
  }));

  const value = (f) => [f.value_text, f.value_number === null ? null : String(f.value_number), f.unit, f.basis].filter(Boolean).join(" ");
  const memory = panel("memory", async (box, act) => {
    const all = await getJson("/api/facts/history");
    const now = all.filter((f) => !f.replaced_by && !f.closed_at);
    const past = all.filter((f) => f.replaced_by || f.closed_at);
    fill(box, now, "Nothing saved yet.", (f) => {
      const p = el("p", "entry");
      p.append(el("span", "", f.entity + ", " + f.attribute + ": " + value(f)),
        button("Correct", () => {
          for (const [id, v] of [["entity", f.entity], ["attribute", f.attribute], ["text", f.value_text], ["number", f.value_number], ["unit", f.unit], ["basis", f.basis]])
            $("fact-" + id).value = v === null ? "" : v;
          $("fact-text").focus();
        }),
        button("Forget", () => act(() => api("POST", "/api/facts/" + f.id + "/forget", {}))));
      return p;
    });
    if (past.length) {
      const d = el("details", "muted");
      d.append(el("summary", "", "Earlier"));
      for (const f of past) d.append(el("p", "", f.entity + ", " + f.attribute + ": " + value(f) + (f.closed_at ? " (forgotten)" : " (replaced)")));
      box.append(d);
    }
  });

  $("fact-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const text = (id) => $(id).value.trim() || null;
    memory.act(async () => {
      await api("POST", "/api/facts", { entity: text("fact-entity"), attribute: text("fact-attribute"), value_text: text("fact-text"),
        value_number: $("fact-number").value === "" ? null : Number($("fact-number").value), unit: text("fact-unit"), basis: text("fact-basis") });
      $("fact-form").reset();
    });
  });

  const tasks = panel("tasks", async (box, act) => {
    fill(box, await getJson("/api/tasks"), "No saved tasks yet.", (t) => {
      const p = el("p", "entry");
      p.append(el("span", "", t.title),
        button("Run", () => { $("tasks").close(); runInNewChat(t.prompt); }),
        button("Remove", () => act(() => api("POST", "/api/tasks/" + t.id + "/close", {}))));
      return p;
    });
  });
  $("task-form").addEventListener("submit", (e) => {
    e.preventDefault();
    tasks.act(async () => {
      await api("POST", "/api/tasks", { title: $("task-title").value, prompt: $("task-prompt").value });
      $("task-form").reset();
    });
  });
  const skills = panel("skills", async (box, act) => {
    fill(box, await getJson("/api/skills"), "No skills yet.", (s) => {
      const p = el("p", "entry");
      p.append(el("span", "", s.name),
        button("Edit", () => { $("skill-name").value = s.name; $("skill-text").value = s.instructions; }),
        button("Remove", () => act(() => api("POST", "/api/skills/" + s.id + "/close", {}))));
      return p;
    });
  });
  $("skill-form").addEventListener("submit", (e) => {
    e.preventDefault();
    skills.act(async () => {
      await api("POST", "/api/skills", { name: $("skill-name").value, instructions: $("skill-text").value });
      $("skill-form").reset();
    });
  });

  const channels = panel("channels", async (box) => {
    const c = await getJson("/api/channels");
    const on = Object.entries(c.connected).filter(([, v]) => v).map(([k]) => (k === "slack" ? "Slack" : "Telegram"));
    fill(box, on, "Nothing connected.", (name) => el("p", "", name + ": connected"));
  });
  $("channel-form").addEventListener("submit", (e) => {
    e.preventDefault();
    channels.act(async () => {
      await api("PUT", "/api/channels", { channel: $("channel-kind").value, secret: $("channel-secret").value, chat_id: $("channel-chat").value });
      $("channel-form").reset();
    });
  });
  const goals = panel("goals", async (box, act) => {
    fill(box, await getJson("/api/goals"), "No goals yet.", (g) => {
      const p = el("p", "entry");
      p.append(el("span", "", g.title + " (" + g.status + ")"),
        button("Open", () => { $("goals").close(); openChat(g.conversation_id); }));
      if (g.status === "open") p.append(button("Close goal", () => act(() => api("POST", "/api/goals/" + g.id + "/close", {}))));
      return p;
    });
  });
  $("goal-form").addEventListener("submit", (e) => {
    e.preventDefault();
    goals.act(async () => {
      const g = await (await api("POST", "/api/goals", { title: $("goal-title").value, check_command: $("goal-check").value })).json();
      $("goal-form").reset();
      $("goals").close();
      openChat(g.conversation_id);
    });
  });

  panel("brief", async (box) => {
    const b = await getJson("/api/brief");
    box.replaceChildren();
    const section = (title, items, text, open) => {
      box.append(el("h3", "", title));
      if (!items.length) box.append(el("p", "muted", "None."));
      for (const i of items) {
        const p = el("p", "entry");
        p.append(el("span", "", text(i)));
        if (open) p.append(button("Open", () => { $("brief").close(); openChat(open(i)); }));
        box.append(p);
      }
    };
    section("Waiting for your yes", b.waiting, (w) => w.tool === "run_shell" ? w.arguments.command : Object.values(w.arguments).join(", "), (w) => w.conversation_id);
    section("Open goals", b.goals, (g) => g.title, (g) => g.conversation_id);
    section("Chats", b.chats, (c) => c.title, (c) => c.id);
    section("Remembered", b.facts, (f) => f.entity + ", " + f.attribute + ": " + value(f));
  });
  const costs = panel("costs", async (box) => {
    const u = await getJson("/api/usage");
    $("warn-usd").value = u.warning === null ? "" : u.warning;
    const rows = Object.entries(u.prices).map(([m, p]) => m + ": $" + p.input_per_million + " in, $" + p.output_per_million + " out, per million tokens");
    fill(box, rows, "No prices entered.", (r) => el("p", "", r));
    box.prepend(el("p", "", "All chats: " + usageLine(u.total)));
  });
  $("price-form").addEventListener("submit", (e) => {
    e.preventDefault();
    costs.act(async () => {
      const extra = (field) => (field.value === "" ? null : Number(field.value));
      await api("PUT", "/api/prices", { model: $("price-model").value, input: Number($("price-in").value), output: Number($("price-out").value),
        cache_write: extra($("price-cache-write")), cache_read: extra($("price-cache-read")) });
      $("price-form").reset();
    });
  });
  $("warn-form").addEventListener("submit", (e) => {
    e.preventDefault();
    costs.act(() => api("PUT", "/api/usage-warning", { usd: $("warn-usd").value === "" ? null : Number($("warn-usd").value) }));
  });
  $("backup").onclick = () => costs.act(() => saveFile(api, "/api/backup", "agentcoreo-backup.json"));
  return { panel, fill, el, button };
}
