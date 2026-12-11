"""jarvis_plugins.py - loads plugins from the plugins folder next to jarvis.py. A plugin is a Python file with
a TOOLS list of functions. Every new or changed plugin asks for approval first, because a plugin is code that
runs with your full permissions. Keep this file next to jarvis.py."""
import hashlib
import importlib.util
import inspect
import json
import re
from pathlib import Path

OK_FILE = Path.home() / ".jarvis" / "plugins_ok.json"
NAME = re.compile(r"^[a-z][a-z0-9_]{2,40}$")
LOADED = {}                                   # plugin file name -> the tools it added


def _approved():
    try:
        return json.loads(OK_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _remember(name, digest):
    data = _approved()
    data[name] = digest
    OK_FILE.parent.mkdir(exist_ok=True)
    OK_FILE.write_text(json.dumps(data), encoding="utf-8")


def _problem(fn, taken):
    """Why a tool cannot be used, or an empty string if it is fine."""
    if not callable(fn) or not NAME.match(getattr(fn, "__name__", "")) or fn.__name__ in taken:
        return "bad or duplicate name"
    if not (fn.__doc__ or "").strip():
        return "no description (docstring)"
    for p in inspect.signature(fn).parameters.values():
        if p.annotation not in (str, int, float, bool):
            return f"parameter {p.name} needs a type: str, int, float or bool"
    return ""


def load_all(folder, approve, register, ctx, taken):
    """Load every approved plugin. Returns lines to show the user."""
    folder.mkdir(exist_ok=True)
    notes = []
    for path in sorted(folder.glob("*.py")):
        if path.name.startswith("_"):
            continue
        source = path.read_bytes()
        digest = hashlib.sha256(source).hexdigest()
        if _approved().get(path.name) != digest:
            preview = source.decode("utf-8", errors="replace")[:1500]
            question = (f"Load this plugin?\n\n{path.name}\n\nA plugin is Python code that runs with your full "
                        "permissions. Only approve code you have read. If the file changes, you will be asked "
                        f"again.\n\n{preview}")
            if not approve(question):
                notes.append(f"Plugin {path.name} was not approved and was skipped.")
                continue
            _remember(path.name, digest)
        try:
            if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise RuntimeError("the file changed while loading")
            spec = importlib.util.spec_from_file_location("jarvis_plugin_" + path.stem, path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            if hasattr(module, "init"):
                module.init(ctx)
            funcs = list(getattr(module, "TOOLS", []))[:20]
        except Exception as error:
            notes.append(f"Plugin {path.name} failed to load: {error}")
            continue
        good = []
        for fn in funcs:
            problem = _problem(fn, taken | {f.__name__ for f in good})
            if problem:
                notes.append(f"Plugin {path.name}: skipped a tool ({problem})")
            else:
                good.append(fn)
        names = register(good)
        LOADED[path.name] = names
        notes.append(f"Plugin {path.name} loaded with tools: {', '.join(names) or 'none'}")
    return notes