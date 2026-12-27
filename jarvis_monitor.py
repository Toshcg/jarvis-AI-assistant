"""jarvis_monitor.py - reads live system numbers (CPU, memory, disk, network) for the window.
Keep it in the same folder as jarvis.py. It needs psutil, and shows N/A for anything it cannot read."""
import os
import re
import subprocess
import sys
import threading
import time
from collections import deque

IS_WINDOWS = sys.platform == "win32"
FLAGS = subprocess.CREATE_NO_WINDOW if IS_WINDOWS else 0


def cpu_name():
    try:
        if IS_WINDOWS:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                return winreg.QueryValueEx(key, "ProcessorNameString")[0]
        if sys.platform == "darwin":
            out = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True, timeout=5).stdout.strip()
            return out or "Apple CPU"
        with open("/proc/cpuinfo", encoding="utf-8", errors="ignore") as f:
            for line in f:
                if line.lower().startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except Exception:
        pass
    return "CPU"


def short_cpu(name):
    """Shorten a long processor name to the model, for example i9-14900K."""
    name = re.sub(r"\((?:R|TM)\)|CPU|Processor|@.*$", " ", name)
    found = re.search(r"(i[3579]-\w+|Ryzen\s+\d\s+\w+|Core\s+Ultra\s+\d\s+\w+|Xeon\s+\w[\w-]*)", name)
    return (found.group(1) if found else " ".join(name.split()))[:22]


def _is_wifi(name):
    n = name.lower()
    return any(w in n for w in ("wi-fi", "wifi", "wlan", "wireless")) or n.startswith("wl")


def _is_virtual(name):
    n = name.lower()
    return (n == "lo" or n.startswith(("br-", "docker", "veth", "virbr"))
            or any(w in n for w in ("virtual", "vethernet", "vmware", "vbox", "loopback", "pseudo", "tun", "bluetooth", "connection*")))


class Monitor:
    """Samples the computer in a background thread. snapshot() returns the latest numbers."""

    def __init__(self):
        self.data = {
            "cpu_name": short_cpu(cpu_name()), "cpu": 0.0, "history": deque([0.0] * 48, maxlen=48), "temp": None, "mhz": None,
            "uptime": 0, "mem_used": 0.0, "mem_total": 0.0, "mem_percent": 0.0,
            "disk_used": 0.0, "disk_total": 0.0, "disk_percent": 0.0, "disk_label": "",
            "wifi": {"up": False, "ssid": "", "signal": None},
            "eth": {"up": False, "name": "", "speed": 0, "rate": 0.0, "history": deque([0.0] * 16, maxlen=16)},
        }
        try:
            import psutil
            self.psutil = psutil
            threading.Thread(target=self._loop, daemon=True).start()
        except ImportError:
            self.psutil = None                    # run: python -m pip install psutil

    def snapshot(self):
        d = dict(self.data)
        d["history"] = list(self.data["history"])
        d["eth"] = {**self.data["eth"], "history": list(self.data["eth"]["history"])}
        return d

    def _loop(self):
        p = self.psutil
        p.cpu_percent(None)
        last_net, tick = {}, 0
        root = (os.environ.get("SystemDrive", "C:") + os.sep) if IS_WINDOWS else "/"
        while True:
            d = self.data
            try:
                d["cpu"] = p.cpu_percent(None)
                d["history"].append(d["cpu"])
                if tick % 4 == 0:                    # every 2 seconds
                    vm, du = p.virtual_memory(), p.disk_usage(root)
                    d["mem_used"], d["mem_total"], d["mem_percent"] = vm.used / 1e9, vm.total / 1e9, vm.percent
                    d["disk_used"], d["disk_total"], d["disk_percent"] = du.used / 1e9, du.total / 1e9, du.percent
                    d["disk_label"] = root.rstrip(os.sep) or "/"
                    d["uptime"] = time.time() - p.boot_time()
                if tick % 2 == 0:                    # every second
                    self._network(last_net)
                if tick % 10 == 0:                   # every 5 seconds
                    self._wifi()
                if tick % 30 == 0:                   # every 15 seconds
                    self._temp()
                if tick % 6 == 0:                    # every 3 seconds
                    self._speed()
            except Exception:
                pass
            tick += 1
            time.sleep(0.5)

    def _network(self, last):
        p = self.psutil
        stats, counters, now = p.net_if_stats(), p.net_io_counters(pernic=True), time.time()
        best = None
        for name, st in stats.items():
            if st.isup and st.speed > 0 and not _is_virtual(name) and not _is_wifi(name):
                if best is None or st.speed > stats[best].speed:
                    best = name
        eth = self.data["eth"]
        kind = "ethernet"
        if best is None:                      # no cable: show the Wi-Fi adapter's traffic instead
            for name, st in stats.items():
                if st.isup and _is_wifi(name) and not _is_virtual(name) and (best is None or st.speed > stats[best].speed):
                    best, kind = name, "wifi"
        eth["kind"] = kind
        eth["up"], eth["name"] = best is not None, best or ""
        eth["speed"] = int(stats[best].speed) if best else 0
        rate = 0.0
        if best and best in counters:
            total = counters[best].bytes_sent + counters[best].bytes_recv
            before = last.get(best)
            if before:
                rate = max(0.0, (total - before[0]) * 8 / 1e6 / max(0.1, now - before[1]))
            last[best] = (total, now)
        eth["rate"] = rate
        eth["history"].append(rate)

    def _wifi(self):
        info = {"up": False, "ssid": "", "signal": None}
        try:
            if IS_WINDOWS:
                out = subprocess.run(["netsh", "wlan", "show", "interfaces"], capture_output=True, text=True,
                                     errors="replace", timeout=5, creationflags=FLAGS).stdout
                for line in out.splitlines():
                    key, _, value = line.partition(":")
                    key, value = key.strip().lower(), value.strip()
                    if key == "state":
                        info["up"] = value.lower() == "connected"
                    elif key == "ssid":
                        info["ssid"] = value
                    elif key == "signal" and value.endswith("%"):
                        info["signal"] = int(value[:-1])
            elif sys.platform == "darwin":
                out = subprocess.run(["networksetup", "-getairportnetwork", "en0"], capture_output=True, text=True, timeout=5).stdout
                if ":" in out and "not associated" not in out.lower():
                    info.update(up=True, ssid=out.split(":", 1)[1].strip())
            else:
                out = subprocess.run(["nmcli", "-t", "-f", "ACTIVE,SSID,SIGNAL", "dev", "wifi"],
                                     capture_output=True, text=True, timeout=5).stdout
                for line in out.splitlines():
                    parts = line.split(":")
                    if parts[0] == "yes" and len(parts) >= 3:
                        info.update(up=True, ssid=":".join(parts[1:-1]), signal=int(parts[-1] or 0))
                        break
        except Exception:
            pass
        self.data["wifi"] = info

    def _speed(self):
        """The CPU's current speed in MHz. On Windows this reads the performance counter, because psutil only
        shows a fixed number there. On other systems psutil is used."""
        mhz = None
        try:
            freq = self.psutil.cpu_freq()
            if freq:
                mhz = freq.current
                if IS_WINDOWS and freq.max:
                    out = subprocess.run(["typeperf", r"\Processor Information(_Total)\% Processor Performance", "-sc", "1"],
                                         capture_output=True, text=True, timeout=6, creationflags=FLAGS).stdout
                    rows = [line for line in out.splitlines() if line.startswith('"') and "PDH" not in line]
                    if rows:
                        mhz = freq.max * float(rows[-1].split(",")[-1].strip('"')) / 100
        except Exception:
            pass
        self.data["mhz"] = mhz

    def _temp(self):
        value = None
        try:
            if IS_WINDOWS:
                command = ("(Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature "
                           "-ErrorAction Stop | Select-Object -First 1 -ExpandProperty CurrentTemperature)")
                out = subprocess.run(["powershell", "-NoProfile", "-Command", command], capture_output=True, text=True,
                                     timeout=8, creationflags=FLAGS).stdout.strip()
                if out:
                    value = float(out) / 10 - 273.15
            else:
                for readings in self.psutil.sensors_temperatures().values():
                    if readings:
                        value = max(r.current for r in readings)
                        break
        except Exception:
            value = None
        self.data["temp"] = value if (value is not None and 0 < value < 120) else None
        