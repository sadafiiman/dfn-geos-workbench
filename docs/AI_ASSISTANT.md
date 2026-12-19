# AI assistant (OpenRouter)

The panel ships a chat page — **Assistant** in the top navigation (`/chat`) —
that talks to any model on [OpenRouter](https://openrouter.ai). It is built for
one specific job: helping you build and wire **per-region constitutive models**
for this pipeline, while never being able to change the project itself.

```
Settings → AI assistant   paste an OpenRouter key, pick a default model
Assistant (nav)           chat; sessions, files and history are local
```

---

## 1. Set it up (2 minutes)

1. Create a key at **openrouter.ai → Keys** (`sk-or-v1-…`). A key with a small
   credit balance is enough; many models are free.
2. Panel → **Settings → AI assistant** → paste the key → **Save**.
   * The key is written to `config.json` next to `panel.db`, which this
     repository's `.gitignore` already excludes. It is never returned to the
     page (the field shows only a masked placeholder).
   * Leave the field blank and press Save to keep the stored key; tick
     *remove the stored key* to delete it.
3. The credit badge under the chat sidebar and on the Settings card shows the
   balance OpenRouter reports for that key (`GET /api/v1/key`).

Nothing else is required — the chat runs on the Python standard library, like
the rest of the panel. No network traffic leaves the machine except the
requests to `openrouter.ai`.

---

## 2. The two modes

Both modes share **one absolute rule**, and the rule is enforced by *design*,
not only by a prompt: `panel/chat.py` has **no code path that writes into the
project tree**. The engine can read a briefing and it can write files into the
conversation's own sandbox (`chats/<id>/`), and that is all it can do.

| Mode | Who | For |
|---|---|---|
| **Workbench Engineer** | Senior computational-mechanics **and** fullstack engineer, onboarded on this repository and its dependency chain (dfnWorks/dfnGen/LaGriT, the AVS/UCD→VTK converters, GEOS + its XML schema, MFront/TFEL + MGIS, Marmot, and the `dfn-works`/`dfn-materials`/`dfn-geos`/`dfn-geos-mat` images) | Building models: a **Hoek–Brown** behaviour for **MFront**, a **von-Mises-type ("V2")** model for **Marmot**, parameter mapping, compatibility, MTest verification, GEOS deck wiring, the panel workflow |
| **General assistant** | No role | Anything else — no project briefing is sent |

Before each Engineer answer the panel assembles a **read-only briefing** from
the machine itself: the detected material toolchain (MFront/MGIS/Marmot
versions), the models the registry *actually* offers (family by family), and
excerpts of `docs/MATERIAL_LIBRARIES.md` / `README.md`. The assistant is told to
treat it as ground truth, so it talks about the models you really have, not a
generic upstream list.

Custom assistants can be added in **Manage assistants** (`/agents`): a name plus
extra instructions, optionally keeping the strict no-source-changes briefing.

---

## 3. The no-source-code rule

> The user may not change the source code through the chat.

That is a hard product rule, and it is implemented in three places:

1. **No capability.** The engine has no tool, no upload target and no code path
   that writes into the repository, its configuration or its dependencies. An
   assistant asked to "just apply it" has nothing to apply it with.
2. **A stated rule.** The Engineer's system prompt says, first and loudly, that
   it may never modify the project, must say so, and must never pretend a file
   was changed when it was only offered for download.
3. **A sandbox.** Everything the assistant produces is written under
   `<home>/chats/<conversation>/agent/`, and every download route resolves
   through a guard that refuses paths outside that conversation.

The assistant's deliverable is therefore: an explanation, an exact manual
procedure, and **files you download and apply yourself**.

---

## 4. Files, both directions

**You → assistant.** Attach files with the 📎 button (a GEOS deck, a `.mfront`
source, logs, screenshots). Files are stored in the conversation's `uploads/`:

* text files (`.xml`, `.dat`, `.mfront`, `.py`, logs, …) are inlined into the
  message, newest turn first, within a character budget so a long conversation
  stays affordable;
* images are sent as image parts to multimodal models;
* anything else is announced by name and size.

**Assistant → you.** Any fenced code block that names a file becomes a
downloadable artifact:

````
```mfront filename=HoekBrown.mfront
@DSL mfront
@Behaviour HoekBrown;
```
````

…is saved to `chats/<id>/agent/HoekBrown.mfront`, shown as a chip with a
**⬇ download** link in the transcript, and listed on the conversation's
**Files** page. A `<!-- file: name -->` (or `# file: name`) line just above a
fence works too. No name, no artifact — a plain code block stays inline.

---

## 5. Models, credits, cost

* **Picking a model — the whole catalog, with live search.** The model field in
  the chat header (and in *Settings → AI assistant → Default model*) is a
  searchable picker over **every model OpenRouter offers**:

  * focus the field and the full catalog drops down, cheapest/free first, each
    row showing the model id, its display name, its price (`$in / $out per M`)
    or `free`;
  * type to filter **as you go** — `glm` lists every GLM model, `qwen` every
    Qwen, `claude` every Claude; matching looks at **both the id and the
    display name** and highlights the hit;
  * the header shows `N of M models` / *"no model matches …"* so it is always
    clear what is listed;
  * `↑`/`↓` to move, `Enter` to pick, `Esc` to close; `Enter` on a typed value
    keeps it (you may use an id that is not in the catalog yet);
  * the bare token `free` filters to free models.
  * `GET /api/chat/models?q=glm` is the same search over HTTP, and returns
    `count` / `matched` alongside the list.

  The catalog is cached in the browser for a few hours, so the field opens
  instantly; without JavaScript the field stays a plain text input (type the
  model id) with datalist suggestions.
* The choice is remembered per conversation and can be changed any time.
* Each answer footnote shows tokens in/out and the cost OpenRouter reported.
* The credit badge refreshes the key's balance (`/api/v1/key`). Without a key
  the page still works — the transcript is browsable and uploads/downloads
  function; only sending is refused, with a pointer to Settings, and the picker
  says it needs a key before it can list models.

---

## 6. History

Every conversation is a row set in `panel.db` (`chats`, `chat_messages`,
`chat_files`), so history survives restarts:

* the sidebar lists sessions by recency and marks the open one;
* the first message titles the conversation (rename it in the header);
* **delete** removes the conversation together with its sandbox folder;
* the transcript is rendered server-side, so history is readable with
  JavaScript disabled; JavaScript is only needed for a *live* answer.

---

## 7. Troubleshooting

| Symptom | What it means |
|---|---|
| *"No OpenRouter API key yet"* | Add one in Settings → AI assistant |
| *"the OpenRouter API key is missing or invalid"* | The key was rejected (401) — re-paste it |
| *"insufficient credits for this model"* | 402 — top up, or pick a `free` model |
| *"rate limit reached"* | 429 — wait, or switch model |
| *"cannot reach OpenRouter"* | No network / DNS from the machine running the panel |
| *credits badge shows `?`* | The key is set but `/api/v1/key` could not be read |

The engine, the prompt assembly and the artifact extraction live in
`panel/chat.py`; the page fragments in `panel/chat_ui.py`; the assets in
`panel/static/chat.{css,js}`; the tables in `panel/db.py`. Tests:
`tests/test_chat.py`, `tests/test_chat_ui.py`, `tests/test_webapp_chat.py`
(all offline — the OpenRouter client is faked).
