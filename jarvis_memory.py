"""jarvis_memory.py - saved conversations: saving, loading, searching, and the prompts used to
summarise a chat and to propose things worth remembering. Keep it next to jarvis.py."""
import json
import re
import threading
from datetime import datetime
from pathlib import Path

CHATS = Path.home() / ".jarvis" / "chats"
CHATS.mkdir(parents=True, exist_ok=True)
_lock = threading.Lock()

SUMMARY_PROMPT = ("Summarise this conversation in at most 3 short sentences: what the user wanted, what was "
                  "found or decided, and anything left open. Plain text only.\n\n")
LEARN_PROMPT = ("Read this conversation between a user and an assistant. List up to 5 lasting facts about the USER "
                "that are worth remembering in future chats: stable preferences, corrections they made, and their "
                "projects and tools. Skip anything temporary, anything the user did not say, and any secrets such as "
                "passwords or keys. Reply with one fact per line, each starting with a dash. If there is nothing, "
                "reply with the single word NONE.\n\n")
BAD_WORDS = ("password", "passcode", "api key", "apikey", "token", "secret", "private key")


def new_id():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _clean(chat_id):
    return re.sub(r"[^0-9_]", "", str(chat_id))


def _read(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _is_tool_result(message):
    return message["content"].startswith("Tool result for ")


def _title(history):
    for m in history:
        if m["role"] == "user" and not _is_tool_result(m):
            return " ".join(m["content"].split())[:60]
    return "Chat"


def save(chat_id, history, summary=None):
    """Write a conversation to disk. Tool results are shortened so the files stay small."""
    if not history:
        return
    with _lock:
        path = CHATS / f"{_clean(chat_id)}.json"
        old = _read(path) or {}
        now = datetime.now().isoformat(timespec="seconds")
        shortened = [{"role": m["role"], "content": m["content"][:600 if _is_tool_result(m) else 4000]}
                     for m in history]
        data = {"id": _clean(chat_id), "title": _title(history), "started": old.get("started", now),
                "updated": now, "summary": old.get("summary", "") if summary is None else summary,
                "history": shortened}
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def load(chat_id):
    """Read a saved chat, or None. The history always starts with a user message."""
    data = _read(CHATS / f"{_clean(chat_id)}.json")
    if not data or not isinstance(data.get("history"), list):
        return None
    while data["history"] and data["history"][0]["role"] != "user":
        data["history"].pop(0)
    return data


def delete(chat_id):
    (CHATS / f"{_clean(chat_id)}.json").unlink(missing_ok=True)


def list_chats(limit=50):
    """The latest chats, newest first."""
    rows = []
    for path in sorted(CHATS.glob("*.json"), reverse=True)[:limit]:
        data = _read(path)
        if data:
            rows.append({"id": data.get("id", path.stem), "title": data.get("title", "Chat"),
                         "updated": data.get("updated", ""), "summary": data.get("summary", ""),
                         "count": len(data.get("history", []))})
    return rows


def recent_summaries(count, exclude=None):
    """A few lines about the latest past chats, for the system message."""
    if count <= 0:
        return ""
    lines = []
    for row in list_chats(count + 1):
        if row["id"] == exclude:
            continue
        lines.append(f"- {row['updated'][:10]}: {(row['summary'] or row['title'])[:300]}")
        if len(lines) >= count:
            break
    return ("Earlier chats with this user:\n" + "\n".join(lines)) if lines else ""


def needs_summary(exclude=None, minimum=6):
    """Ids of chats long enough to summarise that have no summary yet."""
    return [r["id"] for r in list_chats(100) if r["id"] != exclude and not r["summary"] and r["count"] >= minimum]


def search(query, limit=5):
    """Find passages in past chats that mention the words in the query."""
    words = set(re.findall(r"[a-z0-9]{3,}", query.lower()))
    if not words:
        return []
    scored = []
    for row in list_chats(200):
        data = load(row["id"])
        if not data:
            continue
        for m in data["history"]:
            if _is_tool_result(m):
                continue
            lower = m["content"].lower()
            score = sum(lower.count(w) for w in words)
            if score:
                at = min(lower.find(w) for w in words if w in lower)
                snippet = " ".join(m["content"][max(0, at - 80): at + 200].split())
                scored.append((score, f"[{row['updated'][:10]}, {row['title']}] {m['role']}: {snippet}"))
    scored.sort(reverse=True)
    return [text for _, text in scored[:limit]]


def transcript(history, limit=6000):
    """The conversation as plain text for summarising. Tool results are left out. Keeps the latest part."""
    lines = []
    for m in history:
        if _is_tool_result(m):
            continue
        lines.append(("User: " if m["role"] == "user" else "Assistant: ") + m["content"][:800])
    return "\n".join(lines)[-limit:]


def parse_facts(text):
    """Turn the model's reply into a short list of facts. Anything that looks like a secret is dropped."""
    facts = []
    for line in (text or "").splitlines():
        line = re.sub(r"^\s*(?:[-*]|\d+[.)])\s*", "", line).strip()
        if len(line) < 8 or line.upper().startswith("NONE"):
            continue
        if any(word in line.lower() for word in BAD_WORDS):
            continue
        facts.append(line[:200])
    return facts[:5]