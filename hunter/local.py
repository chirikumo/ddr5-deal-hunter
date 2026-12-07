"""Run the account-free desktop installation on the loopback interface."""

import argparse
from dataclasses import replace
import os
from pathlib import Path
from threading import Thread
import webbrowser

from dotenv import load_dotenv
import uvicorn

from .api import create_app
from .desktop import notifications_available
from .settings import Settings


class LocalServer(uvicorn.Server):
    def __init__(self, config, open_browser):
        super().__init__(config)
        self.open_browser = open_browser

    async def startup(self, sockets=None):
        await super().startup(sockets)
        if self.started and self.open_browser:
            url = f"http://127.0.0.1:{self.config.port}/"
            Thread(target=webbrowser.open, args=(url,), daemon=True).start()


def main():
    parser = argparse.ArgumentParser(description="Start DDR5 Deal Hunter on this computer.")
    parser.add_argument("--data-dir", type=Path, help="Directory for the SQLite database and backups.")
    parser.add_argument("--config", type=Path, help="Optional configuration file with local SMTP settings.")
    parser.add_argument("--port", type=int, default=os.environ.get("HUNTER_PORT", "8000"))
    parser.add_argument("--no-browser", action="store_true", help="Leave browser launch to the caller.")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    if args.config:
        load_dotenv(args.config)
    settings = Settings.load()
    if not (settings.frontend / "index.html").is_file():
        parser.error("The dashboard has not been built. Run the installer first.")
    notifications = (settings.desktop_notifications if "HUNTER_DESKTOP_NOTIFICATIONS" in os.environ
                     else notifications_available())
    settings = replace(settings, data=args.data_dir or settings.data, local_access=True, secure_cookies=False,
                       desktop_notifications=notifications)
    config = uvicorn.Config(create_app(settings), host="127.0.0.1", port=args.port, proxy_headers=False,
                            workers=1, server_header=False)
    server = LocalServer(config, open_browser=not args.no_browser)
    server.run()
    return 0 if server.started else 1


if __name__ == "__main__":
    raise SystemExit(main())
