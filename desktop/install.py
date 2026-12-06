import os
from pathlib import Path
import shutil
import sys


def exec_argument(value):
    # Protect the argument from Desktop Entry parsing and field-code expansion.
    value = value.replace("\\", "\\\\\\\\").replace("%", "%%")
    for character in ('"', '`', '$'):
        value = value.replace(character, "\\\\" + character)
    return f'"{value}"'


def main():
    try:
        from PySide6 import QtWebEngineWidgets  # noqa: F401
    except ImportError:
        print("Installe PySide6 avec le module Qt WebEngine, puis relance cet installateur.", file=sys.stderr)
        return 1

    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    if not data.is_absolute():
        data = Path.home() / ".local/share"
    source = Path(__file__).resolve().parent
    folder = data / "ddr5-deal-hunter"
    applications = data / "applications"
    folder.mkdir(parents=True, exist_ok=True)
    applications.mkdir(parents=True, exist_ok=True)
    for filename in ("app.py", "ddr5-deal-hunter.png"):
        shutil.copyfile(source / filename, folder / filename)

    launcher = applications / "ddr5-deal-hunter.desktop"
    icon = str(folder / "ddr5-deal-hunter.png").replace("\\", "\\\\")
    launcher.write_text(
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=DDR5 Deal Hunter\n"
        "Comment=Surveiller les prix des kits DDR5 2 × 16 Go\n"
        f"Exec={exec_argument(sys.executable)} {exec_argument(str(folder / 'app.py'))}\n"
        f"Icon={icon}\n"
        "Terminal=false\n"
        "Categories=Utility;\n"
        "StartupWMClass=ddr5-deal-hunter\n",
        encoding="utf-8",
    )
    print("DDR5 Deal Hunter est installé. Ouvre-le depuis le menu des applications.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
