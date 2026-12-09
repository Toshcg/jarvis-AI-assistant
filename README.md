# Jarvis — Personal AI Desktop & Telegram Assistant

> **Status:** Active Development | **Version:** v3.0 | **Platform:** Windows & Linux



Jarvis is a personal AI assistant for Windows and Linux built in Python. You can interact with it by voice or text through a desktop interface—or message it remotely via Telegram. It answers both on screen and out loud, and can safely act on your computer using 34 built-in tools.

---

## Key Features

### Multi-Brain AI Fallback Architecture
Jarvis routes requests through three AI backends in order of capability, ensuring reliability and offline support:
1. **Google Gemini (Primary, Online):** Fast reasoning and full tool-calling support.
2. **OpenRouter Free Router (Backup, Online):** Automatic fallback when primary quota limits are reached.
3. **Ollama (`llama3.2:1b`, Local/Offline):** Runs completely offline for private tasks or when disconnected.

### 34 Built-In Tools
* **File & Document Management (12 tools):** List, search, read, write, organize, copy, move, and delete files; extract text from PDF, Word (`.docx`), Excel (`.xlsx`), CSV, and plain text documents.
* **Web, Weather & News (6 tools):** Search the web (Yahoo/Google), open web pages via Playwright, check 3-day weather forecasts (Open-Meteo), and fetch top news.
* **Productivity & Drafts (7 tools):** Set spoken reminders, manage long-term memory, read/write the clipboard, draft emails, generate `.ics` calendar events, and prepare WhatsApp Web message drafts.
* **Screen, System & Diagnostics (9 tools):** Take and analyze screenshots, inspect system hardware stats, launch approved apps, run allowlisted network commands (`ping`, `nslookup`, `tracert`), and view tool activity logs.

### Voice & Interactive Desktop UI
* **Speech-to-Text & Text-to-Speech:** Uses OpenAI Whisper for offline voice input and Piper (or native Windows/Linux speech engines) for spoken replies.
* **Live Visual Status:** Built with `customtkinter`, featuring an animated status orb (idle, listening, thinking, speaking), brain health indicators, quick-action buttons, and live input interruption.
* **Telegram Remote Control:** Optional polling bot integration allowing authorized user IDs to run safe remote queries (`/help`, `/status`, `/reset`, web search, weather, news, system info) from a phone.

---

## Security & Privacy Design

Jarvis is built with strict guardrails to prevent unintended actions or data leaks:
* **Explicit Approval Pop-Ups:** Risky actions—including writing, moving, copying, or deleting files, running commands, reading the clipboard, or uploading screenshots—require a manual **Allow** click before execution.
* **Granular Access Control:** File tools can only access drives and folders explicitly granted in the access list (defaulting to read-only). Deleted files are moved to a recoverable `_jarvis_trash` folder rather than permanently erased.
* **Hardcoded Blocklist:** System directories (`Windows`, `Program Files`, `/etc`, `/root`), credential folders (`.ssh`, `.aws`, `.gnupg`), `.env` files, and Jarvis's own source/config files are permanently blocked.
* **Local-Only Privacy Mode:** A one-click toggle forces all processing onto the local Ollama model so no file contents or prompts leave your machine.

---

## Project Structure

* `jarvis.py` — Core engine, multi-brain routing, voice pipeline, and request queue.
* `jarvis_ui.py` — Desktop GUI built with `customtkinter`.
* `jarvis_access.py` — Access list enforcement, blocklist rules, and file-system tools.
* `jarvis_extra_pt2.py` — Extended suite of 20 productivity, web, document, and system tools.
* `jarvis_telegram.py` — Remote Telegram bot interface.
* `jarvis_config.example.py` — Local user preferences and overrides(Rename it to `jarvis_config.py`).

---

## Quick Start (Windows)

### 1. Install Dependencies
```bash
python -m pip install google-genai openai ollama playwright ddgs openai-whisper sounddevice numpy customtkinter psutil pypdf python-docx openpyxl pyperclip mss
python -m playwright install chromium
```
*(Optional for offline AI)* Install [Ollama](https://ollama.com) and pull a lightweight local model:
```bash
ollama pull llama3.2:1b
```

### 2. Set Environment Variables (never paste them directly into the code):
* **Google Gemini API Key (Required):** Create a free key at [Google AI Studio API Keys](https://aistudio.google.com/apikey) (sign in with your Google account and click **Create API key**).
* **OpenRouter API Key (Optional Backup):** Create a free key at [OpenRouter API Keys](https://openrouter.ai) (sign in and click **Create Key** to use free router models).
Store your API keys as system environment variables rather than hardcoding them:
for windows;
```cmd
setx GEMINI_API_KEY "your-gemini-key"
setx OPENROUTER_API_KEY "your-openrouter-key"
```
for macOS/Linux;
```bash
export GEMINI_API_KEY="your-gemini-key"
export OPENROUTER_API_KEY="your-openrouter-key"
```

### 3. Run Jarvis
Open a new Command Prompt in the project folder and launch the app:
```cmd
python "PathTo/jarvis.py"
```
Make sure all the files in project structure are saved in the same folder.

---

## Roadmap & Upcoming Updates

Jarvis is under active development. Planned upgrades focus on UI polish, faster execution, and expanded autonomous capabilities:

### UI & User Experience
* **Next-Gen Desktop Interface:** Modernized layout, smoother animations, and richer visual feedback for active tools and tasks.
* **Hands-Free Wake Word:** Always-on local wake-word detection so you can trigger Jarvis without clicking a button.
* **Guest Mode:** Safe, restricted profile mode allowing another person to interact with Jarvis without accessing private files.

### Overall Performance & Reliability
* **Faster Startup & Response Times:** Optimized background loading, lower memory footprint on 8 GB systems, and reduced latency across voice and text pipelines.
* **Persistent Conversations:** Saved chat history across sessions with automatic conversation summaries.
* **File Edit Version History:** Automatic snapshots before file modifications so changes can be reviewed or rolled back easily.

### High-Capability AI & Automation
* **Stronger Reasoning & Fact-Checking:** Multi-step planning and verification checks to reduce hallucinations.
* **Modular Plugin Architecture:** Dedicated plugin folder so custom tools can be dropped in without editing core files.
* **Expanded Toolset:** Database querying, controlled HTTP/API requests, folder watching, scheduled background tasks, webcam snapshots, and approval-gated code execution.
* **Standalone Packaging:** One-click installable desktop package for Windows and Linux.

---

## Support & Feedback

Encountered a bug, setup issue, or have a suggestion for future updates?

* **Report an Issue:** Open a ticket directly in the [Issues](../../issues) tab of this repository.
* **GitHub Profile:** Connect or view more projects via my [GitHub Profile](https://github.com).
