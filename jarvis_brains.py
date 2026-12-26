"""jarvis_brains.py - extra AI brains: Anthropic (Claude), which becomes the main brain once you have paid API
credit and set ANTHROPIC_API_KEY, and free OpenAI-compatible services (Groq, Cerebras, Mistral, NVIDIA).
Keep it next to jarvis.py. A brain without its key is simply not used."""
import json
import os
import time

# key: (title, base address, key variable, model setting, default model)
PROVIDERS = {
    "groq": ("GROQ", "https://api.groq.com/openai/v1", "GROQ_API_KEY", "GROQ_MODEL", "openai/gpt-oss-120b"),
    "cerebras": ("CEREBRAS", "https://api.cerebras.ai/v1", "CEREBRAS_API_KEY", "CEREBRAS_MODEL", "gpt-oss-120b"),
    "mistral": ("MISTRAL", "https://api.mistral.ai/v1", "MISTRAL_API_KEY", "MISTRAL_MODEL", "mistral-small-latest"),
    "nvidia": ("NVIDIA", "https://integrate.api.nvidia.com/v1", "NVIDIA_API_KEY", "NVIDIA_MODEL", "openai/gpt-oss-20b"),
}
DEFAULT_ORDER = ["anthropic", "gemini", "groq", "cerebras", "mistral", "nvidia", "openrouter"]
HOST = {"get": lambda name, default=None: default, "state": {}, "usage": None, "system_text": lambda: "",
        "schemas": lambda: [], "sinks": lambda: (None, None)}
CLIENTS = {}
BLOCKED = {}                                  # brain -> time until which it is not tried again


def init(get_setting, state, usage, system_text, schemas, sinks):
    """jarvis.py passes its settings reader, the brain status dictionary, the usage counter, the system text builder,
    the tool list for the current request, and the speech and text streamers for the current request."""
    HOST.update(get=get_setting, state=state, usage=usage, system_text=system_text, schemas=schemas, sinks=sinks)


def _s(name, default=None):
    value = HOST["get"](name, default)
    return default if value is None else value


def titles():
    """The extra brains that have a key, as {key: title}. The HUD uses this."""
    found = {}
    if os.environ.get("ANTHROPIC_API_KEY") and _s("ANTHROPIC_ENABLED", True):
        found["anthropic"] = "ANTHROPIC"
    for key, (title, _url, env, _setting, _default) in PROVIDERS.items():
        if os.environ.get(env):
            found[key] = title
    return found


def labels():
    """The model each extra brain uses, as {key: model}."""
    out = {}
    for key in titles():
        if key == "anthropic":
            out[key] = _s("ANTHROPIC_MODEL", "claude-sonnet-5-5")
        else:
            out[key] = _s(PROVIDERS[key][3], PROVIDERS[key][4])
    return out


def connect():
    """Create the connections for the extra brains that have a key. Calling it again resets them."""
    state = HOST["state"]
    wanted = titles()
    if "anthropic" in wanted:
        try:
            import anthropic
            CLIENTS["anthropic"] = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"], timeout=45.0, max_retries=0)
            if state.get("anthropic") != "limit":
                state["anthropic"] = "ok"
        except ImportError:
            print("The Anthropic brain is off: run python -m pip install anthropic")
            CLIENTS.pop("anthropic", None)
            state.pop("anthropic", None)
    else:
        CLIENTS.pop("anthropic", None)
        state.pop("anthropic", None)
    for key, (_title, url, env, _setting, _default) in PROVIDERS.items():
        if key in wanted:
            from openai import OpenAI
            CLIENTS[key] = OpenAI(base_url=url, api_key=os.environ[env], timeout=30, max_retries=0)
            if state.get(key) != "limit":
                state[key] = "ok"
        else:
            CLIENTS.pop(key, None)
            state.pop(key, None)


def extra_brains():
    """The connected extra brains, as (title, key, ask function, tries) for think()."""
    found = []
    if "anthropic" in CLIENTS:
        found.append(("Anthropic", "anthropic", ask_anthropic, 2))
    for key, (title, *_rest) in PROVIDERS.items():
        if key in CLIENTS:
            found.append((title.title(), key, lambda history, k=key: ask_compat(k, history), 1))
    return found


def order(brains):
    """Add the extra brains to the list, then sort everything by BRAIN_ORDER."""
    everyone = list(brains) + extra_brains()
    sequence = list(_s("BRAIN_ORDER", DEFAULT_ORDER))
    everyone.sort(key=lambda b: sequence.index(b[1]) if b[1] in sequence else len(sequence))
    return everyone


def ask_compat(key, history):
    """Ask a free OpenAI-compatible brain. Returns (text, tool calls)."""
    _title, _url, _env, setting, default = PROVIDERS[key]
    usage = HOST["usage"]
    usage.count(key)
    kwargs = {"model": _s(setting, default),
              "messages": [{"role": "system", "content": HOST["system_text"]()}] + history}
    tools = HOST["schemas"]()
    if tools:
        kwargs["tools"] = tools
    response = CLIENTS[key].chat.completions.create(**kwargs)
    message = response.choices[0].message
    calls = [(c.function.name, json.loads(c.function.arguments or "{}")) for c in (message.tool_calls or [])]
    if getattr(response, "usage", None):
        usage.add_tokens(key, response.usage.prompt_tokens or 0, response.usage.completion_tokens or 0)
    return message.content or "", calls


def ask_anthropic(history):
    """Ask Claude. Returns (text, tool calls). Speech and text start while the answer is still being written."""
    usage = HOST["usage"]
    if time.time() < BLOCKED.get("anthropic", 0):
        raise RuntimeError("Anthropic credit balance is too low. It will be tried again in a few minutes.")
    cap = int(_s("ANTHROPIC_DAILY_TOKEN_LIMIT", 200000))
    if cap and usage.tokens_today("anthropic") >= cap:
        raise RuntimeError(f"Anthropic daily limit reached (your own cap of {cap} tokens, set by "
                           "ANTHROPIC_DAILY_TOKEN_LIMIT).")
    usage.count("anthropic")
    kwargs = {"model": _s("ANTHROPIC_MODEL", "claude-sonnet-5-5"), "max_tokens": 1500,
              "system": HOST["system_text"](), "messages": history}
    tools = [{"name": s["function"]["name"], "description": s["function"]["description"],
              "input_schema": s["function"]["parameters"]} for s in HOST["schemas"]()]
    if tools:
        kwargs["tools"] = tools
    sink, show = HOST["sinks"]()
    text = ""
    try:
        if sink is not None or show is not None:
            with CLIENTS["anthropic"].messages.stream(**kwargs) as stream:
                for piece in stream.text_stream:
                    text += piece
                    if sink is not None:
                        sink(piece)
                    if show is not None:
                        show(piece)
                final = stream.get_final_message()
        else:
            final = CLIENTS["anthropic"].messages.create(**kwargs)
            text = "".join(b.text for b in final.content if b.type == "text")
        calls = [(b.name, dict(b.input)) for b in final.content if b.type == "tool_use"]
        usage.add_tokens("anthropic", final.usage.input_tokens, final.usage.output_tokens)
    except Exception as error:
        if "credit balance" in str(error).lower():
            BLOCKED["anthropic"] = time.time() + 600
        raise
    return text, calls