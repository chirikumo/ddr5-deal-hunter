"""Install the desktop launcher and local service for the current user."""

import argparse
from importlib.util import find_spec
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import venv

from desktop.install import exec_argument


ROOT = Path(__file__).resolve().parent


def data_home():
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local")
    xdg = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    return xdg if xdg.is_absolute() else Path.home() / ".local/share"


def frontend(target):
    if (ROOT / "web/dist/index.html").is_file():
        shutil.copytree(ROOT / "web/dist", target)
        return
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        raise RuntimeError("Node.js and npm are required for the source archive. The GitHub release includes the built dashboard.")
    with TemporaryDirectory(prefix="frontend-", dir=target.parent.parent) as temp:
        source = Path(temp) / "web"
        shutil.copytree(ROOT / "web", source, ignore=shutil.ignore_patterns("dist", "node_modules"))
        subprocess.run([npm, "ci", "--no-audit", "--no-fund"], cwd=source, check=True)
        subprocess.run([npm, "run", "build"], cwd=source, check=True)
        shutil.copytree(source / "dist", target)


def install_launcher(home):
    if os.name == "nt":
        launcher = home / "Start DDR5 Deal Hunter.cmd"
        text = ('@echo off\nsetlocal\nset "DDR5_HOME=%~dp0"\n'
                'cd /d "%DDR5_HOME%app" || exit /b 1\n'
                '"%DDR5_HOME%.venv\\Scripts\\python.exe" -m hunter.local --data-dir "%DDR5_HOME%data" --config "%DDR5_HOME%.env" %*\n'
                'set "DDR5_EXIT=%ERRORLEVEL%"\n'
                'if not "%DDR5_EXIT%"=="0" if "%~1"=="" pause\n'
                'exit /b %DDR5_EXIT%\n')
        launcher.write_text(text, encoding="ascii", newline="\r\n")
    else:
        launcher = home / "start-ddr5-deal-hunter"
        launcher.write_text('''#!/bin/sh
set -eu
home_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$home_dir/app"
exec "$home_dir/.venv/bin/python" -m hunter.local --data-dir "$home_dir/data" --config "$home_dir/.env" "$@"
''', encoding="utf-8")
        launcher.chmod(0o755)
    return launcher


def install_shortcut(launcher):
    if os.name == "nt":
        script = """
$ErrorActionPreference = 'Stop'
$menu = [Environment]::GetFolderPath('Programs')
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut((Join-Path $menu 'DDR5 Deal Hunter.lnk'))
$link.TargetPath = $env:DDR5_HUNTER_LAUNCHER
$link.WorkingDirectory = Split-Path $env:DDR5_HUNTER_LAUNCHER
$link.Save()
"""
        env = os.environ | {"DDR5_HUNTER_LAUNCHER": str(launcher)}
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script], env=env, check=True)
    else:
        menu = data_home() / "applications"
        menu.mkdir(parents=True, exist_ok=True)
        (menu / "ddr5-deal-hunter-local.desktop").write_text(
            "[Desktop Entry]\nType=Application\nName=DDR5 Deal Hunter\n"
            "Comment=Track prices for desktop DDR5 2 × 16 GB kits\n"
            f"Exec={exec_argument(str(launcher))}\nTerminal=true\nCategories=Utility;\n",
            encoding="utf-8",
        )


def install(home):
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    current_app = home / "app"
    with TemporaryDirectory(prefix="setup-", dir=home) as temp:
        staging = Path(temp) / "app"
        shutil.copytree(ROOT / "hunter", staging / "hunter", ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("sources.toml", "requirements.txt"):
            shutil.copyfile(ROOT / name, staging / name)
        frontend(staging / "web/dist")
        environment = home / ".venv"
        python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        pip = python.with_name("pip.exe" if os.name == "nt" else "pip")
        if not pip.is_file():
            try:
                venv.EnvBuilder(with_pip=True).create(environment)
            except subprocess.CalledProcessError:
                if find_spec("virtualenv") is None:
                    raise RuntimeError("Install your distribution's venv or virtualenv package and retry.") from None
                subprocess.run([sys.executable, "-m", "virtualenv", str(environment)], check=True)
        subprocess.run([str(python), "-m", "pip", "install", "-r", str(staging / "requirements.txt")], check=True)
        old_app = Path(temp) / "previous-app"
        if current_app.exists():
            current_app.rename(old_app)
        try:
            staging.rename(current_app)
        except OSError:
            if old_app.exists():
                old_app.rename(current_app)
            raise
    return install_launcher(home)


def main():
    parser = argparse.ArgumentParser(description="Install DDR5 Deal Hunter for the current user.")
    parser.add_argument("--no-shortcut", action="store_true", help="Skip the optional application menu shortcut.")
    args = parser.parse_args()
    if sys.version_info < (3, 11):
        parser.error("Python 3.11 or newer is required.")
    if sys.platform != "linux" and os.name != "nt":
        parser.error("This installer supports Linux and Windows.")
    home = data_home() / "DDR5-Deal-Hunter"
    try:
        launcher = install(home)
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Installation failed: {error}\n")
    if not args.no_shortcut:
        try:
            install_shortcut(launcher)
        except (OSError, subprocess.SubprocessError) as error:
            print(f"The application is installed. The menu shortcut could not be created: {error}", file=sys.stderr)
    print(f"Installed for the current user. Start it with {launcher}")
    print(f"Data and optional .env configuration are stored under {home}")


if __name__ == "__main__":
    main()
