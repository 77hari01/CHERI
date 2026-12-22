"""Windows actions from a fixed list, behind a safety guard."""
import asyncio, ctypes, json, os, re, subprocess, time
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus

import mss
import mss.tools
import psutil

enabled = True          # kill switch
pending = None          # (action, arg, expiry) waiting for yes/no

ALIASES = {"vs code": "visual studio code", "vscode": "visual studio code",
           "chrome": "google chrome", "edge": "microsoft edge"}
FOLDERS = ("downloads", "documents", "pictures", "desktop", "music", "videos")
SETTINGS = {"settings": "", "bluetooth settings": "bluetooth", "wifi settings": "network-wifi",
            "display settings": "display", "sound settings": "sound",
            "apps settings": "appsfeatures", "windows update": "windowsupdate"}
SITES = {"google": ("https://www.google.com/search?q=", "google search"),
         "youtube": ("https://www.youtube.com/results?search_query=", "youtube")}
NEEDS_YES = {"close", "shutdown", "restart"}
ALLOWED = NEEDS_YES | {"switch", "open", "folder", "settings", "search", "screenshot", "radio",
                       "volume", "brightness", "lock", "desktop", "battery", "cancel_shutdown"}


# ---------- understand the command ----------
def parse(text: str):
    global pending
    t = text.strip().rstrip(".!?").strip()
    t = re.sub(r"^(?:(?:can|could) you |please )+", "", t, flags=re.I)
    low = t.lower()

    if pending:
        action, arg, expiry = pending
        pending = None
        if time.monotonic() < expiry:
            if low in ("yes", "y"):
                return ("confirmed", (action, arg))
            if low in ("no", "n"):
                return ("cancelled", None)

    exact = {
        "stop control": ("switch", "stop"), "resume control": ("switch", "resume"),
        "lock": ("lock", None), "lock the computer": ("lock", None), "lock my pc": ("lock", None),
        "show desktop": ("desktop", None), "minimize all": ("desktop", None),
        "cancel shutdown": ("cancel_shutdown", None), "cancel restart": ("cancel_shutdown", None),
        "volume up": ("volume", "up"), "volume down": ("volume", "down"),
        "mute": ("volume", "mute"), "unmute": ("volume", "mute"),
        "play": ("volume", "play"), "pause music": ("volume", "play"),
        "battery": ("battery", None), "battery status": ("battery", None),
    }
    if low in exact:
        return exact[low]
    if re.fullmatch(r"take (?:a |the )?screenshot", low):
        return ("screenshot", None)
    if m := re.fullmatch(r"search (google|youtube) for (.+)", t, re.I):
        return ("search", (m[1].lower(), m[2]))
    radio = r"(blue ?t(?:oo|ho)o?th|wi-?fi)"
    if m := (re.fullmatch(rf"(?:turn|switch) (on|off) (?:the |my )?{radio}", low)
             or re.fullmatch(rf"(?:turn|switch) (?:the |my )?{radio} (on|off)", low)):
        a, b = m[1], m[2]
        state, name = (a, b) if a in ("on", "off") else (b, a)
        return ("radio", ("Bluetooth" if name.startswith("blue") else "WiFi", state.title()))
    if m := re.fullmatch(r"(?:set )?brightness (?:to )?(\d{1,3})%?", low):
        return ("brightness", int(m[1]))
    if m := re.fullmatch(r"(shut ?down|restart)(?: (?:the |my )?(?:computer|pc|laptop))?", low):
        return ("restart" if m[1] == "restart" else "shutdown", None)
    if m := re.fullmatch(r"(?:open|launch|start) (?:the |my )?(.+)", low):
        name = m[1]
        if name in SETTINGS:
            return ("settings", name)
        if name.removesuffix(" folder") in FOLDERS:
            return ("folder", name.removesuffix(" folder"))
        if len(name.split()) <= 4:
            return ("open", ALIASES.get(name, name))
    if m := re.fullmatch(r"(?:close|quit|exit) (?:the )?(.+)", low):
        if len(m[1].split()) <= 4:
            return ("close", ALIASES.get(m[1], m[1]))
    return None


def guard(action: str, arg) -> str | None:
    if action not in ALLOWED:
        return "That action is not on the allowed list."
    if not enabled and action not in ("switch", "cancel_shutdown"):
        return "Computer control is stopped. Say 'resume control' first."
    if action == "search" and len(arg[1]) > 200:
        return "That search is too long."
    if action == "brightness" and not 0 <= arg <= 100:
        return "Brightness must be 0 to 100."
    return None


# ---------- helpers ----------
def powershell(script: str) -> str:
    r = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + script],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=40, creationflags=subprocess.CREATE_NO_WINDOW)
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[:200])
    return r.stdout.strip()


RADIO = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
  $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
  $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, $type) { $t = $asTask.MakeGenericMethod($type).Invoke($null, @($op)); $t.Wait(-1) | Out-Null; $t.Result }
[Windows.Devices.Radios.Radio,Windows.System.Devices,ContentType=WindowsRuntime] | Out-Null
$status = [Windows.Devices.Radios.RadioAccessStatus,Windows.System.Devices,ContentType=WindowsRuntime]
Await ([Windows.Devices.Radios.Radio]::RequestAccessAsync()) $status | Out-Null
$list = Await ([Windows.Devices.Radios.Radio]::GetRadiosAsync()) ([System.Collections.Generic.IReadOnlyList[Windows.Devices.Radios.Radio]])
$r = $list | Where-Object { $_.Kind -eq 'KIND' } | Select-Object -First 1
if (-not $r) { 'Missing'; exit }
Await ($r.SetStateAsync('STATE')) $status | Out-Null
Start-Sleep -Seconds 1
$r.State
"""


def find_app(name: str):
    apps = json.loads(powershell("Get-StartApps | ConvertTo-Json -Compress"))
    for test in (str.__eq__, str.startswith, str.__contains__):
        found = [a for a in apps if test(a["Name"].lower(), name)]
        if found:
            return found
    return []


def windows() -> dict[int, str]:
    user32, result = ctypes.windll.user32, {}

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def visit(hwnd, _):
        if user32.IsWindowVisible(ctypes.c_void_p(hwnd)):
            buf = ctypes.create_unicode_buffer(512)
            user32.GetWindowTextW(ctypes.c_void_p(hwnd), buf, 512)
            if buf.value and not buf.value.startswith("CHERI"):
                result[hwnd] = buf.value.lower()
        return True

    user32.EnumWindows(visit, 0)
    return result


async def wait_for(check, seconds: float = 10) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if check():
            return True
        await asyncio.sleep(0.5)
    return False


def press(*keys: int):
    for k in keys:
        ctypes.windll.user32.keybd_event(k, 0, 0, 0)
    for k in reversed(keys):
        ctypes.windll.user32.keybd_event(k, 0, 2, 0)


# ---------- do it ----------
async def run(action: str, arg) -> str:
    global enabled, pending
    confirmed = False
    if action == "cancelled":
        return "Cancelled."
    if action == "confirmed":
        (action, arg), confirmed = arg, True
    if reason := guard(action, arg):
        return f"Blocked: {reason}"
    if action in NEEDS_YES and not confirmed:
        pending = (action, arg, time.monotonic() + 60)
        return f"Do you want me to {action} {arg or 'the computer'}? Reply yes or no."

    if action == "switch":
        enabled, pending = arg == "resume", None
        return "Computer control resumed." if enabled else "Computer control stopped."

    if action == "open":
        found = await asyncio.to_thread(find_app, arg)
        if not found:
            return f"I couldn't find an installed app called '{arg}'."
        if len(found) > 1:
            names = ", ".join(a["Name"] for a in found[:6])
            return f"I found several: {names}. Say 'open' with the full name."
        before = set(windows())
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{found[0]['AppID']}"])
        title = found[0]["Name"].lower()
        ok = await wait_for(lambda: any(title in t or h not in before
                                        for h, t in windows().items()))
        return f"Opened {found[0]['Name']}." if ok else "I sent the command but saw no window."

    if action == "close":
        targets = [h for h, t in windows().items() if arg in t]
        if not targets:
            return f"I don't see a window for '{arg}'."
        for h in targets:
            ctypes.windll.user32.PostMessageW(ctypes.c_void_p(h), 0x0010, 0, 0)  # WM_CLOSE
        ok = await wait_for(lambda: not any(h in windows() for h in targets), 5)
        return f"Closed {arg}." if ok else "It is still open, possibly asking you to save."

    if action == "radio":
        kind, state = arg
        out = await asyncio.to_thread(powershell, RADIO.replace("KIND", kind).replace("STATE", state))
        if out == "Missing":
            return f"No {kind} adapter found."
        return f"{kind} is {state.lower()}." if out == state else f"{kind} did not change (now {out})."

    if action == "brightness":
        out = await asyncio.to_thread(powershell, (
            "$ErrorActionPreference='Stop'; "
            "Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods | "
            "Invoke-CimMethod -MethodName WmiSetBrightness "
            f"-Arguments @{{Timeout=1;Brightness={int(arg)}}} | Out-Null; Start-Sleep 1; "
            "(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness).CurrentBrightness"))
        return f"Brightness is now {out}%."

    if action == "volume":
        key = {"up": 0xAF, "down": 0xAE, "mute": 0xAD, "play": 0xB3}[arg]
        for _ in range(5 if arg in ("up", "down") else 1):
            press(key)
        return f"Sent the {arg} key."

    if action == "screenshot":
        folder = Path.home() / "Pictures" / "CHERI"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"shot_{datetime.now():%Y%m%d_%H%M%S}.png"
        with mss.MSS() as sct:
            shot = sct.grab(sct.monitors[1])
            mss.tools.to_png(shot.rgb, shot.size, output=str(path))
        return f"Screenshot saved: {path}" if path.exists() else "The screenshot was not saved."

    if action == "search":
        site, query = arg
        url, suffix = SITES[site]
        os.startfile(url + quote_plus(query))
        expected = f"{query.lower()} - {suffix}"
        ok = await wait_for(lambda: any(expected in t for t in windows().values()))
        return f"{site.title()} results are open." if ok else "I sent the search but couldn't confirm it."

    if action == "folder":
        os.startfile(Path.home() / arg.title())
        return f"Sent: open {arg}."
    if action == "settings":
        os.startfile("ms-settings:" + SETTINGS[arg])
        return f"Sent: open {arg}."
    if action == "lock":
        return "Locked." if ctypes.windll.user32.LockWorkStation() else "Locking failed."
    if action == "desktop":
        press(0x5B, 0x44)  # Win + D
        return "Sent: show desktop."
    if action == "battery":
        b = psutil.sensors_battery()
        if not b:
            return "No battery found."
        return f"Battery {b.percent:.0f}%, {'charging' if b.power_plugged else 'on battery'}."

    flag = {"shutdown": ["/s", "/t", "30"], "restart": ["/r", "/t", "30"],
            "cancel_shutdown": ["/a"]}[action]
    r = subprocess.run(["shutdown", *flag], capture_output=True)
    if r.returncode:
        return "Windows rejected the command."
    return "Cancelled." if action == "cancel_shutdown" else f"{action.title()} in 30 seconds. Say 'cancel shutdown' to stop it."