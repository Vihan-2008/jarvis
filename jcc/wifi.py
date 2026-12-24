"""Why is my Wi-Fi slow? Answered by looking at this computer, without an AI.

Only reads: nothing is changed, no network is joined and no saved password is looked at. The names and addresses of
networks are never kept or shown; what is used is how strong the signal is, its band and channel, how many others share
that channel, how fast the link is, and how quickly the router and a website (github.com, which JARVIS asks for its
updates anyway) answer. It does not download anything, so it cannot say how many megabits the internet line gives.
"""
from __future__ import annotations

import re
import socket
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

from jcc import system

SITE = ("github.com", 443)
_CHANNEL = re.compile(r"\b(?:channel|canale?|kanaa?l|chaîne)\b|канал|チャネル|信道|通道|채널", re.I)      # (Windows writes these lines in its own language)


def _run(argv: list[str], seconds: float = 12.0) -> str:
    done = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=seconds, stdin=subprocess.DEVNULL,
                          creationflags=system.no_window())
    return done.stdout + done.stderr


def band_of(channel: int) -> str:
    return "" if not channel else "2.4" if channel <= 14 else "5"


def windows_link(text: str) -> dict:
    """What `netsh wlan show interfaces` says about the connection: {signal (0 to 100), band, channel, rate}; {} when there is none."""
    if "ms-settings:privacy-location" in text:
        return {"blocked": True}
    found: dict = {}
    for line in text.splitlines():
        name, sep, value = line.partition(":")
        value = value.strip()
        if not sep:
            continue
        if re.fullmatch(r"\d{1,3}\s*%", value):
            found.setdefault("signal", int(value.rstrip("% ")))
        elif re.fullmatch(r"[\d.,]+\s*GHz", value):
            found.setdefault("band", value.split("G")[0].strip().replace(",", "."))
        elif _CHANNEL.search(name) and value.isdigit():
            found.setdefault("channel", int(value))
        elif re.search(r"mbps|mbit|mb/s", name, re.I):
            try:                                             # (receive and transmit: the slower one is what is felt)
                found["rate"] = min(found.get("rate", 1e9), float(value.replace(",", ".")))
            except ValueError:
                pass
    if "signal" not in found:
        return {}
    found.setdefault("band", band_of(found.get("channel", 0)))
    return found


def windows_others(text: str) -> list[tuple[int, int]]:
    """Every transmitter near by, as (channel, signal), from `netsh wlan show networks mode=bssid`."""
    rows, signal = [], None
    for line in text.splitlines():
        name, _, value = line.partition(":")
        value = value.strip()
        if re.fullmatch(r"\d{1,3}\s*%", value):
            signal = int(value.rstrip("% "))
        elif signal is not None and _CHANNEL.search(name) and value.isdigit():
            rows.append((int(value), signal))
            signal = None
    return rows


def mac_link(text: str) -> tuple[dict, list[tuple[int, int]]]:
    """The connection and the transmitters near by, from `system_profiler SPAirPortDataType`."""
    here, _, near = text.partition("Other Local Wi-Fi Networks:")
    _, found, here = here.partition("Current Network Information:")

    def percent(dbm: int) -> int:
        return max(0, min(100, 2 * (dbm + 100)))
    channel, signal, rate = (re.search(p, here) for p in (r"Channel:\s*(\d+)(?:\s*\((\d)(?:\.4)?GHz)?", r"Signal / Noise:\s*(-\d+) dBm", r"Transmit Rate:\s*(\d+)"))
    if not found or not signal:
        return {}, []
    link = {"signal": percent(int(signal.group(1)))}
    if channel:
        link["channel"], link["band"] = int(channel.group(1)), {"2": "2.4", "5": "5", "6": "6"}.get(channel.group(2) or "", band_of(int(channel.group(1))))
    if rate:
        link["rate"] = float(rate.group(1))
    rows = []
    for part in re.split(r"(?=Channel:)", near)[1:]:
        number, strength = re.match(r"Channel:\s*(\d+)", part), re.search(r"Signal / Noise:\s*(-\d+) dBm", part)
        if number and strength:
            rows.append((int(number.group(1)), percent(int(strength.group(1)))))
    return link, rows


def sharing(link: dict, others: list[tuple[int, int]]) -> int:
    """How many of the transmitters near by get in this one's way. On 2.4 GHz a channel reaches four to either side."""
    mine, wide = link.get("channel", 0), 4 if link.get("band") == "2.4" else 0
    heard = [1 for channel, signal in others if mine and signal >= 30 and abs(channel - mine) <= wide and band_of(channel) == band_of(mine)]
    return max(0, len(heard) - 1)                             # (one of them is the user's own)


def router(run=_run) -> str:
    """The router's address on this computer's own network, or ""."""
    if system.kind() == "windows":
        rows = re.findall(r"^\s*0\.0\.0\.0\s+0\.0\.0\.0\s+(\d+\.\d+\.\d+\.\d+)\s+\S+\s+(\d+)", run(["route", "print", "-4", "0.0.0.0"]), re.M)
        return min(rows, key=lambda row: int(row[1]))[0] if rows else ""
    found = re.search(r"gateway:\s*(\d+\.\d+\.\d+\.\d+)", run(["route", "-n", "get", "default"]))
    return found.group(1) if found else ""


def answer_times(text: str) -> list[float]:
    """Milliseconds of every answer `ping` reports."""
    return [0.5 if sign == "<" else float(ms.replace(",", ".")) for line in text.splitlines() if "ttl" in line.lower()      # (an answer, not the totals)
            for sign, ms in re.findall(r"([=<])\s*(\d+(?:[.,]\d+)?)\s*ms\b", line)[:1]]


def _to_router(run) -> dict:
    place = router(run)
    if not place:
        return {}
    argv = ["ping", "-n", "4", "-w", "1000", place] if system.kind() == "windows" else ["ping", "-c", "4", "-t", "5", place]
    times = answer_times(run(argv))
    return {"router": min(times) if times else None, "lost": 4 - min(4, len(times))}


def _to_site(connect=socket.create_connection) -> dict:
    times = []
    for _ in range(3):
        begun = time.perf_counter()
        try:
            connect(SITE, timeout=3).close()
            times.append((time.perf_counter() - begun) * 1000)
        except OSError:
            pass
    return {"site": sorted(times)[len(times) // 2] if times else None, "failed": 3 - len(times)}


def look(run=_run, connect=socket.create_connection) -> dict:
    """Everything that was found out. Each part is left out when it could not be read."""
    def safely(work):
        try:
            return work()
        except (OSError, subprocess.SubprocessError, ValueError):
            return None

    def link():
        if system.kind() == "mac":
            return mac_link(run(["system_profiler", "SPAirPortDataType"]))
        return windows_link(run(["netsh", "wlan", "show", "interfaces"])), windows_others(run(["netsh", "wlan", "show", "networks", "mode=bssid"]))
    with ThreadPoolExecutor(3) as pool:
        jobs = [pool.submit(safely, work) for work in (link, lambda: _to_router(run), lambda: _to_site(connect))]
        (here, others), near, far = jobs[0].result() or ({}, []), jobs[1].result() or {}, jobs[2].result() or {}
    return {**here, "sharing": sharing(here, others), **near, **far}


def explain(found: dict) -> str:
    """What that means, in the words a person would use: the likeliest trouble first, and what to do about it."""
    signal, band, rate, near = found.get("signal"), found.get("band"), found.get("rate"), found.get("router")
    offline = "site" in found and found["site"] is None
    # (Many routers answer such a question late, or not at all, when nothing is wrong: it counts only when the internet is slow too.)
    slow = (found.get("site") or 0) > 250 or found.get("failed", 0) > 0
    trouble = []
    if signal is not None and signal < 50:
        trouble.append(f"The signal is weak here, {signal}%. Move closer to the router, or put the router somewhere open and higher up.")
    if band == "2.4":
        trouble.append("You are on the slower 2.4 GHz band. If your router also offers 5 GHz, connect to that one when you are near it.")
    if found.get("sharing", 0) >= 4:
        trouble.append(f"About {found['sharing']} other Wi-Fi signals near you use the same airwaves, which slows everyone. "
                       + ("5 GHz is usually emptier." if band == "2.4" else "Restarting the router often makes it pick an emptier channel."))
    if slow and near is not None and (near > 40 or found.get("lost", 0)) and not trouble:
        trouble.append("The link to your router is unsteady although the signal is good. Restart the router, and pause large downloads on other devices.")
    if rate and rate < 40 and not trouble:
        trouble.append(f"The link to your router is only running at {rate:.0f} Mbps. Turn Wi-Fi off and on again on this computer.")
    if offline:
        trouble.insert(0, "I could not reach the internet at all. Restart the router, and if that does not help, ask your internet provider whether there is a fault.")
    elif not trouble and slow:
        trouble.append("Your Wi-Fi itself is fine, but the internet beyond the router is answering slowly. Restart the router, and if it stays slow, ask your internet provider.")
    if found.get("blocked"):
        lead = "Windows keeps Wi-Fi details from apps while Location is off (Settings, Privacy & security, Location), so I could not check the signal."
    elif signal is None:
        lead = "This computer is not connected by Wi-Fi right now."
    else:
        lead = ""
    if trouble:
        return " ".join(filter(None, [lead, *trouble[:2]]))
    parts = [f"the signal is {signal}%" + (f" on {band} GHz" if band else "")] if signal is not None else []
    if near is not None and near <= 40:
        parts.append("the router answers in " + ("under a millisecond" if near < 1 else f"{near:.0f} ms"))
    if found.get("site"):
        parts.append(f"the internet in {found['site']:.0f} ms")
    if not parts:
        return lead + " I could not check the connection either."
    fine = ", ".join(parts[:-1]) + (" and " if parts[:-1] else "") + parts[-1]
    return (lead + " What I can check looks fine: " if lead else "Your Wi-Fi looks fine: ") + fine + ". If only one site or app is slow, the trouble is most likely there. I did not test the download speed."


def check(run=_run, connect=socket.create_connection) -> str:
    return explain(look(run, connect))
