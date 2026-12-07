"""Install the release and exercise its real account-free launcher."""

import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import urllib.error
import urllib.request


ROOT = Path(__file__).resolve().parents[1]
HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def check_dashboard(base):
    with HTTP.open(base, timeout=2) as response:
        assert response.status == 200 and '<div id="root"></div>' in response.read().decode()
    for path in ("session", "catalog", "admin", "web-offers"):
        with HTTP.open(f"{base}api/{path}", timeout=2) as response:
            data = json.load(response)
            assert not response.headers.get("Set-Cookie")
        if path == "session":
            assert data["auth_required"] is False
    try:
        HTTP.open(urllib.request.Request(base + "api/admin", headers={"Host": "external.invalid"}), timeout=2)
    except urllib.error.HTTPError as error:
        assert error.code == 403
    else:
        raise AssertionError("A request with an external host was accepted")
    try:
        HTTP.open(urllib.request.Request(base + "api/profiles", data=b"{}", method="POST"), timeout=2)
    except urllib.error.HTTPError as error:
        assert error.code == 403
    else:
        raise AssertionError("A profile request without the application header was accepted")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--launcher", type=Path, help="Test an already installed native package.")
    launcher = parser.parse_args().launcher
    if launcher:
        launcher = launcher.absolute()
    with TemporaryDirectory(prefix="DDR5 test ") as temp:
        home = Path(temp)
        sources = home / "sources.toml"
        sources.write_text("source = []\n", encoding="utf-8")
        env = os.environ | {"LOCALAPPDATA": temp, "XDG_DATA_HOME": temp, "HUNTER_SOURCES": str(sources)}
        installation = home / "DDR5-Deal-Hunter"
        if launcher is None:
            installer = [sys.executable, "install.py"] if os.name == "nt" else ["sh", "install-linux.sh"]
            subprocess.run([*installer, "--no-shortcut"], cwd=ROOT, env=env, check=True)
            launcher = installation / ("Start DDR5 Deal Hunter.cmd" if os.name == "nt" else "start-ddr5-deal-hunter")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        if os.name == "nt":
            command = f'cmd.exe /d /c call "{launcher}" --no-browser --port {port}'
        else:
            command = [str(launcher), "--no-browser", "--port", str(port)]
        with subprocess.Popen(command, cwd=home, env=env, stdin=subprocess.DEVNULL) as server:
            try:
                base = f"http://127.0.0.1:{port}/"
                deadline = time.monotonic() + 30
                while time.monotonic() < deadline:
                    try:
                        check_dashboard(base)
                        assert (installation / "data/hunter.sqlite3").is_file()
                        print("The installed dashboard and administration work without an account.")
                        break
                    except urllib.error.URLError as error:
                        if isinstance(error, urllib.error.HTTPError) or server.poll() is not None:
                            raise
                        time.sleep(0.25)
                else:
                    raise RuntimeError("The installed bot did not start")
            finally:
                if os.name == "nt" and server.poll() is None:
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)], check=False)
                elif server.poll() is None:
                    server.terminate()
                server.wait(timeout=10)


if __name__ == "__main__":
    main()
