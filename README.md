# Jarvis: Personal AI Desktop and Telegram Assistant

> **Status:** Active development | **Platform:** Windows and Linux (macOS experimental, untested) | **Language:** Python

Jarvis is a personal AI assistant written in Python. Talk to it or type to it in a glowing sci-fi HUD window, or message it from your phone over Telegram. It answers on screen and out loud, and it acts on your computer through **70 built-in tools**, with a manual **Allow** click required for anything risky.

<img width="1310" height="736" alt="image_6e038a" src="https://github.com/user-attachments/assets/d2ea7744-3deb-484f-8057-9ef80f6970fd" />


---

## Key Features

### Many brains, with automatic fallback
Jarvis can use several AI services and moves to the next one when a brain fails or reaches its limit:
* **Anthropic (Claude):** the main brain once you add a paid API key. A daily token cap protects your credit.
* **Google Gemini:** fast reasoning and full tool calling. Several models can be listed.
* **Free brains:** Groq, Cerebras, Mistral and NVIDIA, each used only if you add its key. OpenRouter's free router is also supported.
* **Ollama (local, offline):** started only when you allow it, through a pop-up. A **Local only** switch keeps everything on your computer.
* **Sticky brain:** each request starts with the brain that answered last, and goes back to the first brain only when the current one fails or hits its limit.
* **You set the order** (`BRAIN_ORDER`). Free services change their limits and model names often, so `brains_check.py` tests each brain and lists its models.

### HUD interface (HTML and CSS)
* A live HUD built with HTML and CSS, run through [pywebview](https://pywebview.flowrl.com/). The page calls Python directly, so no web server is needed.
* A glowing, animated **sphere** that reacts to listening, thinking and speaking, with the terminal output and every error scrolling faintly behind it.
* **Real-time panels:** CPU performance (including live CPU speed), memory, storage, Wi-Fi and Ethernet, and the status, response time and daily request count of every brain.
* **Brain usage and limits** window, an editable **settings panel**, and an **API keys** window.
* The answer appears in the output panel while it is still being written.
* Dark and light themes, five accent colours, and a compact layout for small screens. A classic `customtkinter` window is the automatic fallback.

### Voice
* Speech to text with OpenAI Whisper, run locally.
* Text to speech with Piper, kept running with its voice loaded and spoken sentence by sentence, starting while Gemini or Claude is still writing. Native Windows and Linux voices are the fallback.
* A **voice speed** slider and a **STOP VOICE** button in the HUD.
* An optional hands-free **wake word** ("Jarvis"), off by default. Audio is processed only on your computer.

### 70 built-in tools
| Group | Tools |
|---|---|
| **Files and disks (13)** | list, find, search inside files, read, write, make folders, move, copy, delete to a recoverable trash, list and restore earlier versions, show changes |
| **Documents, memory and chats (7)** | read PDF, Word, Excel, CSV and text; search your notes; remember and forget facts; search past chats; **search by meaning** |
| **Web (6)** | web search, open and read pages, weather, news, fact checks with Google Search sources, controlled HTTP and API requests |
| **Live browser (5)** | a visible browser that keeps your logins; read pages, click and type, each with approval |
| **Productivity and drafts (8)** | spoken reminders, clipboard, email drafts, calendar (.ics) files, WhatsApp Web drafts |
| **Screen, camera and images (4)** | screenshots, screen and image analysis, webcam photos |
| **System and apps (5)** | system info, approved apps, allowlisted network commands, activity log, **security check** |
| **Code, data and devices (6)** | approval-gated Python scripts with plain-English summaries, SQLite databases, serial devices such as Arduino |
| **Automation (7)** | scheduled tasks, folder watching, plugin list |
| **Active window (2)** | name the window you were using; capture only that window and ask about it |
| **Security lab and notes (4)** | Nmap scans of your own lab, packet capture and login log summaries, Obsidian notes |
| **Desktop controls (3)** | volume, screen brightness, Wi-Fi on and off |

### Desktop copilot (v5)
* **System tray:** closing the window hides Jarvis in the tray, where it keeps running. The tray menu can open it, start it at login or quit.
* **Quick bar:** press `Ctrl+Shift+J` for a small command bar over other apps, with text and voice input, **Esc** to close and **Expand** for the full HUD. Its opacity is a setting (Windows).
* **Screen help:** "explain this error" captures only the window you were using, after you allow it.
* **Vision fallback:** pictures go to Gemini, then Claude, Groq and OpenRouter, using whichever has a key and answers.
* **Smaller tool sets for the local model:** each request offers it only the tools that match, at most 8.

### Memory and learning
* **Saved chats** with automatic summaries, a Past chats window, and keyword and **meaning-based search** across old conversations and your notes (the meaning search runs on your computer).
* **Learn from this chat:** Jarvis proposes lasting facts and you tick the ones to keep.
* **Think harder** switch for deeper reasoning, and **fact checking** with sources.
* **File version history:** every overwrite keeps the earlier copy, with tools to compare and restore.

### Autonomy and automation
* **Scheduled tasks** in plain English ("every day at 8:00, give me a briefing"), delivered to the window and to your phone.
* **Alerts** for low battery, a busy CPU, a full disk or memory, internet lost or back, and AI usage limits.
* **Folder watching** with optional summaries of new files.
* **Plugins:** drop a Python file into the `plugins` folder to add tools. Each new or changed plugin needs your approval first.

### Telegram remote control
An optional polling bot lets approved user IDs message Jarvis from a phone. Remote requests and scheduled tasks are limited to a short safe tool list (web search, weather, news, system info) and never show pop-ups. Commands: `/help`, `/status`, `/reset`.

---

## Security and Privacy Design

* **Approval pop-ups:** writing, moving, copying or deleting files, running scripts or commands, clipboard access, uploads, web requests, browser clicks and typing, loading plugins, and starting the local model all need a manual **Allow**. A script's pop-up starts with what it does in plain words and an automatic risk check, with the full code behind a button.
* **Access list:** file tools only reach the drives, folders and files you grant (read-only by default). Deleted files go to a recoverable `_jarvis_trash` folder.
* **Blocklist:** system folders, credential folders (`.ssh`, `.aws`, `.gnupg`), `.env` files, key files and Jarvis's own source and config files are always blocked.
* **Keys stay out of files:** API keys live in your system's credential store (Windows Credential Manager, macOS Keychain or the Linux key store). Anything that looks like a key is hidden from tool results, logs and the HUD.
* **Local only mode** keeps prompts and file contents on your machine. After Jarvis reads files outside its own folder, web lookups ask for approval and show exactly what would be sent.
* **Web requests** block addresses on your own network and never follow redirects automatically. **The live browser** asks once per website, then before every click and typed text, and never types into password fields.
* **Telegram and scheduled tasks** use only the short remote tool list. Only the user IDs you list are answered.
* **Script limits:** `run_python` has a memory cap and, on Windows, cannot start other programs. It is **not** a full sandbox: a script can still read your files and use the internet, so read the summary and the warnings.
* **Screen captures** are uploaded to the AI service that answers, and a copy is kept in `agent_files/screenshots`.
* **Lab and desktop tools** ask before acting. Nmap only reaches addresses in `LAB_TARGETS` (your own computer by default), at most a /24. Only scan systems you are allowed to test.
* **Security check:** ask Jarvis to run one. It reports administrator rights, plain-text keys, risky remote tools and Git mistakes. It changes nothing.
* Free AI tiers often use your prompts to improve their models. Use Local only for private work.
* Known issue: Local only does not yet block image uploads. Click Deny on screen or image prompts if you want nothing sent.
---

## Project Structure

* `jarvis.py`: core engine, brain routing, request queue and tools.
* `jarvis_web.py` and `jarvis_hud.html`: the HTML HUD window.
* `jarvis_ui.py` and `jarvis_dialogs.py`: the classic Tkinter window (fallback).
* `jarvis_monitor.py`: live CPU, memory, storage and network numbers.
* `jarvis_speech.py`: fast, sentence-by-sentence speech with Piper.
* `jarvis_brains.py`: Anthropic and the free OpenAI-compatible brains. `jarvis_usage.py`: request and token counters.
* `jarvis_access.py`: access list, blocklist, file tools and version history.
* `jarvis_extra_pt2.py`: 20 productivity, document, web and system tools.
* `jarvis_memory.py` and `jarvis_semantic.py`: saved chats and meaning search.
* `jarvis_tools_b.py`: web requests, databases, serial devices, Python scripts and the live browser.
* `jarvis_plugins.py` and `plugins/`: the plugin loader and your plugins.
* `jarvis_background.py` and `jarvis_senses.py`: tasks, alerts, folder watching, webcam and wake word.
* `jarvis_settings.py` and `jarvis_secrets.py`: the settings panel and the key store.
* `jarvis_telegram.py`: the Telegram bot.
* `jarvis_os.py`, `jarvis_tray.py` and `jarvis_quickbar.py`: start at login, the tray icon and the quick bar.
* `jarvis_screen.py` and `jarvis_vision.py`: active-window capture and the vision fallback.
* `jarvis_agents.py`: tool sets for the local model. `jarvis_lab.py`: lab, Obsidian and desktop tools.
* `jarvis_config.example.py`: copy it to `jarvis_config.py` for your own settings.
* `check_install.py`, `brains_check.py`, `extract_jarvis.py`: helper scripts. See `DEVELOPMENT.md`.


---

## Quick Start (Windows)

```bash
git clone https://github.com/Toshcg/jarvis-AI-assistant.git
cd jarvis-AI-assistant
python -m pip install -r requirements.txt
python -m playwright install chromium
python check_install.py
```
Optional extras (classic window, Claude, meaning search, serial devices, webcam):
```bash
python -m pip install -r requirements-optional.txt
```
For the New features:
```bash
python -m pip install pystray pillow pynput mss keyring
python -m pip install pycaw comtypes
```
The second line is for volume control on Windows. Install [Nmap](https://nmap.org) and [Wireshark](https://www.wireshark.org) (for `tshark`) if you want the lab tools. On Kali: `sudo apt install xdotool nmap tshark brightnessctl`.

*(Optional, for offline AI)* Install [Ollama](https://ollama.com) and run `ollama pull llama3.2:1b`.

### macOS 
Nothing has been tested on a Mac yet, so expect errors and please report them.
```bash
git clone https://github.com/Toshcg/jarvis-AI-assistant.git
cd jarvis-AI-assistant
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-optional.txt
cp jarvis_config.example.py jarvis_config.py
python3 jarvis.py
```
* In **System Settings > Privacy & Security**, allow Microphone, Accessibility, Screen Recording and Automation for Terminal or Python when asked.
* The `Cmd+Shift+J` hotkey is off by default because it can crash on some Macs. Turn it on with `MAC_HOTKEY = True`, or open the quick bar from the menu bar icon.
* Brightness control needs `brew install brightness` and may not work on every screen. Quick bar opacity is Windows only.
* The memory cap and child-program blocking for Python scripts are Windows only, so read a script before approving it.
* If it fails to start, try `python3 jarvis.py --no-tray`.

### Add your keys
Start Jarvis, click **API KEYS** next to **BRAIN USAGE & LIMITS**, paste each key, save and restart Jarvis. Keys are saved in your system's credential store. You can also use environment variables:

* **Google Gemini** (the usual main free brain): a free key at [Google AI Studio](https://aistudio.google.com/apikey), saved as `GEMINI_API_KEY`.
* **Anthropic**: an API key with credit from the Anthropic console, saved as `ANTHROPIC_API_KEY`.
* **Free extras:** `GROQ_API_KEY`, `CEREBRAS_API_KEY`, `MISTRAL_API_KEY`, `NVIDIA_API_KEY`, `OPENROUTER_API_KEY`.
* **Telegram bot token:** `TELEGRAM_BOT_TOKEN`, from BotFather.

```cmd
setx GEMINI_API_KEY "your-gemini-key"
```
Open a new terminal after setting variables.

### Run
```cmd
python jarvis.py
```
`python jarvis.py --tray` starts hidden in the tray, and `--no-tray` turns the tray off. If something goes wrong, run `python check_install.py`, then `python brains_check.py`. On Linux, pywebview needs a GTK or Qt web engine (see its installation guide), or set `UI_ENGINE = "classic"`.

---

## Configuration

Copy `jarvis_config.example.py` to `jarvis_config.py`, or use the settings panel in the HUD (the gear icon). Settings saved in the panel win over the file.

Optional v5 settings for `jarvis_config.py`:
```python
QUICKBAR_OPACITY = 0.92              # 0.3 to 1.0, also in the settings panel
LAB_TARGETS = ["127.0.0.1"]          # lab addresses Nmap may scan
OBSIDIAN_VAULT = r"C:\path\to\your\vault"
```

## Telegram Setup

1. In Telegram, open **BotFather**, send `/newbot` and copy the token.
2. Save it under API KEYS (or as `TELEGRAM_BOT_TOKEN`), then set `TELEGRAM_ENABLED = True` in `jarvis_config.py`.
3. Start Jarvis and message your bot once. A note in the Jarvis window shows your user ID.
4. Put that ID in `TELEGRAM_ALLOWED` and restart. Strangers get no reply.

Bot chats are not end-to-end encrypted, so never send secrets.

---

## Testing Status

Jarvis is built and tested by one person on a Windows 11 laptop with 8 GB of RAM. The core assistant, the HUD, the tools, the extra brains, and meaning search have been in regular use. The Telegram bot, scheduled tasks, the webcam, the wake word and the Linux build are newer and less tested. The v5 features are new: the tray, quick bar and screen help have been tried on Windows, the lab and desktop tools have had little testing, and none of v5 has been tested on Linux yet. Please report problems in the Issues tab.

---

## Roadmap

* **macOS testing** on real hardware.
* **Kali Linux testing** of the v5 features on real hardware.
* **Standalone packaging:** a one-click installer for Windows and Linux.
* **Guest mode:** a restricted profile so another person can use Jarvis without reaching private files.
* **A fine-tuned small local model** trained on your own examples.
* **A real sandbox** for code execution, and a more reliable wake word.

---

## Support and Feedback

Found a bug, hit a setup issue, or have a suggestion? Open a ticket in the [Issues](../../issues) tab of this repository.
