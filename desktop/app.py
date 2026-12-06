import json
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import ProxyHandler, build_opener

from PySide6.QtCore import QStandardPaths, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QIcon
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QFileDialog, QMainWindow, QMessageBox


APP_ID = "ddr5-deal-hunter"
APP_NAME = "DDR5 Deal Hunter"
SERVER = "http://127.0.0.1:8000"
LOCAL_HTTP = build_opener(ProxyHandler({}))


def server_ready():
    try:
        with LOCAL_HTTP.open(f"{SERVER}/healthz", timeout=1) as response:
            return response.status == 200 and json.load(response) == {"ok": True}
    except (OSError, ValueError):
        return False


def start_server():
    if server_ready():
        return True
    try:
        subprocess.run(["systemctl", "--user", "start", f"{APP_ID}.service"],
                       check=True, capture_output=True, timeout=8)
    except (OSError, subprocess.SubprocessError):
        return False
    for _ in range(10):
        if server_ready():
            return True
        time.sleep(0.3)
    return False


def local_page(url):
    return (url.scheme(), url.host(), url.port()) == ("http", "127.0.0.1", 8000)


class StorePage(QWebEnginePage):
    def __init__(self, profile, parent):
        super().__init__(profile, parent)
        self.newWindowRequested.connect(self.open_link)

    def acceptNavigationRequest(self, url, navigation_type, is_main_frame):
        if not is_main_frame or local_page(url) or url.toString().startswith(f"blob:{SERVER}/"):
            return True
        if navigation_type == QWebEnginePage.NavigationType.NavigationTypeLinkClicked:
            self.open_external(url)
        return False

    def open_link(self, request):
        if not request.isUserInitiated():
            return
        url = request.requestedUrl()
        if local_page(url):
            self.setUrl(url)
        else:
            self.open_external(url)

    @staticmethod
    def open_external(url):
        if url.scheme() in {"http", "https"} and url.host() and not url.userInfo():
            QDesktopServices.openUrl(url)


class AppWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1240, 850)
        self.setMinimumSize(420, 400)
        self.profile = QWebEngineProfile(APP_ID, self)
        self.profile.downloadRequested.connect(self.save_download)
        self.view = QWebEngineView(self)
        self.view.setPage(StorePage(self.profile, self.view))
        self.setCentralWidget(self.view)
        for label, shortcuts, handler in (
            ("Actualiser", ["Ctrl+R", "F5"], self.view.reload),
            ("Précédent", ["Alt+Left"], self.view.back),
            ("Suivant", ["Alt+Right"], self.view.forward),
        ):
            action = QAction(label, self)
            action.setShortcuts(shortcuts)
            action.triggered.connect(handler)
            self.addAction(action)
        self.view.load(QUrl(SERVER))

    def save_download(self, download):
        downloads = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
        default = Path(downloads) / Path(download.downloadFileName()).name
        path, _ = QFileDialog.getSaveFileName(self, "Enregistrer le fichier", str(default))
        if path:
            target = Path(path)
            download.setDownloadDirectory(str(target.parent))
            download.setDownloadFileName(target.name)
            download.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_ID)
    app.setApplicationDisplayName(APP_NAME)
    app.setDesktopFileName(APP_ID)
    app.setWindowIcon(QIcon(str(Path(__file__).with_name("ddr5-deal-hunter.png"))))
    if not start_server():
        QMessageBox.warning(None, APP_NAME, f"Le bot local ne répond pas sur {SERVER}. Vérifie que le service DDR5 Deal Hunter est installé.")
        return 1
    window = AppWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
