import html
import subprocess


def send_desktop(message):
    if message.kind == "offer":
        fields = message.payload["fields"]
        merchant = fields["Marchand"]
        score = message.payload["score"]
        total = "Total livré estimé" if "Port standard estimé" in fields else "Total livré"
        body = f"{merchant} · {total} · Score {score}/100\nVoir l’offre dans Alertes."
    else:
        body = message.body
    subprocess.run(
        ["notify-send", "--app-name=DDR5 Deal Hunter", "--icon=dialog-information", "--",
         message.subject, html.escape(body, quote=False)],
        check=True, capture_output=True, timeout=8,
    )
