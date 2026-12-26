"""jarvis_agents.py - phase 4: small sets of tools for the small local model.
Each request is matched to one or more groups by its words. The local model then sees only those tools (5 to 8).
If nothing matches, it sees the full local list, as before. Cloud brains are not affected."""
import re

GROUPS = {
    "files": {
        "words": r"\b(file|files|folder|folders|document|documents|pdf|word|notes?|read|find|search in|move|copy|rename|make a folder)\b",
        "tools": ["list_files", "find_files", "read_file", "read_document", "search_in_files",
                  "search_notes", "move_file", "make_folder"],
    },
    "web": {
        "words": r"\b(search|google|look up|news|weather|website|web|online|internet|latest|current|fact|verify|article|page)\b",
        "tools": ["web_search", "open_page", "get_weather", "get_news", "verify_with_search"],
    },
    "system": {
        "words": r"\b(system|cpu|ram|battery|disk|storage|open|app|application|run|command|clipboard|remind|reminder|schedule|activity)\b",
        "tools": ["system_info", "open_app", "run_safe_command", "show_activity",
                  "read_clipboard", "write_clipboard", "set_reminder", "list_reminders"],
    },
    "memory": {
        "words": r"\b(remember|forget|memories|memory|you know about me|past chat|earlier chat|last time)\b",
        "tools": ["remember", "forget", "list_memories", "search_past_chats"],
    },
    "screen": {
        "words": r"\b(screen|screenshot|window|error|traceback|this code|looking at|explain this|what is this)\b",
        "tools": ["look_at_screen", "look_at_active_window", "get_active_window", "take_screenshot"],
    },
    "security": {
        "words": r"\b(scan|nmap|port|ports|packet|packets|pcap|capture|traffic|auth log|failed logins?|brute)\b",
        "tools": ["nmap_scan", "analyze_capture", "analyze_auth_log"],
    },
    "obsidian": {
        "words": r"\b(obsidian|vault|study note|write-?up|writeup)\b",
        "tools": ["write_obsidian_note"],
    },
    "desktop": {
        "words": r"\b(volume|sound|mute|brightness|wi-?fi|wifi)\b",
        "tools": ["set_volume", "set_brightness", "set_wifi"],
    },
}

ENABLED = True          # set False to give the local model the full list again


def last_user_text(history):
    for message in reversed(history or []):
        if message.get("role") == "user" and isinstance(message.get("content"), str):
            return message["content"]
    return ""


PRIORITY = ["security", "obsidian", "desktop", "screen", "memory", "files", "web", "system"]   # specific first
LIMIT = 8


def choose(history):
    """The tool names for this request, or None to mean 'use the full local list'.
    Groups are added in priority order, and a group that would take the set past 8 tools is left out."""
    if not ENABLED:
        return None
    text = last_user_text(history).lower()
    if not text.strip():
        return None
    picked = []
    for name in PRIORITY:
        group = GROUPS[name]
        if not re.search(group["words"], text):
            continue
        merged = picked + [t for t in group["tools"] if t not in picked]
        if len(merged) <= LIMIT:
            picked = merged
    if not picked:
        return None
    return set(picked)


def check_names(known):
    """Names in the groups that do not match a real tool. Used by the tests."""
    return sorted({t for g in GROUPS.values() for t in g["tools"]} - set(known))
