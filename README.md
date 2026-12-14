# Jarvis: Personal AI Desktop and Telegram Assistant

> **Status:** Active development | **Version:** v4 | **Platform:** Windows and Linux

Jarvis is a personal AI assistant for Windows and Linux, written in Python. Talk to it or type to it in a glowing sci-fi HUD window, or message it from your phone over Telegram. It answers on screen and out loud, and it acts on your computer through **59 built-in tools**, with a manual **Allow** click required for anything risky.

<img width="1310" height="736" alt="image_ff020058" src="https://github.com/user-attachments/assets/28db4e4b-3e89-46e2-9f23-816444a1dee6" />

## Table of Contents
* [Key Features](#key-features)
  * [Multi-brain AI with automatic fallback](#multi-brain-ai-with-automatic-fallback)
  * [HUD interface (HTML and CSS)](#hud-interface-html-and-css)
  * [Voice](#voice)
  * [59 built-in tools](#59-built-in-tools)
  * [Memory and learning](#memory-and-learning)
  * [Autonomy and automation](#autonomy-and-automation)
  * [Telegram remote control](#telegram-remote-control)
* [Security and Privacy Design](#security-and-privacy-design)
* [Project Structure](#project-structure)
* [Quick Start (Windows)](#quick-start-windows)
* [Configuration](#configuration)
* [Telegram Setup](#telegram-setup)
* [Testing Status](#testing-status)
* [Roadmap](#roadmap)
* [Support and Feedback](#support-and-feedback)
  
---

## Key Features

### Multi-brain AI with automatic fallback
Jarvis tries three AI backends in order, so it keeps working when one is unavailable or out of free quota:
1. **Google Gemini (primary, online):** fast reasoning and full tool calling. Several models can be listed and are tried in order.
2. **OpenRouter free router (backup, online):** takes over when Gemini fails or reaches its limit.
3. **Ollama (`llama3.2:1b`, local and offline):** runs on your machine for private work or when you have no internet.

If every brain fails for a reason that is *not* a usage limit, Jarvis restarts its connections and retries once. A **Local only** switch keeps everything on your computer.

### HUD interface (HTML and CSS)
* **Live HUD window** built with HTML and CSS and run through [pywebview](https://pywebview.flowrl.com/). The page calls Python directly, so no web server is needed.
* **Real-time panels:** CPU performance, memory, storage, Wi-Fi and Ethernet, plus live status and response time for each AI engine.
* **Animated radar core** that reacts to listening, thinking and speaking, and a command bar with a live voice waveform.
* Dark and light themes, five accent colours, and a compact layout for small screens.
* A classic `customtkinter` window is kept as an automatic fallback (`UI_ENGINE = "classic"`).

### Voice
* Speech to text with OpenAI Whisper, run locally.
* Text to speech with Piper, or the native Windows and Linux voices.
* Optional hands-free **wake word** (say "Jarvis"), off by default. Audio is processed only on your computer.

### 59 built-in tools
| Group | Tools |
|---|---|
| **Files and disks (13)** | list, find, search inside files, read, write, make folders, move, copy, delete to a recoverable trash, list and restore earlier versions, show changes |
| **Documents, memory and chats (6)** | read PDF, Word, Excel, CSV and text; search your notes; remember and forget facts; search past chats |
| **Web (6)** | web search, open and read pages, weather, news, fact checks with Google Search sources, controlled HTTP and API requests |
| **Live browser (5)** | a visible browser that keeps your logins; read pages, click and type, each with approval |
| **Productivity and drafts (8)** | spoken reminders, clipboard, email drafts, calendar (.ics) files, WhatsApp Web drafts |
| **Screen, camera and images (4)** | screenshots, screen and image analysis, webcam photos |
| **System and apps (4)** | system info, approved apps, allowlisted network commands, activity log |
| **Code, data and devices (6)** | approval-gated Python scripts, SQLite databases, serial devices such as Arduino |
| **Automation (7)** | scheduled tasks, folder watching, plugin list |

### Memory and learning
* **Saved chats** with automatic summaries, a Past chats window, and search across old conversations.
* **Learn from this chat:** Jarvis proposes lasting facts and you tick the ones to keep.
* **Think harder** switch for deeper reasoning, and **fact checking** with sources.
* **File version history:** every overwrite keeps the earlier copy, with tools to compare and restore.

### Autonomy and automation
* **Scheduled tasks** in plain English ("every day at 8:00, give me a briefing"), delivered to the window and to your phone.
* **Alerts** for low battery, a busy CPU, a full disk or memory, internet lost or back, and AI usage limits.
* **Folder watching** with optional summaries of new files.
* **Plugins:** drop a Python file into the `plugins` folder to add tools. Each new or changed plugin needs your approval first.

### Telegram remote control
An optional polling bot lets approved user IDs message Jarvis from a phone. Remote requests are limited to a short safe tool list (web search, weather, news, system info) and never show pop-ups. Commands: `/help`, `/status`, `/reset`.

---

## Security and Privacy Design

* **Approval pop-ups:** writing, moving, copying or deleting files, running scripts or commands, clipboard access, uploads, web requests, browser clicks and typing, and loading plugins all need a manual **Allow**.
* **Access list:** file tools only reach the drives, folders and files you grant (read-only by default). Deleted files go to a recoverable `_jarvis_trash` folder.
* **Blocklist:** system folders, credential folders (`.ssh`, `.aws`, `.gnupg`), `.env` files, key files and Jarvis's own source and config files are always blocked.
* **Local only mode:** keeps prompts and file contents on your machine.
* **Online guard:** after Jarvis reads files outside its own folder, web lookups ask for approval and show exactly what would be sent.
* **Web requests** block addresses on your own network, never follow redirects automatically, and keep secrets out of the AI (keys come from `JARVIS_API_*` environment variables).
* **Live browser:** asks once per website, then before every click and typed text, and never types into password fields.
* **Telegram and scheduled tasks** use only the short remote tool list. Only the user IDs you list are answered.
* **Honest limits:** `run_python` is not sandboxed (your approval after reading the code is the safety), and online brains see whatever you send them unless Local only is on.

---

## Project Structure

* `jarvis.py`: core engine, multi-brain routing, voice pipeline and request queue.
* `jarvis_web.py` and `jarvis_hud.html`: the HTML HUD window.
* `jarvis_ui.py` and `jarvis_dialogs.py`: the classic Tkinter window (fallback).
* `jarvis_monitor.py`: live CPU, memory, storage and network numbers.
* `jarvis_access.py`: access list, blocklist, file tools and version history.
* `jarvis_extra_pt2.py`: 20 productivity, document, web and system tools.
* `jarvis_memory.py`: saved chats, summaries, search and learning prompts.
* `jarvis_tools_b.py`: web requests, databases, serial devices, Python scripts and the live browser.
* `jarvis_plugins.py` and `plugins/`: the plugin loader and your plugins.
* `jarvis_background.py`: scheduled tasks, alerts and folder watching.
* `jarvis_senses.py`: webcam and wake word.
* `jarvis_telegram.py`: the Telegram bot.
* `jarvis_config.example.py`: your local preferences (copy it to `jarvis_config.py`).
* `jarvis_check.py` and other small helper scripts for testing keys, models and search.

> **Never commit** `jarvis_config.py`, `agent_files/`, or the folders `agent_browser_profile/` and `agent_whatsapp_profile/`. Jarvis also keeps private data in `~/.jarvis/`, outside the project.

---

## Quick Start (Windows)

### 1. Install dependencies
```bash
python -m pip install google-genai openai ollama playwright ddgs openai-whisper sounddevice numpy psutil pypdf python-docx openpyxl pyperclip mss pywebview customtkinter
python -m playwright install chromium
```
Optional extras:
```bash
python -m pip install pyserial opencv-python
```
`pyserial` is for serial devices and `opencv-python` is for the webcam. `customtkinter` is only needed for the classic window.

*(Optional, for offline AI)* Install [Ollama](https://ollama.com) and pull a small model:
```bash
ollama pull llama3.2:1b
```

### 2. Set environment variables (never paste keys into code)
* **Google Gemini API key (required):** create a free key at [Google AI Studio](https://aistudio.google.com/apikey).
* **OpenRouter API key (optional backup):** create a free key at [OpenRouter](https://openrouter.ai).
* **Telegram bot token (optional):** create a bot with BotFather in Telegram.

Windows:
```cmd
setx GEMINI_API_KEY "your-gemini-key"
setx OPENROUTER_API_KEY "your-openrouter-key"
setx TELEGRAM_BOT_TOKEN "your-bot-token"
```
macOS and Linux:
```bash
export GEMINI_API_KEY="your-gemini-key"
export OPENROUTER_API_KEY="your-openrouter-key"
export TELEGRAM_BOT_TOKEN="your-bot-token"
```
Open a new terminal after setting variables.

### 3. Run Jarvis
Keep every project file in the same folder, then open a new Command Prompt there:
```cmd
python jarvis.py
```
If something goes wrong, run `python jarvis_check.py` first. It tests your internet, keys, local model and free memory.

On Linux, pywebview needs a GTK or Qt web engine (see its installation guide), or set `UI_ENGINE = "classic"`.

---

## Configuration

Copy `jarvis_config.example.py` to `jarvis_config.py`. Anything you set there replaces the default. Some useful settings:

```python
ADDRESS = "sir"                  # how Jarvis greets you
USER_LABEL = "YOURNAME"          # the name shown in the HUD header
UI_ENGINE = "html"               # "html" (HUD) or "classic" (Tkinter)
GEMINI_MODELS = ["gemini-3.8-flash", "gemini-3.7-flash"]
LOCAL_MODEL = "llama3.2:1b"
WAKE_WORD = False                # True turns the wake word on at start
WEB_REQUEST_ALLOW = []           # sites where GET requests need no approval
TELEGRAM_ENABLED = False
TELEGRAM_ALLOWED = []            # your Telegram user ID
```

## Telegram Setup

1. In Telegram, open **BotFather**, send `/newbot` and copy the token.
2. Save it as `TELEGRAM_BOT_TOKEN`, then set `TELEGRAM_ENABLED = True` in `jarvis_config.py`.
3. Start Jarvis and message your bot once. A note in the Jarvis window shows your user ID.
4. Put that ID in `TELEGRAM_ALLOWED` and restart. Strangers get no reply.

Bot chats are not end-to-end encrypted, so never send secrets.

---

## Testing Status

The core assistant, the HUD window and the Phase B tools are in regular use on Windows 11. The Telegram bot, the memory features (saved chats, learning, version history), the Phase C automation (scheduled tasks, alerts, folder watching, webcam, wake word) and the Linux build are newer and less tested. Please report problems in the Issues tab.

---

## Roadmap

* **Standalone packaging:** a one-click installer for Windows and Linux.
* **Guest mode:** a restricted profile so another person can use Jarvis without reaching private files.
* **Fine-tuned small local model** trained on your own examples.
* **Sandboxed code execution** to go beyond approval-only scripts.
* **A more reliable wake word** and Linux polish.

---

## Support and Feedback

Found a bug, hit a setup issue, or have a suggestion?

* **Report an issue:** open a ticket in the [Issues](../../issues) tab of this repository.
* **GitHub profile:** see more projects on my [GitHub profile](https://github.com).
