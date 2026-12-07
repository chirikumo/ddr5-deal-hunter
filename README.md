# DDR5 Deal Hunter

DDR5 Deal Hunter monitors prices for new **desktop DDR5 kits with exactly two 16 GB modules**. It checks eleven retailers, compares prices delivered to mainland France, and sends desktop or email alerts. The dashboard is in French. Collection runs on your computer without Codex, an AI subscription, a retailer account, or an app account.

## Install on your computer

Download **DDR5-Deal-Hunter-Setup.zip** from [GitHub Releases](https://github.com/chirikumo/ddr5-deal-hunter/releases/latest) and extract it. The download is public. Install [Python 3.11 or later](https://www.python.org/downloads/) with `venv` and `pip` if you do not already have it. The installer downloads Python packages and installs the app for your current user.

| System | Installation | Launch |
| --- | --- | --- |
| Windows 10 or 11 | Double-click `install-windows.cmd`. | Open **DDR5 Deal Hunter** from the Start menu. |
| Linux | Open a terminal in the extracted folder and run `sh install-linux.sh`. | Open **DDR5 Deal Hunter** from the applications menu, or run `"${XDG_DATA_HOME:-$HOME/.local/share}/DDR5-Deal-Hunter/start-ddr5-deal-hunter"`. |

The launcher starts the bot and opens [the local dashboard](http://127.0.0.1:8000/). The dashboard and its administration page open directly without a password. Keep the bot window open and the computer awake and connected while monitoring. You can close the browser. Closing the bot window stops collection.

The Linux installer uses a POSIX shell and works with a supported Python runtime across distributions. It requires no systemd service. On Debian or Ubuntu, install `python3`, `python3-venv`, and `python3-pip` if needed. On Fedora, install `python3` and `python3-pip`. On Arch or CachyOS, install `python` and `python-pip`. On Alpine, install `python3`, `py3-pip`, and `py3-virtualenv` if needed. Package availability depends on your distribution release and CPU. The release includes the built dashboard. Building from a Git clone or the GitHub-generated source archive also requires [Node.js 24 and npm](https://nodejs.org/en/download).

### Update and keep your data

Stop the bot, extract the newer release and run the same installer. Your database and configuration stay in the per-user installation directory.

- Windows uses `%LOCALAPPDATA%\DDR5-Deal-Hunter`.
- Linux uses `${XDG_DATA_HOME:-$HOME/.local/share}/DDR5-Deal-Hunter`.

The `data` subdirectory holds SQLite and its backups. Place any optional `.env` next to it. The Windows launcher is also available as `Start DDR5 Deal Hunter.cmd` inside the installation directory. If port 8000 is occupied, run the launcher from a terminal with `--port 8001` and open [port 8001](http://127.0.0.1:8001/).

## Monitor prices and receive alerts

- **Catalogue** lists the monitored kits. **Offres de la veille Web** shows up to twelve verified in-stock offers, sorted by delivered price, with no price cap. A delivered total includes VAT and mainland France shipping.
- **Administration** shows each retailer's last and next collection. Public collections run every 30 minutes by default. The bot rotates through product pages and respects the retailer's access rules and retry delays. [Retailer coverage and limitations](docs/sources.md)
- **Profils** sets alert conditions and score thresholds. A favourite can have its own delivered-price target. **Alertes** shows notification history.
- The desktop installer enables notifications where supported. Linux requires `notify-send` and a graphical session with a notification service. Windows uses Windows PowerShell and the desktop notification area. Use **Administration → Tester la notification de bureau** to check your setup.
- To send email, put `SMTP_HOST`, `SMTP_PORT`, `SMTP_MODE`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, and `SMTP_TO` in your local `.env`, restart and select **Tester l’e-mail**. Email becomes the delivery channel when configured. Keep SMTP credentials in that file. [Configuration template](.env.example)

## Deploy a shared server

The installers bind to `127.0.0.1` and accept local requests. For a shared dashboard, use the authenticated [Docker deployment guide](docs/deployment.md). It covers local Docker Compose, a server with HTTPS, backups, and restoration.

## Develop and test

Install Python 3.11 or later and Node.js 24. Build the dashboard and run the tests from the project directory.

```sh
python -m pip install -r requirements-dev.txt
npm --prefix web ci
npm --prefix web run build
python -m pytest
python -m hunter.local
```

Run `npm --prefix web run dev` in a second terminal to use Vite's development server. The backend uses FastAPI and SQLite. The dashboard uses React, TypeScript, Tailwind and Recharts. The [validation guide](docs/validation.md) describes the checks and test commands. [Optional Linux Qt viewer](desktop/README.md)
