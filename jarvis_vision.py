"""jarvis_vision.py - looks at pictures (screenshots, photos). Tries each service in turn:
Gemini, then Anthropic (Claude), then Groq, then OpenRouter's free router. A service is skipped when it has no key or fails.
Only the services with a working connection are used. Needs nothing new to install beyond the brain libraries."""
import base64
import time

VISION_ORDER = ["gemini", "anthropic", "groq", "openrouter"]
GROQ_VISION_MODEL = "qwen/qwen3.8-27b"          # Groq's vision model (listed in Groq's docs, 3 images per request)
OPENROUTER_VISION_MODEL = "openrouter/free"      # a free router that accepts text and images; the model it picks varies
ANTHROPIC_VISION_MODEL_DEFAULT = "claude-haiku-5-5"   # the cheapest Claude that accepts images

_state = {"clients": {}, "usage": None, "setting": lambda name, default=None: default}


def init(clients, usage, setting):
    """clients is jarvis.py's CLIENTS dict; setting reads a value from jarvis.py's settings."""
    _state.update(clients=clients, usage=usage, setting=setting)


def _gemini(clients, data, mime, question):
    if clients.get("vision") is None:
        raise RuntimeError("no Gemini key")
    types = clients["types"]
    _state["usage"].count("gemini")
    response = clients["vision"].models.generate_content(
        model=_state["setting"]("GEMINI_MODELS", ["gemini-2.5-flash"])[0],
        contents=[types.Part.from_bytes(data=data, mime_type=mime), question])
    return response.text or ""


def _anthropic(clients, data, mime, question):
    client = clients.get("anthropic")
    if client is None:
        raise RuntimeError("no Anthropic key")
    cap = int(_state["setting"]("ANTHROPIC_DAILY_TOKEN_LIMIT", 200000) or 0)
    if cap and _state["usage"].tokens_today("anthropic") >= cap:
        raise RuntimeError("Anthropic daily token limit reached")
    _state["usage"].count("anthropic")
    response = client.messages.create(
        model=_state["setting"]("ANTHROPIC_VISION_MODEL", ANTHROPIC_VISION_MODEL_DEFAULT),
        max_tokens=800,
        messages=[{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": mime,
                                         "data": base64.b64encode(data).decode("ascii")}},
            {"type": "text", "text": question}]}])
    return "".join(block.text for block in response.content if getattr(block, "type", "") == "text")


def _openai_style(client, model, data, mime, question):
    url = f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"
    completion = client.chat.completions.create(
        model=model, max_tokens=800,
        messages=[{"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": url}},
            {"type": "text", "text": question}]}])
    return completion.choices[0].message.content or ""


def _groq(clients, data, mime, question):
    if clients.get("groq") is None:
        raise RuntimeError("no Groq key")
    _state["usage"].count("groq")
    return _openai_style(clients["groq"], GROQ_VISION_MODEL, data, mime, question)


def _openrouter(clients, data, mime, question):
    if clients.get("openrouter") is None:
        raise RuntimeError("no OpenRouter key")
    _state["usage"].count("openrouter")
    return _openai_style(clients["openrouter"], OPENROUTER_VISION_MODEL, data, mime, question)


SERVICES = {"gemini": _gemini, "anthropic": _anthropic, "groq": _groq, "openrouter": _openrouter}


def look(data, mime, question):
    """Answer a question about a picture. Returns the answer, or an error message that says what was tried."""
    question = question or "Describe this image."
    clients = _state["clients"]
    problems = []
    for name in VISION_ORDER:
        try:
            answer = SERVICES[name](clients, data, mime, question).strip()
            if answer:
                return answer if name == "gemini" else f"{answer}\n\n(answered by {name})"
            problems.append(f"{name}: no answer")
        except Exception as error:
            problems.append(f"{name}: {str(error)[:120]}")
    return "Error: no vision service could look at the picture. " + "; ".join(problems)
