# jarvis_config.example.py - copy this file to jarvis_config.py and change what you want.
# Anything you set in jarvis_config.py replaces the default. Settings you change in the HUD settings panel are
# saved separately and win over this file.
# NEVER put API keys here. Use the API KEYS window in the HUD settings (it uses your system's credential store),
# or environment variables. NEVER share or commit jarvis_config.py.

# --- Identity ---
ADDRESS = "sir"                        # how Jarvis greets you
USER_LABEL = "YOUR NAME"               # the name in the HUD header
# AGENT_NAME = "Jarvis"
# CALL_NAMES = ["jarvis", "jarvas", "jervis"]   # words that count as calling it (add spellings it mishears)
# CALL_REPLY = "Yes sir."

# --- Window ---
# UI_ENGINE = "html"                   # "html" (the HUD) or "classic" (Tkinter)
# UI_THEME = "dark"                    # dark or light
# UI_ACCENT = "BLUE"                   # BLUE, GREEN, AMBER, PURPLE or RED

# --- Brains ---
# BRAIN_ORDER = ["anthropic", "gemini", "groq", "cerebras", "mistral", "nvidia", "openrouter"]
# STICKY_BRAIN = True                  # keep using the brain that answered last
# STICKY_BRAIN_MINUTES = 60            # then try the first brain again (0 = only when the current one fails)
# GEMINI_MODELS = ["gemini-3.8-flash", "gemini-3.7-flash"]
# GEMINI_THINKING = "low"
# THINK_HARDER_LEVEL = "high"
# GEMINI_DAILY_LIMIT = 20
# ANTHROPIC_ENABLED = True             # used only when ANTHROPIC_API_KEY is set
# ANTHROPIC_MODEL = "claude-sonnet-5-5"
# ANTHROPIC_DAILY_TOKEN_LIMIT = 200000 # your own daily cap, to protect your credit
# GROQ_MODEL = "openai/gpt-oss-120b"
# CEREBRAS_MODEL = "gpt-oss-120b"
# MISTRAL_MODEL = "mistral-small-latest"
# NVIDIA_MODEL = "openai/gpt-oss-20b"
# OPENROUTER_MODEL = "openrouter/free"
# LOCAL_MODEL = "llama3.2:1b"
# LOCAL_MODEL_MODE = "ask"             # when the online brains fail: "ask" (a pop-up), "auto" or "never"
# LOCAL_KEEP_ALIVE = "10m"
# PRELOAD_LOCAL = False

# --- Speed and behaviour ---
# PRELOAD_WHISPER = True
# AUTO_RESTART = True
# NEW_INPUT_MODE = "merge"             # "merge" or "wait"
# MAX_ROUNDS = 8
# SOUNDS = True
# STREAM_TEXT = True                   # show the answer while it is being written
# STREAM_REPLIES = True                # speak while the answer is being written

# --- Chats and memory ---
# MAX_HISTORY = 40
# KEEP_RECENT = 16
# AUTO_SUMMARISE = True
# RECENT_CHATS_IN_PROMPT = 4

# --- Search by meaning ---
# SEMANTIC_ENABLED = True
# SEMANTIC_AUTO_INDEX = False          # builds the index in the background (uses about 500 MB of memory)
# SEMANTIC_FOLDERS = []                # more folders to search (they must also be on the access list)
# SEMANTIC_MODEL = "all-MiniLM-L6-v2"

# --- Safety ---
# CONFIRM_ONLINE_AFTER_FILE_READS = True
# REMOTE_TOOLS = {"web_search", "get_weather", "get_news", "system_info"}   # the only tools Telegram and tasks can use
# WEB_REQUEST_ALLOW = []               # sites where GET requests need no approval
# BROWSER_ALLOW = []                   # sites the live browser may open without asking
# CODE_TIMEOUT = 10                    # seconds a run_python script may take
# CODE_MEMORY_MB = 600                 # memory a run_python script may use

# --- Automation ---
# PLUGINS_ENABLED = True
# ALERTS_ENABLED = True
# ALERTS_TO_PHONE = False
# TASKS_ENABLED = True
# TASKS_TO_PHONE = True
# MAX_TASK_RUNS_PER_DAY = 20
# WAKE_WORD = False

# --- Places and search ---
# HOME_PLACE = ""                      # your town, so the weather works without naming a place
# SEARCH_BACKENDS = "yahoo, google"
# NEWS_EDITION = {"hl": "en-US", "gl": "US", "ceid": "US:en"}

# --- Voice ---
# PIPER_EXE = r"C:\path\to\piper\piper.exe"
# PIPER_VOICE = r"C:\path\to\piper\voices\en_US-ryan-medium.onnx"
# PIPER_SPEED = 1.0                    # below 1 is faster
# SPEAK_MAX_CHARS = 600
# WINDOWS_VOICE = ""
# WINDOWS_RATE = 0
# WINDOWS_VOLUME = 100
# VOICE = "en-us"                      # Linux voice
# SPEECH_SPEED = 165                   # Linux words per minute

# --- Telegram ---
# TELEGRAM_ENABLED = False
# TELEGRAM_ALLOWED = []                # your Telegram user id (the HUD shows it when you first message the bot)
# TELEGRAM_MAX_PER_HOUR = 30
# TELEGRAM_TYPING = True
