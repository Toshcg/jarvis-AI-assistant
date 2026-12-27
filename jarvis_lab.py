"""jarvis_lab.py - phase 4b: lab tools (Nmap, tshark, auth logs), Obsidian notes and desktop controls.
Everything here asks first. Scans only reach addresses in LAB_TARGETS (jarvis_config.py), default 127.0.0.1 only.
Optional installs: Nmap and tshark (Wireshark) programs, pycaw and comtypes (Windows volume), brightnessctl (Kali brightness)."""
import ipaddress
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

DENIED = "The user denied this request."
IS_WINDOWS = sys.platform == "win32"
CTX = {"approve": None, "safe_path": None, "allowed_dir": None, "notify": None}


def init(approve, safe_path, allowed_dir, notify=None):
    CTX.update(approve=approve, safe_path=safe_path, allowed_dir=Path(allowed_dir), notify=notify)


def _setting(name, default):
    try:
        import jarvis_config
        return getattr(jarvis_config, name, default)
    except ImportError:
        return default


def _run(args, timeout):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        raise RuntimeError(f"{args[0]} is not installed or not on PATH.")
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"{args[0]} took longer than {timeout} seconds and was stopped.")


# ---------- Nmap, on lab addresses only ----------

def _allowed_networks():
    nets = []
    for entry in _setting("LAB_TARGETS", ["127.0.0.1"]):
        try:
            nets.append(ipaddress.ip_network(str(entry).strip(), strict=False))
        except ValueError:
            pass
    return nets


def _lab_target(target):
    """The address or network to scan, or an error message. Only lab addresses, and at most 256 addresses."""
    target = target.strip().lower()
    if target == "localhost":
        target = "127.0.0.1"
    try:
        net = ipaddress.ip_network(target, strict=False)
    except ValueError:
        return None, "Error: give an IP address or a small network, such as 10.0.0.5 or 10.0.0.0/24."
    if net.num_addresses > 256:
        return None, "Error: the largest range allowed is a /24 (256 addresses)."
    if not any(net.subnet_of(allowed) for allowed in _allowed_networks()):
        return None, "Error: that address is not in LAB_TARGETS in jarvis_config.py. Scans only run on your own lab."
    return str(net.network_address) if net.num_addresses == 1 else str(net), None


def nmap_scan(target: str, ports: str = "1-1000"):
    """Scan a lab address for open ports with Nmap, for example 10.0.0.5 or 10.0.0.0/24. Only addresses in your lab list are allowed."""
    value, problem = _lab_target(target)
    if problem:
        return problem
    if not re.fullmatch(r"[0-9,\-]{1,50}", ports.strip()):
        return "Error: ports must look like 22,80 or 1-1000."
    if not CTX["approve"](f"Run an Nmap scan of {value} (ports {ports})?\n\nOnly your own lab addresses are allowed."):
        return DENIED
    result = _run(["nmap", "-Pn", "-sT", "-p", ports.strip(), "-oX", "-", value], timeout=300)
    if result.returncode != 0 and not result.stdout:
        return f"Error: Nmap failed. {result.stderr.strip()[:200]}"
    return _summarise_nmap(result.stdout)


def _summarise_nmap(xml_text):
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return "Error: Nmap gave output that could not be read."
    lines = []
    for host in root.iter("host"):
        address = next((a.get("addr") for a in host.iter("address") if a.get("addrtype", "").startswith("ipv")), "?")
        open_ports = []
        for port in host.iter("port"):
            state = port.find("state")
            if state is not None and state.get("state") == "open":
                service = port.find("service")
                name = service.get("name", "unknown") if service is not None else "unknown"
                open_ports.append(f"{port.get('portid')}/{port.get('protocol')} ({name})")
        lines.append(f"{address}: " + (", ".join(open_ports) if open_ports else "no open ports in that range"))
    return "\n".join(lines) or "Nmap found no hosts."


# ---------- packet captures and auth logs, from agent_files ----------

def _inside(filename):
    path = CTX["safe_path"](filename)
    if path is None or not path.is_file():
        return None
    return path


def analyze_capture(filename: str):
    """Summarise a packet capture (.pcap or .pcapng) in agent_files: the protocols and the busiest IP conversations, using tshark."""
    path = _inside(filename)
    if path is None:
        return "Error: file not found inside the allowed folder."
    if path.suffix.lower() not in (".pcap", ".pcapng"):
        return "Error: only .pcap or .pcapng captures are supported."
    if not CTX["approve"](f"Read the packet capture {path.name} with tshark?"):
        return DENIED
    phs = _run(["tshark", "-r", str(path), "-q", "-z", "io,phs"], timeout=120)
    talk = _run(["tshark", "-r", str(path), "-q", "-z", "conv,ip"], timeout=120)
    return (phs.stdout.strip()[:3000] + "\n\n" + talk.stdout.strip()[:3000]).strip() or "tshark gave no output."


def analyze_auth_log(filename: str):
    """Count failed login attempts per address in a log file in agent_files (for example an auth.log copy)."""
    path = _inside(filename)
    if path is None:
        return "Error: file not found inside the allowed folder."
    if not CTX["approve"](f"Read the log {path.name} and count failed logins?"):
        return DENIED
    counts = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if re.search(r"fail|invalid|denied", line, re.I):
            for ip in re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", line):
                counts[ip] = counts.get(ip, 0) + 1
    if not counts:
        return "No failed logins with an address were found."
    top = sorted(counts.items(), key=lambda item: -item[1])[:10]
    return "\n".join(f"{ip}: {n} failed" for ip, n in top)


# ---------- Obsidian ----------

def write_obsidian_note(title: str, body: str):
    """Save a note (study notes, a CTF write-up) into your Obsidian vault, in a Jarvis folder. Needs OBSIDIAN_VAULT in jarvis_config.py."""
    vault = _setting("OBSIDIAN_VAULT", "")
    if not vault or not Path(vault).is_dir():
        return "Error: set OBSIDIAN_VAULT in jarvis_config.py to your vault folder first."
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", title).strip()[:80] or f"note {datetime.now():%Y%m%d_%H%M%S}"
    folder = Path(vault) / "Jarvis"
    path = folder / f"{name}.md"
    if not CTX["approve"](f"Save a note called '{name}' in your Obsidian vault?"):
        return DENIED
    folder.mkdir(exist_ok=True)
    path.write_text(f"# {name}\n\n{body}\n", encoding="utf-8")
    return f"Saved the note to {path}"


# ---------- desktop controls ----------

def _percent(value):
    try:
        return max(0, min(100, int(float(value))))
    except ValueError:
        return None


def set_volume(percent: str):
    """Set the speaker volume to a percentage from 0 to 100."""
    level = _percent(percent)
    if level is None:
        return "Error: give a number from 0 to 100."
    if not CTX["approve"](f"Set the volume to {level}%?"):
        return DENIED
    if IS_WINDOWS:
        try:
            from ctypes import POINTER, cast
            from comtypes import CLSCTX_ALL
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
        except ImportError:
            return "Error: volume control on Windows needs: python -m pip install pycaw comtypes"
        speakers = AudioUtilities.GetSpeakers()
        volume = cast(speakers.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None), POINTER(IAudioEndpointVolume))
        volume.SetMasterVolumeLevelScalar(level / 100, None)
    elif sys.platform == "darwin":
        _run(["osascript", "-e", f"set volume output volume {level}"], timeout=10)
    else:
        _run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{level}%"], timeout=10)
    return f"Volume set to {level}%."


def set_brightness(percent: str):
    """Set the screen brightness to a percentage from 0 to 100 (laptops)."""
    level = _percent(percent)
    if level is None:
        return "Error: give a number from 0 to 100."
    if not CTX["approve"](f"Set the screen brightness to {level}%?"):
        return DENIED
    if IS_WINDOWS:
        script = (f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods)"
                  f".WmiSetBrightness(1,{level})")
        result = _run(["powershell", "-NoProfile", "-Command", script], timeout=20)
        if result.returncode != 0:
            return "Error: this screen does not allow brightness changes from software."
    elif sys.platform == "darwin":
        result = _run(["brightness", str(level / 100)], timeout=10)      # brew install brightness
        if result.returncode != 0:
            return "Error: this Mac screen does not allow brightness changes from software."
    else:
        _run(["brightnessctl", "set", f"{level}%"], timeout=10)
    return f"Brightness set to {level}%."


def set_wifi(state: str):
    """Turn Wi-Fi on or off. Use the word on or off."""
    word = state.strip().lower()
    if word not in ("on", "off"):
        return "Error: say on or off."
    if not CTX["approve"](f"Turn Wi-Fi {word}? You may lose the internet connection."):
        return DENIED
    if IS_WINDOWS:
        result = _run(["netsh", "interface", "set", "interface", 'name=Wi-Fi',
                       "admin=" + ("enabled" if word == "on" else "disabled")], timeout=20)
        if result.returncode != 0:
            return "Error: could not change Wi-Fi. Jarvis may need to run as Administrator."
    elif sys.platform == "darwin":
        result = _run(["networksetup", "-setairportpower", "en0", word], timeout=15)
        if result.returncode != 0:
            return "Error: could not change Wi-Fi on this Mac."
    else:
        _run(["nmcli", "radio", "wifi", word], timeout=15)
    return f"Wi-Fi turned {word}."


TOOLS = [nmap_scan, analyze_capture, analyze_auth_log, write_obsidian_note, set_volume, set_brightness, set_wifi]
