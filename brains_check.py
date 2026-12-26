"""brains_check.py - tests each extra brain that has a key: lists some of its models and sends one tiny question.
Run it from the Jarvis folder with: python brains_check.py"""
import os

from jarvis_brains import PROVIDERS

for key, (title, url, env, setting, default) in PROVIDERS.items():
    if not os.environ.get(env):
        print(f"{title}: no key ({env} is not set)")
        continue
    from openai import OpenAI
    client = OpenAI(base_url=url, api_key=os.environ[env], timeout=30, max_retries=0)
    try:
        names = sorted(m.id for m in client.models.list().data)
        print(f"{title}: {len(names)} models, for example: {', '.join(names[:25])}")
    except Exception as error:
        print(f"{title}: could not list models ({str(error)[:160]})")
    try:
        reply = client.chat.completions.create(model=default, max_tokens=20,
                                               messages=[{"role": "user", "content": "Say OK."}])
        print(f"{title}: the model {default} answered: {reply.choices[0].message.content}")
    except Exception as error:
        print(f"{title}: the model {default} failed ({str(error)[:160]}). Pick another model name from the list.")

if os.environ.get("ANTHROPIC_API_KEY"):
    try:
        import anthropic
        client = anthropic.Anthropic(timeout=30, max_retries=0)
        reply = client.messages.create(model="claude-haiku-5-5", max_tokens=20,
                                       messages=[{"role": "user", "content": "Say OK."}])
        print("ANTHROPIC: answered:", reply.content[0].text)
    except Exception as error:
        print("ANTHROPIC: failed (" + str(error)[:160] + ")")
else:
    print("ANTHROPIC: no key (ANTHROPIC_API_KEY is not set)")