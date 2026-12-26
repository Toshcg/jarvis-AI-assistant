"""jarvis_semantic.py - search by meaning over your saved chats and your notes, done on this computer.
For the best results run: python -m pip install sentence-transformers
Without it, a simpler word-matching search is used. Keep it next to jarvis.py."""
import json
import math
import re
import threading
import time
from collections import Counter
from pathlib import Path

import numpy as np

DIR = Path.home() / ".jarvis" / "semantic"
TEXT_TYPES = (".txt", ".md", ".pdf", ".docx", ".csv", ".xlsx")
SKIP_FOLDERS = ("_jarvis_trash", "scratch", "screenshots", "photos", "calendar")
CFG = {"get": lambda name, default=None: default, "memory": None, "extra": None, "access": None,
       "taint": lambda name: None}
_lock = threading.RLock()
_model = {"obj": None, "failed": False}
_index = {"records": [], "vectors": None, "stamps": {}, "loaded": False}


def init(get_setting, memory, extra, access, taint):
    """jarvis.py passes its settings reader, the chat store, the document reader, the access module, and a
    function that notes when files outside agent_files were looked at."""
    CFG.update(get=get_setting, memory=memory, extra=extra, access=access, taint=taint)


def _s(name, default=None):
    value = CFG["get"](name, default)
    return default if value is None else value


def _load_model():
    if _model["obj"] is not None or _model["failed"]:
        return _model["obj"]
    try:
        from sentence_transformers import SentenceTransformer
        _model["obj"] = SentenceTransformer(_s("SEMANTIC_MODEL", "all-MiniLM-L6-v2"), device="cpu")
    except Exception as error:
        _model["failed"] = True
        print("Meaning search is using simple word matching:", str(error)[:120])
    return _model["obj"]


def _embed(texts):
    model = _load_model()
    if model is None or not texts:
        return None
    return np.asarray(model.encode(texts, batch_size=16, normalize_embeddings=True, show_progress_bar=False),
                      dtype="float32")


def _chunks(text, size=700, overlap=120):
    text = " ".join(text.split())
    return [text[i:i + size] for i in range(0, max(len(text), 1), size - overlap) if text[i:i + size].strip()]


def _roots():
    access = CFG["access"]
    roots = [Path(access.AGENT_DIR)]
    for folder in _s("SEMANTIC_FOLDERS", []):
        path, _why = access.check(folder)
        if path is not None and path.is_dir():
            roots.append(path)
    return roots


def _file_records(path, root):
    text = CFG["extra"].read_document(str(path))
    if not isinstance(text, str) or text.startswith("Error"):
        return []
    outside = root != Path(CFG["access"].AGENT_DIR)
    return [{"source": "file", "title": path.name, "where": str(path), "when": "", "text": c, "outside": outside}
            for c in _chunks(text)[:60]]


def _scan_files():
    """{key: (stamp, loader)} for the files to index. At most 300 files, up to 4 folders deep."""
    found = {}
    for root in _roots():
        for path in root.rglob("*"):
            if len(found) >= 300:
                break
            try:
                if not path.is_file() or path.suffix.lower() not in TEXT_TYPES or path.name.startswith(("~$", ".")):
                    continue
                if len(path.relative_to(root).parts) > 4 or any(p in SKIP_FOLDERS for p in path.parts):
                    continue
                info = path.stat()
            except (OSError, ValueError):
                continue
            if info.st_size > 3_000_000:
                continue
            found["file:" + str(path)] = (f"{info.st_mtime:.0f}:{info.st_size}",
                                          lambda p=path, r=root: _file_records(p, r))
    return found


def _chat_records(chat_id, title, when):
    data = CFG["memory"].load(chat_id)
    out = []
    for m in (data["history"] if data else []):
        if m["content"].startswith("Tool result for "):
            continue
        who = "You" if m["role"] == "user" else "Jarvis"
        for chunk in _chunks(f"{who}: {m['content']}", 600, 80)[:6]:
            out.append({"source": "chat", "title": title, "where": chat_id, "when": when[:10], "text": chunk,
                        "outside": False})
    return out[:150]


def _scan_chats():
    found = {}
    for row in CFG["memory"].list_chats(200):
        found["chat:" + row["id"]] = (row["updated"], lambda c=row["id"], t=row["title"], w=row["updated"]: _chat_records(c, t, w))
    return found


def _load_index():
    if _index["loaded"]:
        return
    _index["loaded"] = True
    try:
        data = json.loads((DIR / "index.json").read_text(encoding="utf-8"))
        _index["records"], _index["stamps"] = data["records"], data["stamps"]
        vectors = DIR / "vectors.npy"
        _index["vectors"] = np.load(vectors) if vectors.exists() else None
    except (OSError, ValueError, KeyError):
        pass


def _save_index():
    try:
        DIR.mkdir(parents=True, exist_ok=True)
        (DIR / "index.json").write_text(json.dumps({"records": _index["records"], "stamps": _index["stamps"]}),
                                        encoding="utf-8")
        if _index["vectors"] is not None:
            np.save(DIR / "vectors.npy", _index["vectors"])
        else:
            (DIR / "vectors.npy").unlink(missing_ok=True)
    except OSError:
        pass


def refresh():
    """Index new and changed chats and files, and forget deleted ones. Returns a short status."""
    with _lock:
        _load_index()
        now = {**_scan_chats(), **_scan_files()}
        old = _index["stamps"]
        changed = [k for k, (stamp, _loader) in now.items() if old.get(k) != stamp]
        gone = [k for k in old if k not in now]
        if not changed and not gone:
            return "up to date"
        keep = [i for i, r in enumerate(_index["records"]) if r.get("owner") not in changed and r.get("owner") not in gone]
        records = [_index["records"][i] for i in keep]
        vectors = None
        if _index["vectors"] is not None and len(_index["vectors"]) == len(_index["records"]):
            vectors = _index["vectors"][keep]
        fresh = []
        for key in changed:
            for record in now[key][1]():
                record["owner"] = key
                fresh.append(record)
        base = len(records)
        records += fresh
        if _load_model() is None:
            vectors = None
        elif vectors is not None and len(vectors) == base:
            if fresh:
                vectors = np.vstack([vectors, _embed([r["text"] for r in fresh])])
        else:
            vectors = _embed([r["text"] for r in records]) if records else None
        _index.update(records=records, vectors=vectors, stamps={k: v[0] for k, v in now.items()})
        _save_index()
        return f"indexed {len(fresh)} new passages"


def _words(text):
    return re.findall(r"[a-z0-9]{3,}", text.lower())


def _keyword(query, records, limit):
    """The simpler search used when the meaning model is not available."""
    wanted = set(_words(query))
    if not wanted or not records:
        return []
    frequency = Counter(w for r in records for w in set(_words(r["text"])))
    scored = []
    for r in records:
        words = Counter(_words(r["text"]))
        score = sum((1 + math.log(words[w])) * math.log(1 + len(records) / frequency[w]) for w in wanted if w in words)
        if score > 0:
            scored.append((score, r))
    scored.sort(key=lambda item: -item[0])
    return scored[:limit]


def search(query, where="all", limit=5):
    """The best matching passages as (score, record) pairs."""
    refresh()
    with _lock:
        records, vectors = _index["records"], _index["vectors"]
        want = {"chats": "chat", "chat": "chat", "files": "file", "file": "file", "notes": "file"}.get(where)
        pick = [i for i, r in enumerate(records) if want is None or r["source"] == want]
        if not pick:
            return []
        if vectors is not None and len(vectors) == len(records):
            q = _embed([query])
            if q is not None:
                sims = vectors[pick] @ q[0]
                return [(float(sims[o]), records[pick[o]]) for o in np.argsort(-sims)[:limit] if sims[o] >= 0.25]
        return _keyword(query, [records[i] for i in pick], limit)


def background_index():
    """Build the index quietly a minute and a half after start, if SEMANTIC_AUTO_INDEX is on."""
    time.sleep(90)
    try:
        refresh()
    except Exception as error:
        print("Indexing for meaning search failed:", error)


def semantic_search(query: str, where: str = "all"):
    """Search the meaning of the user's saved chats and notes, not just the exact words. where can be all, chats or files. Returns the best matching passages with where they came from. Use it to find something from the past."""
    if not _s("SEMANTIC_ENABLED", True):
        return "Error: meaning search is switched off (SEMANTIC_ENABLED)."
    try:
        hits = search(query, where.strip().lower())
    except Exception as error:
        return f"Error: the search failed ({error})."
    if not hits:
        return "Nothing relevant was found in past chats or notes."
    lines = []
    for _score, r in hits:
        if r.get("outside"):
            CFG["taint"](Path(r["where"]).name)
        label = f"chat {r['when']}, {r['title']}" if r["source"] == "chat" else f"file {r['where']}"
        lines.append(f"[{label}] {r['text'][:400]}")
    return "\n\n".join(lines)


TOOLS = [semantic_search]