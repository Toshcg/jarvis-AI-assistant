"""jarvis_telegram.py - lets you message Jarvis from Telegram, using Telegram's official bot interface.
It asks Telegram for new messages (long polling), so it needs no tunnel and no public address.
Keep it in the same folder as jarvis.py. It only starts if TELEGRAM_ENABLED is True."""
import collections
import json
import os
import threading
import time
import urllib.error
import urllib.request


BROADCAST = None                          # set while the bot runs: sends a message to the allowed users


def start(allowed, per_hour, typing, note_unknown, poll_seconds, answer, status, reset, note):
    """Start listening for Telegram messages. Returns True if it started."""
    global BROADCAST
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        note("Telegram bot is off: TELEGRAM_BOT_TOKEN is not set.")
        return False
    allowed_ids = {int(x) for x in allowed}
    base = f"https://api.telegram.org/bot{token}/"        # never print this, it contains the token

    def call(method, payload=None, timeout=20):
        data = json.dumps(payload or {}).encode("utf-8")
        request = urllib.request.Request(base + method, data=data, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))

    try:
        me = call("getMe")["result"]
        call("deleteWebhook", {"drop_pending_updates": False})   # polling cannot work while a webhook is set
    except urllib.error.HTTPError as error:
        note("Telegram bot is off: Telegram rejected the token." if error.code == 401
             else f"Telegram bot is off: HTTP error {error.code}.")
        return False
    except Exception:
        note("Telegram bot is off: could not reach Telegram. Check your internet.")
        return False

    recent = collections.defaultdict(list)        # user id -> times of recent messages
    told = {}                                     # stranger id -> when it was last mentioned
    lock = threading.Lock()                       # one question at a time

    def send(chat_id, text):
        text = text or "(no answer)"
        for i in range(0, len(text), 4000):       # Telegram messages are limited to 4096 characters
            call("sendMessage", {"chat_id": chat_id, "text": text[i:i + 4000]})

    def keep_typing(chat_id, stop):
        while not stop.is_set():
            try:
                call("sendChatAction", {"chat_id": chat_id, "action": "typing"})
            except Exception:
                pass
            stop.wait(4)

    def handle(chat_id, user_id, text):
        try:
            now = time.time()
            recent[user_id] = [t for t in recent[user_id] if now - t < 3600]
            if len(recent[user_id]) >= per_hour:
                send(chat_id, "Hourly limit reached. Try again later.")
                return
            recent[user_id].append(now)
            command = text.split()[0].lower().split("@")[0] if text.startswith("/") else ""
            if command in ("/start", "/help"):
                send(chat_id, "Send me any question. Commands: /status shows my brains, /reset clears this conversation.")
            elif command == "/status":
                send(chat_id, status())
            elif command == "/reset":
                reset(str(user_id))
                send(chat_id, "Conversation cleared.")
            else:
                stop = threading.Event()
                if typing:
                    threading.Thread(target=keep_typing, args=(chat_id, stop), daemon=True).start()
                try:
                    with lock:
                        reply = answer(str(user_id), text)
                finally:
                    stop.set()
                send(chat_id, reply)
        except Exception as error:
            note(f"Telegram bot error: {error}")

    def listen():
        offset = None
        warned = False
        while True:
            try:
                payload = {"timeout": poll_seconds, "allowed_updates": ["message"]}
                if offset is not None:
                    payload["offset"] = offset
                updates = call("getUpdates", payload, timeout=poll_seconds + 15)["result"]
            except urllib.error.HTTPError as error:
                if error.code == 401:
                    note("Telegram bot stopped: Telegram rejected the token.")
                    return
                if error.code == 409 and not warned:
                    warned = True
                    note("Telegram bot: another program is using this bot's token. Close it, or wait.")
                time.sleep(10)
                continue
            except Exception:
                time.sleep(5)                     # no internet for a moment: try again
                continue
            warned = False
            for update in updates:
                offset = update["update_id"] + 1
                message = update.get("message") or {}
                user_id = (message.get("from") or {}).get("id")
                chat = message.get("chat") or {}
                text = (message.get("text") or "").strip()
                if user_id is None or chat.get("type") != "private" or not text:
                    continue
                if user_id not in allowed_ids:
                    if note_unknown and time.time() - told.get(user_id, 0) > 3600:
                        told[user_id] = time.time()
                        note(f"Telegram: ignored a message from user id {user_id}. "
                             f"If that is you, add {user_id} to TELEGRAM_ALLOWED.")
                    continue                      # strangers get no answer
                threading.Thread(target=handle, args=(chat["id"], user_id, text), daemon=True).start()

    def broadcast(text):
        for uid in allowed_ids:
            try:
                send(uid, text)
            except Exception:
                pass

    BROADCAST = broadcast
    threading.Thread(target=listen, daemon=True).start()
    note(f"Telegram bot @{me.get('username', '')} is listening. Open it in Telegram and send a message.")
    return True