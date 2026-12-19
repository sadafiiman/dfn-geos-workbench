/* AI assistant page: streaming chat against /chat/<id>/send (SSE) plus the
   shared credit badge.  Loaded on every page; each block guards on the
   elements it needs, so it is inert elsewhere. */
(function () {
  "use strict";

  // ---- credit badge (chat sidebar and Settings) ----------------------------
  const badge = document.getElementById("credit-badge");
  if (badge) {
    const money = (v) => "$" + Number(v).toFixed(2);
    fetch("/api/chat/credits", {cache: "no-store"})
      .then((r) => r.json())
      .then((d) => {
        if (!d.key_set) {
          badge.textContent = "AI: no OpenRouter key";
          badge.classList.add("warn");
          badge.title = "Add a key in Settings";
          return;
        }
        if (d.error) {
          badge.textContent = "credits: ?";
          badge.title = d.error;
          return;
        }
        const bits = [];
        if (d.unlimited) bits.push("unlimited");
        else if (d.remaining !== null && d.remaining !== undefined)
          bits.push(money(d.remaining) + " left");
        if (d.usage !== null && d.usage !== undefined)
          bits.push(money(d.usage) + " used");
        badge.textContent = "AI: " + (bits.join(" · ") || "ok");
        if (d.label) badge.title = "key: " + d.label;
      })
      .catch(() => { badge.textContent = "credits: ?"; });
  }

  // ---- OpenRouter model list for the Settings datalist ---------------------
  const datalist = document.getElementById("chat-models");
  if (datalist) {
    fetch("/api/chat/models", {cache: "no-store"})
      .then((r) => r.json())
      .then((d) => {
        (d.models || []).forEach((m) => {
          const o = document.createElement("option");
          o.value = m.id;
          o.label = m.free ? "free" : "";
          datalist.appendChild(o);
        });
      })
      .catch(() => {});
  }

  // ---- the chat page -------------------------------------------------------
  const log = document.getElementById("chat-log");
  const form = document.getElementById("chat-form");
  if (!log || !form) return;

  const text = document.getElementById("compose-text");
  const fileInput = document.getElementById("compose-files");
  const atts = document.getElementById("compose-atts");
  const sendBtn = document.getElementById("send-btn");
  const stopBtn = document.getElementById("stop-btn");
  const agentSel = document.getElementById("agent-select");
  const modelSel = document.getElementById("model-select");
  const chatId = log.dataset.chat;
  let busy = false;
  const files = [];

  const esc = (s) => {
    const d = document.createElement("div");
    d.textContent = s == null ? "" : String(s);
    return d.innerHTML;
  };

  function chips() {
    atts.innerHTML = "";
    if (!files.length) {
      atts.innerHTML =
        '<span class="muted tiny">Attach a deck, .mfront source, log or screenshot…</span>';
      return;
    }
    files.forEach((f, i) => {
      const el = document.createElement("span");
      el.className = "chip";
      el.textContent = f.name + "  ✕";
      el.title = "remove";
      el.addEventListener("click", () => { files.splice(i, 1); chips(); });
      atts.appendChild(el);
    });
  }
  chips();

  if (fileInput)
    fileInput.addEventListener("change", () => {
      for (const f of fileInput.files) files.push(f);
      fileInput.value = "";
      chips();
    });

  // ---- fill the model picker from the live catalog -------------------------
  // The page is rendered without touching the network (a cold cache shows just
  // the configured model); the browser upgrades the list here.
  if (modelSel) {
    fetch("/api/chat/models", {cache: "no-store"})
      .then((r) => r.json())
      .then((d) => {
        if (!d.models || !d.models.length) return;
        const current = modelSel.value;
        modelSel.textContent = "";
        const label = (m) => {
          if (m.free) return m.id + " — free";
          if (m.input_per_million === null || m.input_per_million === undefined)
            return m.id;
          return m.id + " — $" + Number(m.input_per_million).toFixed(2) + " in / "
            + "$" + Number(m.output_per_million).toFixed(2) + " out per M";
        };
        if (current && !d.models.some((m) => m.id === current)) {
          const o = document.createElement("option");
          o.value = current;
          o.textContent = current + " (not in catalog)";
          modelSel.appendChild(o);
        }
        d.models.forEach((m) => {
          const o = document.createElement("option");
          o.value = m.id;
          o.textContent = label(m);
          modelSel.appendChild(o);
        });
        modelSel.value = current;
      })
      .catch(() => { /* keep the server-rendered list */ });
  }

  function grow() {
    text.style.height = "auto";
    text.style.height = Math.min(text.scrollHeight, 200) + "px";
  }
  text.addEventListener("input", grow);
  text.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" && !ev.shiftKey) {
      ev.preventDefault();
      form.requestSubmit();
    }
  });

  function scrollDown(force) {
    const near = log.scrollHeight - log.scrollTop - log.clientHeight < 140;
    if (force || near) log.scrollTop = log.scrollHeight;
  }

  function addUserBubble(msg) {
    const div = document.createElement("div");
    div.className = "msg user";
    div.innerHTML =
      '<div class="bubble"><p>' + esc(msg).replace(/\n/g, "<br>") + "</p></div>";
    log.appendChild(div);
    scrollDown(true);
    return div;
  }

  function addAiBubble(meta) {
    const intro = document.querySelector(".chat-intro");
    if (intro) intro.remove();
    const div = document.createElement("div");
    div.className = "msg ai streaming";
    div.id = "msg-" + meta.assistant_id;
    div.dataset.mid = meta.assistant_id;
    div.innerHTML =
      '<div class="who"><span class="avatar">◆</span>' +
      esc(meta.agent_name || "Assistant") +
      (meta.model ? " · " + esc(meta.model) : "") +
      '</div><div class="bubble"><span class="cursor"></span></div>';
    log.appendChild(div);
    scrollDown(true);
    return div;
  }

  function appendDelta(bubble, chunk) {
    const cursor = bubble.querySelector(".cursor");
    if (cursor) cursor.insertAdjacentHTML("beforebegin", esc(chunk));
    else bubble.insertAdjacentHTML("beforeend", esc(chunk));
  }

  async function send() {
    if (busy) return;
    const message = text.value.trim();
    if (!message && !files.length) return;
    busy = true;
    sendBtn.disabled = true;
    stopBtn.hidden = false;

    const body = new FormData();
    body.append("message", message);
    body.append("agent", agentSel ? agentSel.value : (log.dataset.agent || ""));
    body.append("model", modelSel ? modelSel.value : (log.dataset.model || ""));
    files.forEach((f) => body.append("files", f, f.name));
    const sent = files.slice();
    files.length = 0;
    chips();
    text.value = "";
    grow();

    const userBubble = addUserBubble(message || "(files)");
    if (sent.length) {
      const box = document.createElement("div");
      box.className = "chips chips-user";
      sent.forEach((f) => {
        const c = document.createElement("span");
        c.className = "chip";
        c.textContent = f.name;
        box.appendChild(c);
      });
      userBubble.appendChild(box);
    }

    let ai = null;
    let answered = false;
    try {
      const res = await fetch("/chat/" + chatId + "/send", {method: "POST", body});
      if (!res.ok || !res.body) throw new Error("HTTP " + res.status);
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      for (;;) {
        const {value, done} = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, {stream: true});
        let cut;
        while ((cut = buffer.indexOf("\n\n")) >= 0) {
          const chunk = buffer.slice(0, cut);
          buffer = buffer.slice(cut + 2);
          let ev = "message";
          let data = "";
          chunk.split("\n").forEach((line) => {
            if (line.indexOf("event:") === 0) ev = line.slice(6).trim();
            else if (line.indexOf("data:") === 0) data += line.slice(5).trim();
          });
          if (!data) continue;
          let payload;
          try { payload = JSON.parse(data); } catch (e) { continue; }
          if (ev === "meta") ai = addAiBubble(payload);
          else if (ev === "delta" && ai) {
            answered = true;
            appendDelta(ai.querySelector(".bubble"), payload.text || "");
            scrollDown(false);
          } else if (ev === "done") {
            answered = true;
            if (ai && payload.html) ai.outerHTML = payload.html;
          } else if (ev === "error") {
            answered = true;
            if (ai && payload.html) ai.outerHTML = payload.html;
            else {
              const e = document.createElement("div");
              e.className = "msg ai error";
              e.innerHTML = '<div class="bubble">' + esc(payload.message) + "</div>";
              log.appendChild(e);
            }
          }
        }
      }
    } catch (err) {
      if (!answered) {
        const e = document.createElement("div");
        e.className = "msg ai error";
        e.innerHTML = '<div class="bubble">request failed: ' + esc(err.message) + "</div>";
        log.appendChild(e);
      }
    } finally {
      busy = false;
      sendBtn.disabled = false;
      stopBtn.hidden = true;
      if (ai) ai.classList.remove("streaming");
      scrollDown(true);
      text.focus();
    }
  }

  form.addEventListener("submit", (ev) => { ev.preventDefault(); send(); });
  if (stopBtn)
    stopBtn.addEventListener("click", () => {
      stopBtn.hidden = true;
      fetch("/chat/" + chatId + "/stop", {method: "POST"}).catch(() => {});
    });

  // A new chat starts with the mode/model the user is looking at.
  const newForm = document.querySelector("form.chat-new");
  if (newForm)
    newForm.addEventListener("submit", () => {
      const a = document.getElementById("new-agent");
      const m = document.getElementById("new-model");
      if (a && agentSel) a.value = agentSel.value;
      if (m && modelSel) m.value = modelSel.value;
    });

  text.focus();
  scrollDown(true);
})();
