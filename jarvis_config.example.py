# Copy this file to jarvis_config.py and customize your personal settings.
# or simply rename it to jarvis_config.py and edit your settings or customize.

# Identity & Wake Words
AGENT_NAME = "Jarvis"
ADDRESS = "sir"
CALL_NAMES = ["Jarvis", "jarvas", "jervis"]
CALL_REPLY = "Yes sir."

# AI Models
GEMINI_MODELS = ["gemini-3.8-flash", "gemini-3.7-flash"]
GEMINI_THINKING = "low"
OPENROUTER_MODEL = "openrouter/free"
LOCAL_MODEL = "llama3.2:1b"

# Performance & Behavior
PRELOAD_WHISPER = True
PRELOAD_LOCAL = False
LOCAL_KEEP_ALIVE = "10m"
AUTO_RESTART = True
NEW_INPUT_MODE = "merge"
MAX_ROUNDS = 8
SOUNDS = True
CONFIRM_ONLINE_AFTER_FILE_READS = True

# Location, Search & News
HOME_PLACE = ""          # e.g. "Nairobi" or your town for default weather
SEARCH_BACKENDS = ["yahoo", "google"]
NEWS_EDITION = "US"      # Set your country code

# Voice Settings (Optional Piper TTS)
PIPER_EXE = ""           # Path to piper.exe or piper binary
PIPER_VOICE = ""         # Path to .onnx voice model

# Telegram Bot (Optional)
TELEGRAM_ENABLED = False
TELEGRAM_ALLOWED = []    # Add your numeric Telegram user ID here, e.g. [123456789]
TELEGRAM_MAX_PER_HOUR = 30
TELEGRAM_TYPING = True
TELEGRAM_NOTE_UNKNOWN = True
TELEGRAM_POLL_SECONDS = 50
REMOTE_TOOLS = {"web_search", "get_weather", "get_news", "system_info"}

