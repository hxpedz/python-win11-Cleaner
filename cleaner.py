"""Win11 Cleaner - purple/pink terminal cleaner for Windows 11. Standard library only."""
import ctypes
import heapq
import os
import re
import shutil
import subprocess
import sys
import time
import winreg
from ctypes import wintypes
from pathlib import Path

HOME = Path.home()
LOCAL = Path(os.environ.get("LOCALAPPDATA", HOME / "AppData/Local"))
ROAMING = Path(os.environ.get("APPDATA", HOME / "AppData/Roaming"))
WINDIR = Path(os.environ.get("WINDIR", r"C:\Windows"))
PDATA = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData"))
TEMP = Path(os.environ.get("TEMP", LOCAL / "Temp"))
PF = Path(os.environ.get("PROGRAMFILES", r"C:\Program Files"))
PF86 = Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"))

G, D, R = "\033[38;2;255;120;210m", "\033[38;2;170;90;255m", "\033[0m"
PURPLE, PINK = (150, 50, 255), (255, 80, 190)

LETTERS = {  # 9 wide, 8 tall
    "C": (" ▄███████", "███▀▀▀▀██", "███      ", "███      ", "███      ", "███      ", "███▄▄▄▄██", " ▀███████"),
    "L": ("███      ", "███      ", "███      ", "███      ", "███      ", "███      ", "███▄▄▄▄▄▄", "█████████"),
    "E": (" ▄███████", "███▀▀▀▀▀▀", "███      ", "███████  ", "███▀▀▀▀  ", "███      ", "███▄▄▄▄▄▄", " ▀███████"),
    "A": (" ▄█████▄ ", "███▀▀▀███", "███   ███", "███▄▄▄███", "█████████", "███   ███", "███   ███", "███   ███"),
    "N": ("███▄  ███", "████▄ ███", "█████ ███", "███▀█▄███", "███ █████", "███  ████", "███   ███", "███   ███"),
    "R": ("████████▄", "███▀▀▀███", "███   ███", "███▄▄▄██▀", "███▀██▄  ", "███  ▀██▄", "███   ███", "███   ███"),
}


# ---------------------------------------------------------------- helpers

def say(text=""):
    print(G + text + R)


def ask(text):
    return input(G + text + R).strip()


def yes(text):
    return ask(f"{text} [y/N] ").lower() == "y"


def human(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def is_admin():
    return bool(ctypes.windll.shell32.IsUserAnAdmin())


def is_link(path):
    """Junction or symlink. OneDrive placeholders are not links."""
    try:
        tag = getattr(os.lstat(path), "st_reparse_tag", 0)
    except OSError:
        return True  # unreadable: never descend
    return bool(tag & 0x20000000)


def walk(root, skip=lambda name: False):
    """Yield (dir, subdirs, files) top-down without following junctions."""
    stack = [str(root)]
    while stack:
        current = stack.pop()
        dirs, files = [], []
        try:
            with os.scandir(current) as entries:
                for e in entries:
                    if e.is_dir(follow_symlinks=False) and not is_link(e.path):
                        if not skip(e.name):
                            dirs.append(e)
                    else:
                        files.append(e)
        except OSError:
            continue
        yield current, dirs, files
        stack.extend(d.path for d in dirs)


def size_of(path):
    path = Path(path)
    try:
        if path.is_file():
            return path.stat().st_size
    except OSError:
        return 0
    total = 0
    for _, _, files in walk(path):
        for f in files:
            try:
                total += f.stat(follow_symlinks=False).st_size
            except OSError:
                pass
    return total


def wipe(root, min_age=0):
    """Delete the contents of root (not root). Returns (freed_bytes, skipped)."""
    root = Path(root)
    if not root.is_absolute() or not root.is_dir() or is_link(root):
        return 0, 0
    cutoff = time.time() - min_age
    freed = skipped = 0
    seen = list(walk(root))
    for current, _, files in reversed(seen):
        for f in files:
            try:
                st = f.stat(follow_symlinks=False)
                if min_age and st.st_mtime > cutoff:
                    continue
                try:
                    os.remove(f.path)
                except PermissionError:
                    if not is_link(f.path):
                        raise
                    os.rmdir(f.path)  # junction: removes the link only
                freed += st.st_size
            except OSError:
                skipped += 1
        if current != str(root):
            try:
                os.rmdir(current)
            except OSError:
                pass  # not empty
    return freed, skipped


def clean(title, targets, min_age=0, confirm=True):
    """Show size of targets (folders are emptied, files deleted), then delete."""
    targets = [Path(t) for t in targets if Path(t).exists()]
    if not targets:
        say(f"  {title}: nothing found.")
        return 0
    total = sum(size_of(t) for t in targets)
    say(f"  {title}: {human(total)} in {len(targets)} location(s).")
    if confirm and not yes("  Delete?"):
        return 0
    freed = skipped = 0
    for t in targets:
        if t.is_file():
            try:
                size = t.stat().st_size
                t.unlink()
                freed += size
            except OSError:
                skipped += 1
        else:
            f, s = wipe(t, min_age)
            freed, skipped = freed + f, skipped + s
    say(f"  Freed {human(freed)}. Skipped {skipped} file(s) in use or protected.")
    return freed


def need_admin():
    if is_admin():
        return False
    say("  Needs administrator. Use the 'Restart as admin' option.")
    return True


def run(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    except OSError as error:
        return subprocess.CompletedProcess(cmd, 1, "", str(error))


class SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT),
                ("pFrom", wintypes.LPCWSTR), ("pTo", wintypes.LPCWSTR),
                ("fFlags", ctypes.c_uint16), ("fAnyOperationsAborted", wintypes.BOOL),
                ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]


def recycle(path):
    """Move to Recycle Bin. Windows warns first if the item is too big for it."""
    # ALLOWUNDO | NOCONFIRMATION | SILENT | NOERRORUI | WANTNUKEWARNING
    op = SHFILEOPSTRUCTW(None, 3, str(path) + "\0\0", None, 0x40 | 0x10 | 0x4 | 0x400 | 0x4000)
    result = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    return result == 0 and not op.fAnyOperationsAborted


# ---------------------------------------------------------------- caches

CHROMIUM_CACHES = ("Cache", "Code Cache", "GPUCache", "DawnCache", "DawnGraphiteCache", "DawnWebGPUCache")


def chromium_caches(base):
    """Cache folders of a Chromium/Electron app and its profiles. Cookies and logins stay."""
    found = []
    profiles = [base, base / "Default", *base.glob("Profile *")]
    for p in profiles:
        found += [p / n for n in CHROMIUM_CACHES if (p / n).is_dir()]
    return found


def temp_folder(confirm=True):
    # files younger than 1h are kept: installers and open apps may still need them
    clean("User temp", [TEMP], min_age=3600, confirm=confirm)


def windows_temp(confirm=True):
    if not need_admin():
        clean("Windows temp", [WINDIR / "Temp"], min_age=3600, confirm=confirm)


def prefetch(confirm=True):
    if not need_admin():
        clean("Prefetch", [WINDIR / "Prefetch"], confirm=confirm)


def browser_cache(confirm=True):
    targets = []
    for base in (LOCAL / "Google/Chrome/User Data", LOCAL / "Microsoft/Edge/User Data",
                 LOCAL / "BraveSoftware/Brave-Browser/User Data",
                 ROAMING / "Opera Software/Opera Stable", LOCAL / "Opera Software/Opera Stable"):
        targets += chromium_caches(base)
    targets += (LOCAL / "Mozilla/Firefox/Profiles").glob("*/cache2")
    clean("Browser caches (close browsers for best result)", targets, confirm=confirm)


def thumbnails(confirm=True):
    explorer = LOCAL / "Microsoft/Windows/Explorer"
    clean("Thumbnail cache", [*explorer.glob("thumbcache_*.db"), *explorer.glob("iconcache_*.db")],
          confirm=confirm)


def windows_update(confirm=True):
    if need_admin() or (confirm and not yes("  Stop Windows Update and clear its downloads?")):
        return
    stopped = [s for s in ("wuauserv", "bits") if run("net", "stop", s).returncode == 0]
    try:
        clean("Windows Update downloads", [WINDIR / "SoftwareDistribution/Download"], confirm=False)
    finally:
        for s in stopped:
            run("net", "start", s)


def delivery_opt(confirm=True):
    if need_admin() or (confirm and not yes("  Clear Delivery Optimization cache?")):
        return
    r = run("powershell", "-NoProfile", "-Command", "Delete-DeliveryOptimizationCache -Force -ErrorAction Stop")
    say("  Cleared." if r.returncode == 0 else f"  Failed: {r.stderr.strip()}")


def flush_dns(confirm=True):
    r = run("ipconfig", "/flushdns")
    say("  DNS cache flushed." if r.returncode == 0 else f"  Failed: {r.stdout.strip()}")


def crash_dumps(confirm=True):
    targets = [LOCAL / "CrashDumps", LOCAL / "Microsoft/Windows/WER", PDATA / "Microsoft/Windows/WER/ReportArchive",
               PDATA / "Microsoft/Windows/WER/ReportQueue"]
    if is_admin():
        targets += [WINDIR / "Minidump", WINDIR / "MEMORY.DMP"]
    clean("Crash dumps and error reports", targets, confirm=confirm)


def recent_files(confirm=True):
    recent = ROAMING / "Microsoft/Windows/Recent"
    # only the shortcuts, so Quick Access pins (in subfolders) survive
    clean("Recent files list", list(recent.glob("*.lnk")), confirm=confirm)


def discord_cache(confirm=True):
    targets = []
    for name in ("discord", "discordptb", "discordcanary"):
        targets += chromium_caches(ROAMING / name)
    clean("Discord cache", targets, confirm=confirm)


def teams_cache(confirm=True):
    new = LOCAL / "Packages/MSTeams_8wekyb3d8bbwe/LocalCache/Microsoft/MSTeams/EBWebView"
    clean("Teams cache", chromium_caches(new) + chromium_caches(ROAMING / "Microsoft/Teams"), confirm=confirm)


def spotify_cache(confirm=True):
    targets = [LOCAL / "Spotify/Data", LOCAL / "Spotify/Browser/Cache"]
    targets += (LOCAL / "Packages").glob("SpotifyAB.SpotifyMusic_*/LocalCache/Spotify/Data")
    clean("Spotify cache", targets, confirm=confirm)


def steam_path():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            return Path(winreg.QueryValueEx(key, "SteamPath")[0])
    except OSError:
        return PF86 / "Steam"


def steam_cache(confirm=True):
    clean("Steam web and shader cache",
          [steam_path() / "appcache/httpcache", steam_path() / "steamapps/shadercache",
           LOCAL / "Steam/htmlcache"], confirm=confirm)


def fivem_cache(confirm=True):
    data = LOCAL / "FiveM/FiveM.app/data"
    clean("FiveM cache", [data / "cache", data / "server-cache", data / "server-cache-priv"], confirm=confirm)


def java_cache(confirm=True):
    clean("Java cache", [HOME / "AppData/LocalLow/Sun/Java/Deployment/cache"], confirm=confirm)


def gpu_cache(confirm=True):
    clean("GPU shader caches",
          [LOCAL / "D3DSCache", LOCAL / "NVIDIA/DXCache", LOCAL / "NVIDIA/GLCache", LOCAL / "AMD/DxCache"],
          confirm=confirm)


def recycle_bin(confirm=True):
    if confirm and not yes("  Permanently empty the Recycle Bin?"):
        return
    code = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x7)
    say("  Recycle Bin emptied." if code == 0 else "  Recycle Bin already empty or could not be emptied.")


def event_logs(confirm=True):
    if need_admin():
        return
    say("  This erases Windows event history for good. It frees little space and hurts troubleshooting.")
    if ask("  Type CLEAR to continue: ") != "CLEAR":
        return
    failed = 0
    logs = run("wevtutil", "el").stdout.splitlines()
    for log in logs:
        failed += run("wevtutil", "cl", log).returncode != 0
    say(f"  Cleared {len(logs) - failed} log(s), {failed} protected.")


# ---------------------------------------------------------------- empty folders

def find_empty(root):
    """Folders holding no files at any depth, deepest first. Dot folders (.git etc) are left alone."""
    empty, order = set(), []
    seen = list(walk(root, skip=lambda n: n.startswith(".") or n.startswith("$")))
    for current, dirs, files in reversed(seen):
        if files or current == str(root) or any(d.path not in empty for d in dirs):
            continue
        try:
            if len(os.listdir(current)) != len(dirs):  # something hidden from walk()
                continue
        except OSError:
            continue
        empty.add(current)
        order.append(current)
    return order


def empty_folders(confirm=True):
    say("  Folder to scan. Blank = Desktop, Documents, Downloads, Pictures, Music, Videos.")
    typed = ask("  Path: ").strip('"')
    if typed:
        roots = [Path(typed).resolve()]
        banned = [WINDIR, PF, PF86, PDATA, HOME / "AppData"]
        if not roots[0].is_dir() or any(roots[0].is_relative_to(b) for b in banned) \
                or roots[0] == Path(roots[0].anchor):
            say("  Pick an existing folder. Drive roots and system/app folders are blocked.")
            return
    else:
        roots = [HOME / n for n in ("Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos")]
    found = [f for r in roots if r.is_dir() for f in find_empty(r)]
    if not found:
        say("  No empty folders.")
        return
    for f in found:
        say(f"    {f}")
    if not yes(f"  Delete these {len(found)} empty folder(s)?"):
        return
    removed = 0
    for f in found:
        try:
            os.rmdir(f)  # fails on non-empty, so files are never lost
            removed += 1
        except OSError:
            pass
    say(f"  Removed {removed}.")


# ---------------------------------------------------------------- leftover app folders

PROTECTED = {
    "microsoft", "windows", "packages", "temp", "programs", "packagecache", "nvidia", "nvidiacorporation",
    "amd", "intel", "comms", "connecteddevicesplatform", "d3dscache", "crashdumps", "virtualstore",
    "publishers", "placeholdertilelogofolder", "peerdistrepub", "history", "temporaryinternetfiles",
    "applicationdata", "usoshared", "usoprivate", "ssh", "regid199106microsoftcom", "softwaredistribution",
    "documents", "desktop", "startmenu", "templates", "python", "pip", "npm", "npmcache", "nuget",
}


# too common to prove anything by substring
GENERIC = {"app", "apps", "data", "local", "user", "users", "host", "tool", "tools", "core", "game", "games",
           "soft", "software", "system", "update", "updater", "setup", "install", "service", "client",
           "desktop", "launcher", "helper", "windows", "microsoft", "studio", "player", "server"}


def norm(text):
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


def reg_values(hive, path, view=0):
    """Yield ({value name: data}) for a key and each direct subkey."""
    try:
        key = winreg.OpenKey(hive, path, 0, winreg.KEY_READ | view)
    except OSError:
        return
    with key:
        subkeys, values, _ = winreg.QueryInfoKey(key)
        yield {n: d for n, d, _ in (winreg.EnumValue(key, i) for i in range(values))}
        for i in range(subkeys):
            try:
                name = winreg.EnumKey(key, i)
                with winreg.OpenKey(key, name, 0, winreg.KEY_READ | view) as sub:
                    count = winreg.QueryInfoKey(sub)[1]
                    data = {n: d for n, d, _ in (winreg.EnumValue(sub, j) for j in range(count))}
            except OSError:
                continue
            data["_key"] = name
            yield data


def installed_names():
    """Every name that points at software still on this PC."""
    raw, paths = [], []
    uninstall = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
    hives = [(winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_64KEY),
             (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_32KEY), (winreg.HKEY_CURRENT_USER, 0)]
    for hive, view in hives:
        for v in reg_values(hive, uninstall, view):
            raw += [v.get("DisplayName"), v.get("Publisher"), v.get("_key")]
            paths += [v.get("InstallLocation"), v.get("DisplayIcon")]
        for v in reg_values(hive, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run", view):
            paths += [d for d in v.values() if isinstance(d, str)]
    for v in reg_values(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services"):
        paths.append(v.get("ImagePath"))
    paths += os.environ.get("PATH", "").split(os.pathsep)
    exact = []
    for p in filter(None, paths):
        exact += re.split(r'[\\/",]', str(p))
    for base in (PF, PF86, LOCAL / "Programs", LOCAL / "Microsoft/WindowsApps"):
        if base.is_dir():
            raw += [e.stem for e in base.iterdir()]
    for menu in (ROAMING / "Microsoft/Windows/Start Menu", PDATA / "Microsoft/Windows/Start Menu"):
        raw += [p.stem for p in menu.rglob("*.lnk")]
    raw += re.findall(r'^"([^"]+)\.exe"', run("tasklist", "/fo", "csv", "/nh").stdout, re.M)
    appx = run("powershell", "-NoProfile", "-Command", "(Get-AppxPackage).Name")
    for name in appx.stdout.split():
        raw += [name, *name.split(".")]
    return ({norm(n) for n in raw if n} - GENERIC - {""},
            {norm(n) for n in exact if n} - {""})


def is_owned(folder_name, names, exact=frozenset()):
    """Generous on purpose: a false 'installed' is harmless, a false 'leftover' is not."""
    n = norm(folder_name)
    if len(n) < 4 or n in PROTECTED or n in names or n in exact:
        return True
    words = [w for w in map(norm, re.split(r"[ ._\-]+", folder_name)) if len(w) >= 4 and w not in GENERIC]
    return any(len(k) >= 4 and (k in n or n in k or any(w in k for w in words)) for k in names)


def newest_change(path):
    newest = os.lstat(path).st_mtime
    for current, _, files in walk(path):
        for f in files:
            try:
                newest = max(newest, f.stat(follow_symlinks=False).st_mtime)
            except OSError:
                pass
    return newest


def leftovers(confirm=True):
    say("  Matching app folders against installed software...")
    names, exact = installed_names()
    cutoff = time.time() - 30 * 86400
    found = []
    for base in (ROAMING, LOCAL, LOCAL / "Programs", PDATA):
        if not base.is_dir():
            continue
        for d in base.iterdir():
            try:
                if d.is_dir() and not is_link(d) and not d.name.startswith(".") \
                        and not is_owned(d.name, names, exact) and newest_change(d) < cutoff:
                    found.append(d)
            except OSError:
                pass
    if not found:
        say("  No leftover folders found.")
        return
    say("  POSSIBLE leftovers (no matching app, untouched 30+ days). This is a guess:")
    say("  portable apps and game saves can show up here. Check before you pick.\n")
    for i, d in enumerate(found, 1):
        say(f"    [{i:>2}] {human(size_of(d)):>10}  {(time.time() - newest_change(d)) / 86400:>4.0f}d idle  {d}")
    picked = ask("\n  Numbers to send to the Recycle Bin (e.g. 1,3,5), blank = cancel: ")
    chosen = {int(x) for x in re.findall(r"\d+", picked) if 0 < int(x) <= len(found)}
    if not chosen or not yes(f"  Recycle {len(chosen)} folder(s)?"):
        return
    for i in sorted(chosen):
        ok = recycle(found[i - 1])
        say(f"    {'recycled' if ok else 'FAILED  '}  {found[i - 1]}")


# ---------------------------------------------------------------- reports

def large_files(confirm=True):
    say("  Scanning your user folder for the 20 biggest files (nothing is deleted)...")
    top = []
    for _, _, files in walk(HOME):
        for f in files:
            try:
                item = (f.stat(follow_symlinks=False).st_size, f.path)
            except OSError:
                continue
            (heapq.heappush if len(top) < 20 else heapq.heappushpop)(top, item)
    for size, path in sorted(top, reverse=True):
        say(f"    {human(size):>10}  {path}")


def storage_report(confirm=True):
    for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        try:
            u = shutil.disk_usage(f"{letter}:\\")
        except OSError:
            continue
        bar = "█" * int(30 * u.used / u.total)
        say(f"    {letter}:  [{bar:<30}] {human(u.used)} used, {human(u.free)} free")
    say("\n  Your folders:")
    for n in ("Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos", "AppData"):
        if (HOME / n).is_dir():
            say(f"    {n:<10} {human(size_of(HOME / n)):>10}")


# ---------------------------------------------------------------- menu

# Only regenerable caches. Recycle Bin, leftovers, empty folders, event logs stay manual.
SAFE_ALL = (temp_folder, windows_temp, browser_cache, thumbnails, windows_update, delivery_opt,
            crash_dumps, discord_cache, teams_cache, spotify_cache, steam_cache, fivem_cache,
            java_cache, gpu_cache, flush_dns)


def run_all(confirm=True):
    say("  Clears temp files and app caches. Keeps Recycle Bin, folders, recent files, logs.")
    if not yes("  Run all safe cleaners?"):
        return
    before = shutil.disk_usage(HOME).free
    for task in SAFE_ALL:
        try:
            task(confirm=False)
        except OSError as error:
            say(f"  {task.__name__} failed: {error}")
    say(f"\n  Done. About {human(max(0, shutil.disk_usage(HOME).free - before))} freed.")


def restart_admin(confirm=True):
    if is_admin():
        say("  Already running as administrator.")
        return
    args = subprocess.list2cmdline([os.path.abspath(__file__)])
    if ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, args, None, 1) > 32:
        sys.exit()
    say("  Elevation cancelled.")


MENU = [
    ("Clear temp folder", temp_folder), ("Clear Windows temp *", windows_temp),
    ("Clear prefetch *", prefetch), ("Clear browser caches", browser_cache),
    ("Clear thumbnail cache", thumbnails), ("Clear Windows Update *", windows_update),
    ("Clear Delivery Optim. *", delivery_opt), ("Clear crash dumps", crash_dumps),
    ("Clear GPU shader cache", gpu_cache), ("Clear Discord cache", discord_cache),
    ("Clear Teams cache", teams_cache), ("Clear Spotify cache", spotify_cache),
    ("Clear Steam cache", steam_cache), ("Clear FiveM cache", fivem_cache),
    ("Clear Java cache", java_cache), ("Clear recent files", recent_files),
    ("Flush DNS cache", flush_dns), ("Clear event logs *", event_logs),
    ("Empty Recycle Bin", recycle_bin), ("Delete empty folders", empty_folders),
    ("Find leftover app folders", leftovers), ("Find large files", large_files),
    ("Storage report", storage_report), ("Run all safe cleaners", run_all),
    ("Restart as admin", restart_admin), ("Exit", None),
]


def title():
    """CLEANER, shaded purple on the left to pink on the right."""
    lines = [" " + " ".join(LETTERS[c][row] for c in "CLEANER") for row in range(8)]
    width = len(lines[0]) - 1
    colors = ["\033[38;2;%d;%d;%dm" % tuple(round(a + (b - a) * x / width) for a, b in zip(PURPLE, PINK))
              for x in range(width + 1)]
    return "\n".join("".join(c + ch for c, ch in zip(colors, line)) for line in lines) + R


def banner():
    os.system("cls")
    print("\n" + title())
    say(f"\n [ Windows 11 Cleaner ]      [ made by hxpedz ]      [ * = needs admin ]\n")
    half = (len(MENU) + 1) // 2
    for i in range(half):
        row = ""
        for j in (i, i + half):
            if j < len(MENU):
                row += f"{D}[{G}{j + 1:02}{D}]{G} {MENU[j][0]:<34}"
        print(row + R)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    os.system("title [+] Win11 Cleaner")
    while True:
        banner()
        user = "root" if is_admin() else "user"
        choice = ask(f"\n┌──(Cleaner㉿{user})-[~]\n└─$ ")
        if not choice.isdigit() or not 1 <= int(choice) <= len(MENU):
            continue
        name, action = MENU[int(choice) - 1]
        if action is None:
            break
        say()
        try:
            action()
        except KeyboardInterrupt:
            say("\n  Cancelled.")
        except OSError as error:
            say(f"  Error: {error}")
        ask("\n  Press Enter to return...")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print(R)
