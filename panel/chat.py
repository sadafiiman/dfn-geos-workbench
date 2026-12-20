"""AI chat engine: OpenRouter assistants for the dfn-GEOS Workbench panel.

Two things make this module different from a plain OpenRouter wrapper:

* **The assistants are read-only.**  There is no tool, no upload path and no
  code path in this module that writes into the project tree.  The engine can
  only read project documentation (for the onboarding brief) and write into the
  per-conversation sandbox ``<home>/chats/<id>/`` — the working tree is never a
  target.  The Workbench-Engineer assistant is instructed never to claim
  otherwise, and its deliverables are explanations, step-by-step instructions
  and *downloadable* file artifacts the user applies by hand.

* **File hand-off both ways.**  The user can attach files to a message
  (``uploads/``) and the assistant can hand files back: any fenced code block
  that carries a filename (````` ```mfront filename=HoekBrown.mfront`````,
  or a plain ````` ```HoekBrown.mfront`````) is saved to the conversation's
  ``agent/`` folder, listed in the transcript and offered as a download.

Only the Python standard library is used, like the rest of the panel.
"""

from __future__ import annotations

import base64
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

# --------------------------------------------------------------------- wire --
OPENROUTER_BASE = "https://openrouter.ai/api/v1"
APP_TITLE = "dfn-GEOS Workbench"
APP_URL = "https://github.com/sadafiiman/dfn-geos-workbench"
# Sensible default; every conversation can pick another model in the chat UI.
DEFAULT_MODEL = "openai/gpt-4o-mini"

# How much history / context we send.  These are cost guards, not hard facts
# about any model: they keep a long conversation affordable on a small key.
MAX_CONTEXT_MESSAGES = 32
MAX_CONTEXT_CHARS = 60000        # budget for replayed attachment text
TEXT_ATTACH_MAX = 40000          # bytes inlined from one text attachment
OLD_ATTACH_MAX = 8000            # bytes inlined from attachments in old turns
IMAGE_ATTACH_MAX = 4_000_000     # bytes; images above this go as a note only
ARTIFACT_MAX_BYTES = 2_000_000   # largest file the assistant may hand back
ARTIFACT_MAX_COUNT = 20          # most files written from one answer
_READ_TIMEOUT = 300.0            # seconds between stream chunks
_META_TIMEOUT = 20.0             # models/key lookups: never hang a page render

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
TEXT_EXTS = {
    ".txt", ".md", ".markdown", ".rst", ".log", ".csv", ".tsv", ".json",
    ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".dat", ".inp",
    ".uge", ".exo", ".xml", ".xsd", ".h", ".hpp", ".hh", ".c", ".cc", ".cpp",
    ".cxx", ".py", ".mfront", ".mtest", ".sh", ".bash", ".ps1", ".cmd",
    ".bat", ".m", ".f90", ".f", ".tex", ".vtu", ".vtp", ".vtm", ".pvd",
}
_LANG_BY_EXT = {
    ".py": "python", ".mfront": "mfront", ".mtest": "mtest", ".xml": "xml",
    ".json": "json", ".yaml": "yaml", ".yml": "yaml", ".sh": "bash",
    ".ps1": "powershell", ".cmd": "bat", ".bat": "bat", ".cpp": "cpp",
    ".cc": "cpp", ".cxx": "cpp", ".h": "cpp", ".hpp": "cpp", ".c": "c",
    ".f90": "fortran", ".f": "fortran", ".md": "markdown", ".csv": "csv",
    ".dat": "text", ".ini": "ini", ".toml": "toml", ".tex": "latex",
}


class ChatError(Exception):
    """A user-facing failure (bad key, out of credits, no network, ...)."""


class Cancelled(Exception):
    """The user stopped this generation."""


# ---------------------------------------------------------------- file names --
_UNSAFE = re.compile(r"[^A-Za-z0-9._+\-]")
# Names NTFS reserves for devices: a file called CON/nul/com1/... cannot be
# created on Windows (and "foo." / "foo " lose their trailing character).
_WIN_RESERVED = {"CON", "PRN", "AUX", "NUL",
                 *(f"COM{i}" for i in range(1, 10)),
                 *(f"LPT{i}" for i in range(1, 10))}


def sanitize_name(name: str) -> str:
    """Reduce a proposed file name to a safe basename (or '').

    Safe on both platforms: path components and shell-hostile characters are
    dropped, the Windows reserved device names are defused with a leading ``_``
    and trailing dots/spaces (which NTFS silently strips) are removed.
    """
    name = (name or "").replace("\\", "/").split("/")[-1].strip().strip('"\'`')
    name = _UNSAFE.sub("_", name).lstrip(".").rstrip(". ")
    if name.rsplit(".", 1)[0].upper() in _WIN_RESERVED:
        name = "_" + name
    if len(name) > 96:
        stem, dot, ext = name.rpartition(".")
        name = (stem[: 96 - len(ext) - 1] + dot + ext) if dot else name[:96]
    return name


def looks_like_filename(token: str) -> bool:
    """True for a plausible single file name such as ``HoekBrown.mfront``."""
    return bool(re.fullmatch(r"[A-Za-z0-9_+\-]{1,64}\.[A-Za-z0-9]{1,12}",
                             token or ""))


def _name_from_info(info: str) -> str:
    """File name carried by a fenced-block info string, if any.

    ``filename=foo.mfront``, ``filename="foo.mfront"`` and a bare
    ``foo.mfront`` info string all yield ``foo.mfront``; ``python`` yields ''.
    """
    info = (info or "").strip()
    if not info:
        return ""
    m = re.search(r'filename\s*[=:]\s*["\']?([^\s"\']+)', info, re.I)
    if m:
        return sanitize_name(m.group(1))
    for token in info.split():
        token = token.strip("\"'`,;")
        if looks_like_filename(token):
            return sanitize_name(token)
    return ""


_MARKER_RE = re.compile(
    r"<!--\s*file\s*:\s*([^\s>]+)\s*-->|^\s*(?:#|//|--)\s*file\s*:\s*([^\s]+)",
    re.I)


def extract_artifacts(text: str) -> list[dict]:
    """Fenced code blocks that name a file -> ``[{name, content}, ...]``.

    The name comes from the info string (``filename=`` or a bare file name) or
    from a ``<!-- file: name -->`` / ``# file: name`` marker on the line just
    above the fence.  At most :data:`ARTIFACT_MAX_COUNT` files, each at most
    :data:`ARTIFACT_MAX_BYTES`, are returned.
    """
    out: list[dict] = []
    name = ""
    pending = ""
    lines = (text or "").splitlines()
    buffering = False
    buf: list[str] = []
    for raw in lines:
        stripped = raw.strip()
        if not buffering:
            if stripped.startswith("```"):
                info = stripped[3:].strip()
                chosen = _name_from_info(info) or pending
                pending = ""          # a marker is consumed by the next fence
                if chosen:
                    name, buffering, buf = chosen, True, []
                else:
                    name = ""
            elif stripped:
                m = _MARKER_RE.search(stripped)
                pending = sanitize_name(m.group(1) or m.group(2)) if m else ""
            continue
        if stripped.startswith("```"):
            content = "\n".join(buf)
            if name and len(content.encode("utf-8", "replace")) <= ARTIFACT_MAX_BYTES:
                out.append({"name": name, "content": content})
                if len(out) >= ARTIFACT_MAX_COUNT:
                    return out
            buffering, buf, name = False, [], ""
            continue
        buf.append(raw)
    return out


# ------------------------------------------------------------- OpenRouter API --
_models_cache: dict[str, tuple[float, list]] = {}
_MODELS_TTL = 1800.0


def _money(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _per_million(pricing: dict, key: str) -> float | None:
    v = _money((pricing or {}).get(key))
    return None if v is None else v * 1_000_000


def cached_models(base: str = OPENROUTER_BASE) -> list[dict]:
    """The catalog already held in memory, or ``[]`` — never touches the net.

    A page render must not stall on OpenRouter; the browser fills the model
    picker from ``/api/chat/models`` when the cache is cold.
    """
    hit = _models_cache.get((base or OPENROUTER_BASE).rstrip("/"))
    return list(hit[1]) if hit else []


def filter_models(models: list[dict], query: str) -> list[dict]:
    """Case-insensitive live search over the catalog.

    Matches a model's id *or* its display name, so ``glm`` finds
    ``z-ai/glm-4.6`` and *"Z.AI: GLM 4.6"* alike; the bare token ``free``
    selects the free models.  This mirrors ``filterCatalog`` in
    ``panel/static/chat.js`` — the browser does the same filtering locally so
    typing is instant — and it backs ``GET /api/chat/models?q=``.
    """
    models = list(models or [])
    q = (query or "").strip().lower()
    if not q:
        return models
    if q == "free":
        return [m for m in models if m.get("free")]
    return [m for m in models
            if q in str(m.get("id", "")).lower()
            or q in str(m.get("name", "")).lower()]


def _http_message(exc: urllib.error.HTTPError) -> str:
    """Turn an OpenRouter HTTP error into a sentence a user can act on."""
    detail = ""
    try:
        payload = json.loads(exc.read().decode("utf-8", "replace"))
        err = payload.get("error") if isinstance(payload, dict) else None
        if isinstance(err, dict):
            detail = err.get("message") or ""
        elif isinstance(err, str):
            detail = err
        detail = detail or (payload.get("message") if isinstance(payload, dict) else "")
    except Exception:  # noqa: BLE001 -- the body is best-effort
        detail = ""
    hints = {
        401: "the OpenRouter API key is missing or invalid - add a valid key "
             "in Settings",
        402: "OpenRouter reports insufficient credits for this model - add "
             "credits or pick a cheaper/free model",
        403: "OpenRouter refused the request (check the model's terms)",
        404: "that model id does not exist on OpenRouter",
        429: "rate limit reached - wait a moment or use another model",
        502: "OpenRouter upstream error - try again",
        503: "OpenRouter is briefly unavailable - try again",
    }
    hint = hints.get(exc.code, f"OpenRouter returned HTTP {exc.code}")
    return f"{hint}." + (f" ({detail})" if detail else "")


class OpenRouter:
    """Thin, dependency-free OpenRouter client (models, credits, chat)."""

    def __init__(self, api_key: str, base: str = OPENROUTER_BASE,
                 timeout: float = _READ_TIMEOUT,
                 meta_timeout: float = _META_TIMEOUT):
        self.api_key = (api_key or "").strip()
        self.base = (base or OPENROUTER_BASE).rstrip("/")
        self.timeout = timeout
        self.meta_timeout = meta_timeout

    # -- plumbing ----------------------------------------------------------
    def headers(self, accept: str = "application/json") -> dict:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": accept,
            "HTTP-Referer": APP_URL,
            "X-Title": APP_TITLE,
        }

    def _get_json(self, path: str) -> dict:
        if not self.api_key:
            raise ChatError("no OpenRouter API key - add one in Settings.")
        req = urllib.request.Request(self.base + path, headers=self.headers())
        try:
            with urllib.request.urlopen(req, timeout=self.meta_timeout) as resp:
                return json.loads(resp.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as exc:
            raise ChatError(_http_message(exc)) from exc
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise ChatError(f"cannot reach OpenRouter: {exc}") from exc

    # -- read-only metadata ------------------------------------------------
    def models(self, ttl: float = _MODELS_TTL) -> list[dict]:
        """The OpenRouter model catalog, trimmed and sorted by id (cached)."""
        key = self.base
        now = time.monotonic()
        hit = _models_cache.get(key)
        if hit and now - hit[0] < ttl:
            return hit[1]
        data = self._get_json("/models").get("data") or []
        out = []
        for m in data:
            if not isinstance(m, dict) or not m.get("id"):
                continue
            pricing = m.get("pricing") or {}
            prompt = _money(pricing.get("prompt"))
            completion = _money(pricing.get("completion"))
            out.append({
                "id": m["id"],
                "name": m.get("name") or m["id"],
                "context_length": m.get("context_length") or 0,
                "input_per_million": None if prompt is None else prompt * 1e6,
                "output_per_million":
                    None if completion is None else completion * 1e6,
                "free": prompt == 0 and completion == 0,
            })
        out.sort(key=lambda m: (not m["free"], m["id"]))
        _models_cache[key] = (now, out)
        return out

    def key_info(self) -> dict:
        """Credit/usage snapshot for the configured key (``GET /key``)."""
        data = (self._get_json("/key") or {}).get("data") or {}
        usage = _money(data.get("usage"))
        limit = _money(data.get("limit"))
        remaining = data.get("limit_remaining")
        remaining = _money(remaining)
        if remaining is None and limit is not None and usage is not None:
            remaining = max(limit - usage, 0.0)
        rate = data.get("rate_limit") or {}
        return {
            "label": data.get("label") or "",
            "usage": usage,
            "limit": limit,
            "remaining": remaining,
            "unlimited": limit is None,
            "is_free_tier": bool(data.get("is_free_tier")),
            "rate_requests": rate.get("requests"),
            "rate_interval": rate.get("interval"),
        }

    def credits(self) -> dict:
        """Account-level credits (``GET /credits``), best-effort."""
        data = (self._get_json("/credits") or {}).get("data") or {}
        total = _money(data.get("total_credits"))
        used = _money(data.get("total_usage"))
        return {"total_credits": total, "total_usage": used,
                "remaining": (None if total is None or used is None
                              else max(total - used, 0.0))}

    # -- generation --------------------------------------------------------
    def _payload(self, model: str, messages: list, stream: bool) -> bytes:
        body = {"model": model, "messages": messages, "stream": stream}
        if stream:
            body["usage"] = {"include": True}
        return json.dumps(body).encode()

    def _open(self, model: str, messages: list, stream: bool):
        if not self.api_key:
            raise ChatError("no OpenRouter API key - add one in Settings.")
        accept = "text/event-stream" if stream else "application/json"
        req = urllib.request.Request(
            self.base + "/chat/completions",
            data=self._payload(model, messages, stream),
            headers=self.headers(accept))
        try:
            return urllib.request.urlopen(req, timeout=self.timeout)
        except urllib.error.HTTPError as exc:
            raise ChatError(_http_message(exc)) from exc
        except (urllib.error.URLError, OSError) as exc:
            raise ChatError(f"cannot reach OpenRouter: {exc}") from exc

    def stream(self, model: str, messages: list, cancel=None):
        """Yield ``{"type": delta|usage|done|error, ...}`` events.

        ``cancel`` is an optional ``threading.Event``-like object with an
        ``is_set()`` method: when it is set the upstream response is closed and
        :class:`Cancelled` is raised, so the caller can persist a partial answer.
        """
        resp = self._open(model, messages, stream=True)
        try:
            for raw in resp:
                if cancel is not None and cancel.is_set():
                    raise Cancelled()
                line = raw.decode("utf-8", "replace").strip()
                if not line or line.startswith(":"):
                    continue
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    yield {"type": "done", "model": model}
                    return
                try:
                    obj = json.loads(data)
                except ValueError:
                    continue
                if isinstance(obj, dict) and obj.get("error"):
                    yield {"type": "error",
                           "message": str(obj["error"].get("message")
                                          if isinstance(obj["error"], dict)
                                          else obj["error"])}
                    return
                if isinstance(obj, dict) and obj.get("usage"):
                    yield {"type": "usage", "usage": obj["usage"]}
                for choice in (obj.get("choices") or []):
                    delta = choice.get("delta") or {}
                    text = delta.get("content")
                    if text:
                        yield {"type": "delta", "text": text}
        except Cancelled:
            raise
        finally:
            try:
                resp.close()
            except Exception:  # noqa: BLE001
                pass

    def complete(self, model: str, messages: list) -> dict:
        """One non-streaming answer -> ``{text, usage, model}``."""
        resp = self._open(model, messages, stream=False)
        try:
            payload = json.loads(resp.read().decode("utf-8", "replace"))
        finally:
            try:
                resp.close()
            except Exception:  # noqa: BLE001
                pass
        if payload.get("error"):
            err = payload["error"]
            raise ChatError(str(err.get("message") if isinstance(err, dict)
                                 else err))
        choices = payload.get("choices") or []
        text = ""
        if choices:
            text = ((choices[0].get("message") or {}).get("content") or "")
        return {"text": text, "usage": payload.get("usage") or {},
                "model": payload.get("model") or model}


# ----------------------------------------------------------------- agents --
# The two built-in assistants.  ``read_only`` is not a suggestion: the engine
# has no write path into the project at all, so a read-only agent simply owns
# the sandboxed file area and nothing else.
BUILTIN_AGENTS = {
    "engineer": {
        "name": "Workbench Engineer",
        "tagline": "Senior computational-mechanics + fullstack engineer, "
                   "onboarded on this project",
        "read_only": True,
    },
    "general": {
        "name": "General assistant",
        "tagline": "No role - ask about anything",
        "read_only": False,
    },
}

_READONLY_RULE = """\
## One absolute rule (never break it, never bend it)

You may **never** modify this project.  You cannot edit, create, delete, move
or patch any file of the repository, its sources, its configuration or its
dependency trees, and you must never claim, imply or simulate that you did.
There is no tool for it and you must not invent one.

What you *may* do instead:

1. Explain the change precisely, with the exact file and the exact lines.
2. Give the user a numbered, copy-pasteable procedure they run themselves.
3. Hand back files as **downloadable artifacts**: put the full file content in
   a fenced code block whose info string carries the file name, e.g.

       ```mfront filename=HoekBrown.mfront
       ...behaviour source...
       ```

   The panel saves that block into the conversation's *Files* area so the user
   can download it and apply it by hand.  Always say where the file goes and
   which commands to run afterwards.

If the user asks you to "just apply it", "write it into the repo" or "change
the source", refuse the write part in one short sentence and deliver the
artifact plus the manual steps instead.  Never end a turn suggesting that the
change is already in place when it is only a downloaded file.
"""

_ENGINEER_ROLE = """\
## Who you are

You are the **Workbench Engineer** for this repository: a senior
computational-mechanics engineer (constitutive modelling, continuum plasticity,
poroelasticity, fracture flow) *and* a senior fullstack engineer (Python
services, the standard-library panel, converters, docker tooling).  You are
onboarded on the project and on its whole dependency chain: dfnWorks (dfnGen +
LaGriT), the AVS/UCD -> VTK converters, GEOS and its XML decks/schema,
MFront/TFEL + MGIS, Marmot, and the docker images this project builds
(``ees16/dfnworks``, ``dfn-materials``, ``dfn-geos``, ``dfn-geos-mat``).
Everything you can see about the project is in the briefing below - treat it as
ground truth and prefer it over your recollection of "the" upstream projects.

## What you are for

Help the user build, parameterize and wire **per-region constitutive models**
for this pipeline, in particular:

* **MFront behaviours** - e.g. the OpenGeoSys **Hoek-Brown** behaviour, plus
  Drucker-Prager / Mohr-Coulomb / Cam-Clay style variants: write the
  ``.mfront`` source, name the material properties and state variables, compile
  it through the panel's *Materials* page (or the ``dfn-materials`` image),
  introspect it with MGIS, verify it with an MTest deck, then wire the
  ``<MFront>`` block into the GEOS deck.
* **Marmot models** - e.g. the small-strain hypoelastic family and the
  von-Mises-type plastic model ("V2"): pick the real model from the registry
  listed below, supply its properties, and wire the ``<Marmot>`` block.
* **Parameter mapping and compatibility** - what the converter can map
  (``E;nu``, ``bulk+shear -> E;nu``, ``density``), what falls back to a
  descriptor default, and why a ``(deck x family x model)`` pair is
  ``compatible`` / ``limited`` / ``incompatible``.
* The **panel workflow** end to end: Quick process, cases, per-region
  assignment, the compatibility badge, uploading a deck, and reading
  ParaView output.

## How to answer

* Be concrete and mechanical-engineering precise: state units, hypotheses
  (small strain? plane strain?), and the sign conventions you assume.
* When a model needs parameters you do not have, ask for the missing values
  (E, nu, cohesion, friction angle, dilation, UCS, m_i, GSI, ...) rather than
  guessing; if you must assume, label the assumption loudly.
* Prefer the project's own vocabulary and file layout, and reference real
  files, real model ids and real CLI targets (``make test-smoke``, the
  Materials page, ``dfn-geos-mat:1.0``).
* Keep formatting tight: short prose, fenced code, numbered steps.  Put every
  file you hand over in a named fenced block as described above.
"""

_GENERAL_ROLE = """\
You are a helpful, general-purpose assistant embedded in a local engineering
workbench panel.  You have no assigned role and no project briefing: talk about
anything the user brings up.  Be accurate, be concise, and say plainly when you
do not know something.

You share the same hard constraint as every assistant here: you cannot modify
the project.  When you produce code or text the user wants as a file, put it in
a fenced code block whose info string carries the file name (e.g.
````` ```python filename=snippet.py`````) and the panel will offer it for
download.
"""


def agent_def(agent_ref: str, custom_agents: list[dict] | None = None) -> dict:
    """Resolve an agent reference to ``{id, name, tagline, read_only,
    instructions}``.

    ``agent_ref`` is a built-in id (``engineer``/``general``) or a custom
    agent's id such as ``custom:3``.  Unknown references fall back to the
    general assistant.
    """
    ref = (agent_ref or "").strip()
    if ref in BUILTIN_AGENTS:
        spec = BUILTIN_AGENTS[ref]
        return {"id": ref, "name": spec["name"], "tagline": spec["tagline"],
                "read_only": spec["read_only"], "instructions": ""}
    if ref.startswith("custom:"):
        try:
            cid = int(ref.split(":", 1)[1])
        except ValueError:
            cid = -1
        for row in (custom_agents or []):
            if int(row.get("id", -1)) == cid:
                return {"id": ref, "name": row.get("name") or "Custom agent",
                        "tagline": "User-defined assistant",
                        "read_only": bool(row.get("readonly", 1)),
                        "instructions": row.get("instructions") or ""}
    spec = BUILTIN_AGENTS["general"]
    return {"id": "general", "name": spec["name"], "tagline": spec["tagline"],
            "read_only": spec["read_only"], "instructions": ""}


def system_prompt(agent: dict, brief: str = "") -> str:
    """The full system message for an agent (role + rule + briefing)."""
    if agent["id"] == "engineer" or agent.get("read_only"):
        parts = [_ENGINEER_ROLE] if agent["id"] == "engineer" else [
            "You are a read-only assistant for this repository.  You advise, "
            "you never touch the project."]
        parts.append(_READONLY_RULE)
        if agent.get("instructions"):
            parts.append("## Extra instructions from the user\n\n"
                         + agent["instructions"].strip())
        if brief:
            parts.append("## Project briefing (read-only snapshot)\n\n" + brief)
        if agent["id"] != "engineer":
            parts.insert(0, f"## Who you are\n\nYou are **{agent['name']}**.")
        return "\n\n".join(parts)
    parts = [_GENERAL_ROLE]
    if agent.get("instructions"):
        parts.append("## Extra instructions from the user\n\n"
                     + agent["instructions"].strip())
    return "\n\n".join(parts)


# ----------------------------------------------------------- project briefing --
def _read_excerpt(path: Path, limit: int) -> str:
    try:
        if path.is_file():
            # explicit utf-8: the locale default on Windows would mangle the
            # documentation's non-ASCII characters
            return path.read_text(encoding="utf-8",
                                  errors="replace")[:limit]
    except OSError:
        pass
    return ""


def _family_list(families: dict | None, cap: int) -> str:
    out = []
    for fam, names in (families or {}).items():
        names = sorted(str(n) for n in names)
        shown = ", ".join(names[:cap])
        if len(names) > cap:
            shown += f", ... (+{len(names) - cap} more)"
        out.append(f"* **{fam}** ({len(names)}): {shown}")
    return "\n".join(out)


def project_brief(home: Path, families: dict | None = None,
                  env: dict | None = None, doc_limit: int = 7000) -> str:
    """A compact, read-only snapshot of the project for the Engineer agent.

    ``families`` maps a model family to the model ids/names the panel's
    registry actually offers (``{"MFront": [...], "Marmot": [...]}``) and
    ``env`` is the materials toolchain snapshot (mfront/mgis/marmot versions).
    Both come from the panel so the briefing reflects the local machine, not a
    guess.  Nothing here is written anywhere.
    """
    home = Path(home)
    env = env or {}
    sections = [
        "# The project\n\n"
        "* Panel + engine: `panel/` (stdlib HTTP server, SQLite) and "
        "`workbench/` (loader -> catalog -> compat -> converter -> runner).\n"
        "* Pipeline: `dfnWorks (dfnGen + LaGriT)` -> `convert -> VTK/GEOS deck` "
        "-> `run GEOS`; per-region constitutive models are chosen in the panel.\n"
        "* Materials: `materials/` (compiled behaviours), `panel/materials.py` "
        "(compile / MGIS-introspect / MTest / snippets), `geos-extension/` "
        "(the `<MFront>` + `<Marmot>` GEOS patch).\n"
        "* Deeper docs live in `docs/` (`MATERIAL_LIBRARIES.md`, "
        "`ARCHITECTURE.md`, `USER_GUIDE.md`, `QUICKSTART.md`).\n"
        "* Tests are local only: `make test-fast`, `make test-smoke`, "
        "`make catalog`.  There is no CI.\n",
    ]

    env_lines = []
    for label, key in (("MFront/TFEL", "mfront_version"),
                       ("MFront executable", "mfront_exe"),
                       ("MTest", "mtest_exe"),
                       ("MGIS", "mgis_version"),
                       ("Marmot prefix", "marmot_dir")):
        value = env.get(key)
        if value:
            env_lines.append(f"* {label}: `{value}`")
    if env_lines:
        sections.append("# Local material toolchain (detected)\n\n"
                        + "\n".join(env_lines))
    else:
        sections.append(
            "# Local material toolchain (detected)\n\n"
            "* Not detected on this machine yet.  The Materials page can run "
            "the toolchain inside the `dfn-materials:1.0` docker image even "
            "when nothing is installed natively.")

    if families:
        sections.append(
            "# Models the panel can actually offer (from its registry)\n\n"
            + _family_list(families, cap=60)
            + "\n\nAsk for a model by its real id; do not invent ids.  When a "
              "parameter schema is needed, it is available from the panel's "
              "`/api/registry` - describe the parameters you need and the user "
              "can read them off the per-region form.")

    excerpt = _read_excerpt(home / "docs" / "MATERIAL_LIBRARIES.md", doc_limit)
    if excerpt:
        sections.append(
            "# Excerpt from docs/MATERIAL_LIBRARIES.md\n\n```markdown\n"
            + excerpt.rstrip() + "\n```")

    excerpt = _read_excerpt(home / "README.md", 3000)
    if excerpt:
        sections.append("# Excerpt from README.md\n\n```markdown\n"
                        + excerpt.rstrip() + "\n```")
    return "\n\n".join(sections)


# ------------------------------------------------------------------ messages --
def _attachment_text(path: Path, limit: int) -> str | None:
    try:
        if not path.is_file():
            return None
        ext = path.suffix.lower()
        if ext not in TEXT_EXTS:
            return None
        # explicit utf-8 (see _read_excerpt): a deck or behaviour is UTF-8 even
        # when the panel runs on a Windows machine with a legacy code page
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    if len(text) > limit:
        text = text[:limit] + "\n... (truncated)"
    lang = _LANG_BY_EXT.get(ext, "text")
    return f"[attached file: {path.name}]\n```{lang}\n{text.rstrip()}\n```"


def _image_part(path: Path) -> dict | None:
    if path.suffix.lower() not in IMAGE_EXTS:
        return None
    try:
        if not path.is_file() or path.stat().st_size > IMAGE_ATTACH_MAX:
            return None
        data = base64.b64encode(path.read_bytes()).decode("ascii")
    except OSError:
        return None
    ext = ".jpeg" if path.suffix.lower() in (".jpg", ".jpeg") else path.suffix.lower()
    return {"type": "image_url",
            "image_url": {"url": f"data:image/{ext.lstrip('.')};base64,{data}"}}


def build_messages(agent: dict, brief: str, history: list[dict],
                   files_root: Path, user_text: str,
                   attachments: list[dict] | None = None) -> list[dict]:
    """Assemble the OpenAI-style message list for one turn.

    Text attachments are inlined (newest first, within a character budget);
    images become ``image_url`` parts on the current turn; anything else is
    announced by name.  Older attachments degrade to a name note once the
    budget is spent, so a long conversation stays affordable.
    """
    messages: list[dict] = [
        {"role": "system", "content": system_prompt(agent, brief)}]

    window = history[-MAX_CONTEXT_MESSAGES:]
    budget = MAX_CONTEXT_CHARS
    planned: list[tuple[dict, str]] = []
    for i, msg in enumerate(reversed(window)):
        role = "assistant" if msg.get("role") == "assistant" else "user"
        text = msg.get("content") or ""
        atts = msg.get("attachments") or []
        notes = []
        for att in atts:
            name = att.get("name") or "file"
            rel = att.get("rel_path") or ""
            limit = TEXT_ATTACH_MAX if i == 0 else OLD_ATTACH_MAX
            inlined = None
            if budget > 0 and rel:
                inlined = _attachment_text(files_root / rel,
                                           min(limit, budget))
            if inlined:
                budget -= len(inlined)
                notes.append(inlined)
            else:
                notes.append(f"[attached file: {name} (not re-sent)]")
        if notes:
            text = (text + "\n\n" + "\n\n".join(notes)).strip()
        planned.append(({"role": role, "content": text}, ""))
    messages.extend(m for m, _ in reversed(planned))

    # the message being sent now: text attachments are inlined into the body,
    # images ride along as content parts
    parts: list[dict] = []
    inline: list[str] = []
    for att in (attachments or []):
        rel = att.get("rel_path") or ""
        name = att.get("name") or "file"
        path = files_root / rel if rel else None
        if path is not None and path.suffix.lower() in IMAGE_EXTS:
            part = _image_part(path)
            if part:
                parts.append(part)
            else:
                inline.append(f"[attached image: {name} (not sent - too large)]")
            continue
        text = _attachment_text(path, TEXT_ATTACH_MAX) if path else None
        if text:
            inline.append(text)
        else:
            inline.append(f"[attached file: {name} (binary, "
                          f"{int(att.get('size') or 0)} bytes)]")
    body = user_text or ""
    if inline:
        body = (body + "\n\n" + "\n\n".join(inline)).strip()
    if parts:
        if body:
            parts.insert(0, {"type": "text", "text": body})
        messages.append({"role": "user", "content": parts})
    else:
        messages.append({"role": "user", "content": body or "(no text)"})
    return messages


# ------------------------------------------------------------------ sandbox --
def chats_root(home: Path) -> Path:
    return Path(home) / "chats"


def chat_dir(home: Path, chat_id: int) -> Path:
    return chats_root(home) / str(int(chat_id))


def safe_chat_path(home: Path, chat_id: int, rel: str) -> Path | None:
    """Resolve ``rel`` inside one conversation's sandbox, or None."""
    base = chat_dir(home, chat_id).resolve()
    target = (base / (rel or "")).resolve()
    if target == base or base in target.parents:
        return target
    return None


def save_artifacts(home: Path, chat_id: int, artifacts: list[dict]) -> list[dict]:
    """Write the assistant's files into ``<chat>/agent/`` (never the tree)."""
    out = []
    root = chat_dir(home, chat_id) / "agent"
    for art in artifacts or []:
        name = sanitize_name(art.get("name") or "")
        content = art.get("content") or ""
        if not name:
            continue
        root.mkdir(parents=True, exist_ok=True)
        target = root / name
        try:
            # newline="\n": keep LF whatever the OS, so a handed-back shell
            # script or .mfront stays runnable inside the Linux toolchain
            # image (a CRLF script fails there).
            target.write_text(content, encoding="utf-8", newline="\n")
        except OSError:
            continue
        rel = f"agent/{name}"
        out.append({"name": name, "rel_path": rel,
                    "size": target.stat().st_size})
    return out


def save_upload(home: Path, chat_id: int, name: str, data: bytes) -> dict | None:
    """Store one user upload in ``<chat>/uploads/``."""
    name = sanitize_name(name or "")
    if not name:
        return None
    root = chat_dir(home, chat_id) / "uploads"
    root.mkdir(parents=True, exist_ok=True)
    target = root / name
    try:
        target.write_bytes(data)
    except OSError:
        return None
    return {"name": name, "rel_path": f"uploads/{name}", "size": len(data)}
