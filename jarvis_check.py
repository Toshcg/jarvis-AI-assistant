"""jarvis_check.py - tests every part Jarvis depends on and explains problems in plain words."""
import os
import socket
import sys

GEMINI_MODEL = "gemini-3.8-flash"
LOCAL_MODEL = "llama3.2:1b"          # use the same name as in jarvis.py
MIN_FREE_GB = 1.5                    # about what the 1B model needs; use 2.5 for the 3B model


def report(ok, name, detail=""):
    print(("[ OK ]  " if ok else "[FAIL]  ") + name + ((" - " + detail) if detail else ""))


def model_name(m):
    return getattr(m, "model", None) or (m.get("name") if isinstance(m, dict) else "")


# 1. Internet
try:
    socket.create_connection(("1.1.1.1", 53), timeout=3).close()
    report(True, "Internet")
except OSError as error:
    report(False, "Internet", str(error))

# 2. Gemini key and model
client = None
key = os.environ.get("GEMINI_API_KEY")
if not key:
    report(False, "Gemini key", "GEMINI_API_KEY is not set in this window. Open a new Command Prompt.")
else:
    try:
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=key)
        reply = client.models.generate_content(model=GEMINI_MODEL, contents="Reply with the word ok.")
        report(True, "Gemini answers", (reply.text or "").strip()[:40])
    except Exception as error:
        client = None
        report(False, "Gemini answers", str(error)[:1500])

# 3. Gemini with the extra tools (the most likely thing to break after an update)
if client is not None:
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import jarvis_extra_pt2 as extra
        try:
            thinking = types.ThinkingConfig(thinking_level="low")
        except Exception:
            thinking = None              # old library: run: python -m pip install --upgrade google-genai
        config = types.GenerateContentConfig(
            tools=extra.TOOLS,
            thinking_config=thinking,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )
        reply = client.models.generate_content(
            model=GEMINI_MODEL, contents="How is the weather in Nairobi?", config=config)
        calls = [fc.name for fc in (reply.function_calls or [])]
        report(True, "Gemini accepts the extra tools", "it asked for: " + (", ".join(calls) or "nothing"))
    except Exception as error:
        report(False, "Gemini accepts the extra tools", str(error)[:1500])

# 4. OpenRouter (optional backup)
if os.environ.get("OPENROUTER_API_KEY"):
    try:
        from openai import OpenAI
        router = OpenAI(base_url="https://openrouter.ai/api/v1",
                        api_key=os.environ["OPENROUTER_API_KEY"], timeout=20, max_retries=0)
        reply = router.chat.completions.create(
            model="openrouter/free", messages=[{"role": "user", "content": "Reply with the word ok."}])
        report(True, "OpenRouter free", "answered with " + str(reply.model))
    except Exception as error:
        report(False, "OpenRouter free", str(error)[:1500])
else:
    print("[ -- ]  OpenRouter free - skipped (no OPENROUTER_API_KEY, which is fine)")

# 5. Local model through Ollama
try:
    import ollama
    names = [model_name(m) for m in ollama.list().models]
    report(True, "Ollama is running", "models: " + (", ".join(names) or "none"))
    if not any(n == LOCAL_MODEL or n.startswith(LOCAL_MODEL + ":") for n in names):
        report(False, "Local model " + LOCAL_MODEL, "not downloaded. Run: ollama pull " + LOCAL_MODEL)
    else:
        reply = ollama.chat(model=LOCAL_MODEL, messages=[{"role": "user", "content": "Reply with the word ok."}],
                            options={"num_predict": 8})
        report(True, "Local model answers", reply["message"]["content"].strip()[:40])
except Exception as error:
    report(False, "Local model", str(error)[:1500])

# 6. Free memory
try:
    import psutil
    free = psutil.virtual_memory().available / 1e9
    report(free > MIN_FREE_GB, "Free memory", f"{free:.1f} GB free (the local model needs about {MIN_FREE_GB} GB)")
except ImportError:
    print("[ -- ]  Free memory - skipped (run: python -m pip install psutil)")