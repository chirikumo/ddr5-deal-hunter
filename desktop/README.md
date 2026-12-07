# Optional Qt viewer for Linux

The [standard installer](../README.md#install-on-your-computer) opens the local dashboard in your browser. This optional client places the same dashboard in a separate Qt window. Start the monitoring bot first. The viewer connects to `127.0.0.1:8000`, and closing it leaves the bot running.

Install PySide6 with Qt WebEngine for your Python interpreter. On CachyOS or Arch, the relevant packages are `pyside6` and `qt6-webengine`. Run `python3 desktop/install.py` from a checkout or `python3 install.py` from the extracted Qt viewer archive. Open **DDR5 Deal Hunter** from the applications menu.

On an account-free local installation, the dashboard opens directly. A shared installation uses the configured dashboard credentials. Retailer links open in your default browser. Download database backups through **Administration** and press **F5** to reload the viewer.
