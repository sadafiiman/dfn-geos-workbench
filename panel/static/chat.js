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

  // ---- model picker: live search over the whole OpenRouter catalog ---------
  // Every [data-model-picker] wrapper gets a dropdown that filters the full
  // catalog as you type ("glm" lists every GLM model).  The catalog is cached
  // in localStorage so the field opens instantly, then refreshed in the
  // background.  Rows are built from DOM nodes only: model ids come from a
  // remote API and must never be injected as HTML.
  const CATALOG_KEY = "wb.chat.catalog";
  const CATALOG_TTL = 6 * 36e5;          // 6 hours

  function readCatalog() {
    try {
      const box = JSON.parse(localStorage.getItem(CATALOG_KEY) || "null");
      if (box && Array.isArray(box.models) && Date.now() - box.at < CATALOG_TTL)
        return box.models;
    } catch (e) { /* unavailable */ }
    return null;
  }

  function writeCatalog(models) {
    try {
      localStorage.setItem(CATALOG_KEY,
        JSON.stringify({at: Date.now(), models: models}));
    } catch (e) { /* private mode or quota */ }
  }

  function priceText(m) {
    if (m.free) return "free";
    if (m.input_per_million === null || m.input_per_million === undefined)
      return "";
    return "$" + Number(m.input_per_million).toFixed(2) + " / $"
      + Number(m.output_per_million).toFixed(2) + " per M";
  }

  // append `text`, wrapping case-insensitive matches of `query` in <span>
  function markMatches(node, text, query) {
    const q = (query || "").trim().toLowerCase();
    if (!q) { node.appendChild(document.createTextNode(text)); return; }
    const low = text.toLowerCase();
    let i = 0;
    for (;;) {
      const at = low.indexOf(q, i);
      if (at < 0) { node.appendChild(document.createTextNode(text.slice(i))); return; }
      if (at > i) node.appendChild(document.createTextNode(text.slice(i, at)));
      const hit = document.createElement("span");
      hit.className = "mp-hit";
      hit.textContent = text.slice(at, at + q.length);
      node.appendChild(hit);
      i = at + q.length;
    }
  }

  function filterCatalog(models, query) {
    const q = (query || "").trim().toLowerCase();
    if (!q) return models;
    if (q === "free") return models.filter((m) => m.free);
    return models.filter((m) =>
      (m.id || "").toLowerCase().indexOf(q) >= 0 ||
      (m.name || "").toLowerCase().indexOf(q) >= 0);
  }

  function ensurePicker(input) {
    if (input._mp) return input._mp;
    const wrap = input.closest("[data-model-picker]") || input.parentElement;
    input.removeAttribute("list");       // our dropdown replaces the datalist
    input.setAttribute("autocomplete", "off");
    const list = document.createElement("div");
    list.className = "mp-list";
    list.setAttribute("role", "listbox");
    wrap.appendChild(list);

    const st = {input: input, list: list, models: [], rows: [], active: -1,
                open: false, query: "", empty: "Loading the model catalog…"};
    input._mp = st;

    const close = () => {
      st.open = false;
      st.active = -1;
      list.classList.remove("open");
    };

    const select = (m) => {
      if (!m) return;
      input.value = m.id;
      close();
      input.dispatchEvent(new Event("change", {bubbles: true}));
      input.focus();
    };

    const paint = (header, rows) => {
      list.textContent = "";
      const head = document.createElement("div");
      head.className = "mp-head";
      head.textContent = header;
      list.appendChild(head);
      st.rows = [];
      rows.forEach((m) => {
        const row = document.createElement("div");
        row.className = "mp-row";
        row.setAttribute("role", "option");
        row._model = m;
        const id = document.createElement("span");
        id.className = "mp-id";
        markMatches(id, m.id || "", st.query);
        const nm = document.createElement("span");
        nm.className = "mp-name";
        if (m.name && m.name !== m.id) markMatches(nm, m.name, st.query);
        const price = document.createElement("span");
        price.className = "mp-price" + (m.free ? " mp-free" : "");
        price.textContent = priceText(m);
        row.appendChild(id);
        row.appendChild(nm);
        row.appendChild(price);
        row.addEventListener("mousedown", (ev) => {
          ev.preventDefault();
          select(m);
        });
        list.appendChild(row);
        st.rows.push(row);
      });
      st.active = -1;
      st.open = true;
      list.classList.add("open");
    };

    const render = () => {
      st.query = input.value || "";
      if (!st.models.length) { paint(st.empty, []); return; }
      const hits = filterCatalog(st.models, st.query);
      if (!hits.length) {
        list.textContent = "";
        const none = document.createElement("div");
        none.className = "mp-empty";
        none.textContent = "No model matches “" + st.query.trim() + "” ("
          + st.models.length + " in the catalog)";
        list.appendChild(none);
        st.rows = [];
        st.active = -1;
        st.open = true;
        list.classList.add("open");
        return;
      }
      const shown = hits.slice(0, 250);
      let header = hits.length + " of " + st.models.length + " models";
      if (st.query.trim()) header += " match “" + st.query.trim() + "”";
      if (hits.length > shown.length) header += " — showing the first " + shown.length;
      paint(header, shown);
    };
    st.render = render;

    input.addEventListener("focus", render);
    input.addEventListener("input", render);
    input.addEventListener("keydown", (ev) => {
      if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
        ev.preventDefault();
        if (!st.open) { render(); return; }
        if (!st.rows.length) return;
        if (st.active < 0)
          st.active = ev.key === "ArrowDown" ? 0 : st.rows.length - 1;
        else
          st.active = (st.active + (ev.key === "ArrowDown" ? 1 : -1)
                       + st.rows.length) % st.rows.length;
        st.rows.forEach((r, i) => r.classList.toggle("active", i === st.active));
        st.rows[st.active].scrollIntoView({block: "nearest"});
      } else if (ev.key === "Enter") {
        if (st.open && st.active >= 0) {
          ev.preventDefault();
          select(st.rows[st.active]._model);
        } else {
          close();                        // let the form submit normally
        }
      } else if (ev.key === "Escape" || ev.key === "Tab") {
        close();
      }
    });
    document.addEventListener("click", (ev) => {
      if (st.open && !wrap.contains(ev.target)) close();
    });
    return st;
  }

  function loadCatalog(done) {
    const cached = readCatalog();
    if (cached) done(cached, false);
    fetch("/api/chat/models", {cache: "no-store"})
      .then((r) => r.json())
      .then((d) => {
        const models = (d && d.models) || [];
        if (!models.length) {
          done([], !(d && d.key_set));
          return;
        }
        writeCatalog(models);
        done(models, false);
      })
      .catch(() => done([], false));
  }

  const pickerInputs = Array.prototype.slice.call(
    document.querySelectorAll("[data-model-picker] input"));
  if (pickerInputs.length) {
    pickerInputs.forEach(ensurePicker);
    loadCatalog((models, noKey) => {
      pickerInputs.forEach((input) => {
        const st = input._mp;
        if (models.length) {
          st.models = models;
          st.empty = "No models in the catalog";
        } else if (noKey) {
          st.empty = "Add an OpenRouter key in Settings to list the models";
        } else {
          st.empty = "Could not load the model catalog (offline?)";
        }
      });
    });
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
