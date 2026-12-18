"""Start everything for testing on a phone: the server, sk8bot and the app.

    dev.cmd            (Windows: from the sk8 folder, or double-click it)
    dev.cmd nobot      without the practice bot

In order: installs anything new since your last git pull, updates the local
database, points the app at this PC's Wi-Fi address (it rewrites app/.env),
checks that Windows will let the phone in and offers to fix it, then opens the
server and sk8bot in their own windows and runs the app here, with the QR code
for Expo Go. Ctrl+C here stops all three.
"""
import base64
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND, APP = ROOT / "backend", ROOT / "app"
WINDOWS = os.name == "nt"
VENV_PYTHON = r".venv\Scripts\python.exe" if WINDOWS else ".venv/bin/python"  # from backend/
PYTHON = str(BACKEND / VENV_PYTHON)
NPM = "npm.cmd" if WINDOWS else "npm"
PORT = 8000

# Windows Firewall: what stops a phone reaching this PC, and the fix (needs admin).
CHECK = r"""
$ErrorActionPreference = 'SilentlyContinue'
$public = @(Get-NetConnectionProfile | Where-Object { $_.IPv4Connectivity -eq 'Internet' -and $_.NetworkCategory -eq 'Public' }).Count
$rule = @(Get-NetFirewallRule -DisplayName 'SK8 testing').Count
$blocks = @(Get-NetFirewallRule -Direction Inbound -Action Block -Enabled True | Where-Object { $_.DisplayName -match 'python|node' }).Count
"public=$public"
"rule=$rule"
"blocks=$blocks"
"""
FIX = r"""
Get-NetConnectionProfile | Where-Object { $_.IPv4Connectivity -eq 'Internet' } | Set-NetConnectionProfile -NetworkCategory Private
if (-not (Get-NetFirewallRule -DisplayName 'SK8 testing' -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -DisplayName 'SK8 testing' -Direction Inbound -Protocol TCP -LocalPort 8000,8081 -Profile Private -Action Allow | Out-Null
}
Get-NetFirewallRule -Direction Inbound -Action Block -Enabled True | Where-Object { $_.DisplayName -match 'python|node' } | Disable-NetFirewallRule
"""


def say(text: str) -> None:
    print(f"\n== {text}", flush=True)


def lan_address() -> str:
    """The address phones on the same Wi-Fi use for this PC."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("8.8.8.8", 80))  # picks the route out; sends nothing
            return probe.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def server_running() -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/v1/health", timeout=1):
            return True
    except OSError:
        return False


def prepare_backend() -> None:
    say("Server: installing anything new, updating the database")
    if shutil.which("uv"):
        subprocess.run(["uv", "pip", "install", "--quiet", "-r", "requirements.txt"], cwd=BACKEND, check=True)
    subprocess.run([PYTHON, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, check=True)


def prepare_app(ip: str) -> None:
    say("App: installing anything new")
    if not shutil.which(NPM):
        sys.exit("Node.js isn't installed. Run: winget install OpenJS.NodeJS.LTS, then open a new window.")
    lock, installed = APP / "package-lock.json", APP / "node_modules" / ".package-lock.json"
    if not installed.exists() or installed.stat().st_mtime < lock.stat().st_mtime:
        subprocess.run([NPM, "ci"], cwd=APP, check=True)
    (APP / ".env").write_text(f"EXPO_PUBLIC_API_URL=http://{ip}:{PORT}\n")


def powershell(script: str) -> str:
    encoded = base64.b64encode(script.encode("utf-16-le")).decode()
    try:
        return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
                              capture_output=True, text=True, timeout=120).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def why_phone_is_blocked() -> list[str]:
    """What would stop the phone reaching this PC. Empty if nothing (or no way to tell)."""
    found = dict(line.strip().split("=", 1) for line in powershell(CHECK).splitlines() if "=" in line)
    reasons = []
    if found.get("public", "0") != "0":
        reasons.append("your Wi-Fi is set to Public")
    if found.get("rule") == "0":
        reasons.append("ports 8000 and 8081 are closed")
    if found.get("blocks", "0") != "0":
        reasons.append("Windows is blocking Python or Node")
    return reasons


def let_the_phone_in() -> None:
    reasons = why_phone_is_blocked()
    if not reasons:
        return
    say("Your phone probably can't reach this PC: " + "; ".join(reasons) + ".")
    print("   The fix marks your Wi-Fi as Private and opens ports 8000 and 8081 on")
    print("   private networks only. Windows will ask for permission.")
    if input("   Fix it now? [Y/n] ").strip().lower() not in ("", "y", "yes"):
        return
    fix = base64.b64encode(FIX.encode("utf-16-le")).decode()
    powershell(f"Start-Process powershell -Verb RunAs -Wait -ArgumentList '-NoProfile','-EncodedCommand','{fix}'")
    still = why_phone_is_blocked()
    print("   Done." if not still else "   Still blocked: " + "; ".join(still) + ".")


def open_window(title: str, command: str, cwd: Path) -> subprocess.Popen:
    """Run a command in its own console window, which stays open if it crashes."""
    if WINDOWS:
        return subprocess.Popen(f"cmd /k title {title} && {command}", cwd=cwd,
                                creationflags=subprocess.CREATE_NEW_CONSOLE)
    return subprocess.Popen(command, cwd=cwd, shell=True, start_new_session=True)


def stop(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    if WINDOWS:  # the whole tree: cmd, the venv launcher, python or node
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
        return
    try:
        os.killpg(process.pid, signal.SIGTERM)  # a "window": its own process group
    except ProcessLookupError:
        process.terminate()  # the app, in this terminal


def main(args: list[str]) -> None:
    ip = lan_address()
    prepare_backend()
    prepare_app(ip)
    if WINDOWS:
        let_the_phone_in()

    started: list[subprocess.Popen] = []
    try:
        if server_running():
            say(f"A server is already running on port {PORT}: using it")
        else:
            say("Starting the server and sk8bot in their own windows")
            uvicorn = f"{VENV_PYTHON} -m uvicorn app.main:app --host 0.0.0.0 --port {PORT}"
            started.append(open_window("SK8 server", uvicorn, BACKEND))
            if "nobot" not in args:
                started.append(open_window("sk8bot", f"{VENV_PYTHON} -m app.bot", BACKEND))
            for _ in range(40):
                if server_running():
                    break
                time.sleep(0.5)
            else:
                print("   The server hasn't answered yet: look at the SK8 server window.")

        say(f"Phone check, open this in the phone's browser: http://{ip}:{PORT}/api/v1/health")
        print("   It should say healthy. Then scan the QR code below with Expo Go.", flush=True)
        app = subprocess.Popen([NPM, "start"], cwd=APP,
                               env={**os.environ, "REACT_NATIVE_PACKAGER_HOSTNAME": ip})
        started.append(app)
        while app.poll() is None:
            time.sleep(0.5)  # unlike wait(), lets Ctrl+C through on Windows
    except KeyboardInterrupt:
        pass
    finally:
        for process in reversed(started):
            stop(process)
        say("Stopped")


if __name__ == "__main__":
    main(sys.argv[1:])
