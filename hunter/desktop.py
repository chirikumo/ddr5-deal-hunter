import html
import json
import os
import shutil
import subprocess


def notifications_available():
    if os.name == "nt":
        return bool(shutil.which("powershell.exe"))
    return bool(os.environ.get("DBUS_SESSION_BUS_ADDRESS") and shutil.which("notify-send"))


WINDOWS_BALLOON = r"""
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [System.Text.Encoding]::UTF8
$message = ConvertFrom-Json -InputObject ([Console]::In.ReadToEnd())
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$icon = New-Object System.Windows.Forms.NotifyIcon
try {
    $icon.Icon = [System.Drawing.SystemIcons]::Information
    $icon.Text = 'DDR5 Deal Hunter'
    $icon.Visible = $true
    $icon.ShowBalloonTip(5000, $message.title, $message.body, [System.Windows.Forms.ToolTipIcon]::Info)
    Start-Sleep -Seconds 6
} finally {
    $icon.Dispose()
}
"""


def send_desktop(message):
    if message.kind == "offer":
        fields = message.payload["fields"]
        merchant = fields["Marchand"]
        score = message.payload["score"]
        total = "Total livré estimé" if "Port standard estimé" in fields else "Total livré"
        body = f"{merchant} · {total} · Score {score}/100\nVoir l’offre dans Alertes."
    else:
        body = message.body
    if os.name == "nt":
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", WINDOWS_BALLOON],
            input=json.dumps({"title": message.subject, "body": body}),
            encoding="utf-8", check=True, capture_output=True, timeout=16,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        return
    subprocess.run(
        ["notify-send", "--app-name=DDR5 Deal Hunter", "--icon=dialog-information", "--",
         message.subject, html.escape(body, quote=False)],
        check=True, capture_output=True, timeout=8,
    )
