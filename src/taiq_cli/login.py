"""Capture a completed web login from an isolated Chromium browser profile."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import websocket


def _browser_path(override: str | None) -> str:
    requested = override or os.environ.get("TAIQ_BROWSER")
    if requested:
        found = shutil.which(requested) or (requested if Path(requested).is_file() else None)
        if found:
            return found
        raise ValueError(f"Browser not found: {requested}")
    candidates = ["chrome", "msedge", "chromium", "chromium-browser"]
    if os.name == "nt":
        roots = [os.environ.get("PROGRAMFILES", ""), os.environ.get("PROGRAMFILES(X86)", ""),
                 os.environ.get("LOCALAPPDATA", "")]
        candidates += [str(Path(root) / relative) for root in roots if root for relative in (
            "Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe")]
    else:
        candidates += ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                       "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"]
    for candidate in candidates:
        found = shutil.which(candidate) or (candidate if Path(candidate).is_file() else None)
        if found:
            return found
    raise ValueError("Chrome, Edge, or Chromium is required for browser login; "
                     "use --browser PATH or TAIQ_BROWSER to select one")


def _devtools_socket(profile: Path, process: subprocess.Popen, deadline: float) -> websocket.WebSocket:
    active = profile / "DevToolsActivePort"
    startup_deadline = min(deadline, time.monotonic() + 20)
    while time.monotonic() < startup_deadline:
        if active.is_file():
            lines = active.read_text(encoding="utf-8").splitlines()
            if len(lines) >= 2:
                try:
                    return websocket.create_connection(
                        f"ws://127.0.0.1:{int(lines[0])}{lines[1]}", timeout=10,
                        origin="http://127.0.0.1")
                except (OSError, ValueError, websocket.WebSocketException) as exc:
                    raise RuntimeError(f"Could not connect to browser login: {exc}") from exc
        if process.poll() is not None:
            raise RuntimeError("The login browser closed before it was ready")
        time.sleep(0.1)
    raise RuntimeError("The login browser did not start its local control port")


def _cdp(ws: websocket.WebSocket, command_id: int, method: str) -> dict:
    try:
        ws.send(json.dumps({"id": command_id, "method": method}))
        while True:
            response = json.loads(ws.recv())
            if response.get("id") == command_id:
                if "error" in response:
                    raise RuntimeError(f"Browser login failed: {response['error'].get('message', 'unknown error')}")
                return response.get("result", {})
    except (OSError, ValueError, websocket.WebSocketException) as exc:
        raise RuntimeError(f"Lost the login browser connection: {exc}") from exc


def _session_cookies(cookies: list[dict], host: str) -> list[str]:
    hosts = {host}
    if host in {"localhost", "127.0.0.1", "::1"}:
        hosts.update({"localhost", "127.0.0.1", "::1"})
    result = []
    for item in cookies:
        domain = item.get("domain", "").lstrip(".")
        if item.get("name") == "session" and item.get("value") and domain and any(
            current == domain or current.endswith("." + domain) for current in hosts
        ):
            result.append(f"session={item['value']}")
    return result


def _signed_in(client: httpx.Client, origin: str, cookie: str) -> bool:
    try:
        response = client.get(origin + "/api/workspaces", headers={"Cookie": cookie})
        if response.status_code != 200:
            return False
        workspaces = response.json().get("workspaces", [])
        return any(item.get("owner") and not str(item["owner"]).startswith("guess-")
                   for item in workspaces)
    except (httpx.HTTPError, ValueError, AttributeError):
        return False


def _close_browser(ws: websocket.WebSocket | None, process: subprocess.Popen) -> None:
    if ws is not None:
        try:
            ws.send(json.dumps({"id": 999999, "method": "Browser.close"}))
        except (OSError, websocket.WebSocketException):
            pass
        ws.close()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def browser_login(url: str, timeout: int = 180, browser: str | None = None) -> str:
    """Open the real service origin and read its verified session cookie.

    The temporary browser profile keeps OAuth callbacks on the service origin.
    Its DevTools port is bound to loopback and discarded after sign-in.
    """
    origin = url.rstrip("/")
    parsed = urlsplit(origin)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Profile URL must be an HTTP(S) origin")
    if timeout <= 0:
        raise ValueError("--timeout must be positive")
    executable = _browser_path(browser)
    deadline = time.monotonic() + timeout
    temp_root = Path(tempfile.gettempdir()).resolve()
    profile = Path(tempfile.mkdtemp(prefix="taiq-login-", dir=temp_root)).resolve()
    if profile.parent != temp_root:
        raise RuntimeError("Invalid temporary browser profile path")
    process: subprocess.Popen | None = None
    ws: websocket.WebSocket | None = None
    try:
        process = subprocess.Popen([
            executable, f"--user-data-dir={profile}", "--remote-debugging-address=127.0.0.1",
            "--remote-debugging-port=0", "--remote-allow-origins=http://127.0.0.1",
            "--no-first-run", "--no-default-browser-check", origin + "/login?headless=1",
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"Complete sign-in in the new browser window: {origin}/login?headless=1")
        ws = _devtools_socket(profile, process, deadline)
        checked: set[str] = set()
        with httpx.Client(timeout=5, follow_redirects=False) as client:
            command_id = 1
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise RuntimeError("The login browser was closed before sign-in completed")
                cookies = _cdp(ws, command_id, "Storage.getCookies").get("cookies", [])
                command_id += 1
                for cookie in _session_cookies(cookies, parsed.hostname or ""):
                    if cookie not in checked:
                        checked.add(cookie)
                        if _signed_in(client, origin, cookie):
                            time.sleep(5)  # Leave the CLI success page visible briefly.
                            return cookie
                time.sleep(1)
        raise TimeoutError("Browser sign-in timed out; complete login in the opened window")
    except OSError as exc:
        raise RuntimeError(f"Could not start browser login: {exc}") from exc
    finally:
        if process is not None:
            _close_browser(ws, process)
        for attempt in range(10):
            try:
                shutil.rmtree(profile)
                break
            except OSError:
                if attempt == 9:
                    raise RuntimeError(f"Could not remove temporary login profile: {profile}")
                time.sleep(0.2)
