from datetime import datetime
from email.message import EmailMessage
from email.utils import formatdate
import html
import smtplib
import ssl
from zoneinfo import ZoneInfo

from .analytics import band
from .db import Message
from .profiles import cas_ns


def eur(cents):
    return "inconnu" if cents is None else f"{cents / 100:.2f} €".replace(".", ",")


def offer_message(cfg, source, product, listing, score, assessment, causes, stamp):
    s = product.specs
    cas = cas_ns(s)
    promo = listing.extra
    port_label = "Port standard estimé" if promo.get("shipping_estimated") else "Port"
    total_label = "Total livré estimé, TTC France" if promo.get("shipping_estimated") else "Total livré en France TTC"
    fields = {
        "Produit": product.name, "Marque": product.brand, "Capacité": "32 Go (2 × 16 Go) DDR5",
        "Fréquence": f"{s['speed']} MT/s" if s.get("speed") else "inconnue",
        "Latence": f"CL{s['cl']} · {cas:.2f} ns" if cas else "inconnue",
        "AMD EXPO": {True: "oui", False: "non"}.get(s.get("expo"), "non renseigné"),
        "Intel XMP 3.0": {True: "oui", False: "non"}.get(s.get("xmp"), "non renseigné"),
        "Prix du kit TTC": eur(listing.price), port_label: eur(listing.shipping),
        total_label: eur(listing.total), "Prix par Go livré": eur(assessment["per_gb"]),
        "Prix moyen précédent sur 30 jours": eur(assessment["history"]["average"]),
        "Plancher observé sur 365 jours": eur(assessment["record"]),
        "Économie face à la médiane 30 j": f"{assessment['saving']:+.1f} %" if assessment["saving"] is not None else "données insuffisantes",
        "Marchand": source.name, "Vendeur": listing.seller or (source.name if promo.get("sale_direct") else "non confirmé"),
        "Stock communiqué": {"in_stock": "en stock", "preorder": "précommande"}.get(listing.stock, "non confirmé"),
        "Code éventuel": promo.get("coupon") or "aucun communiqué",
        "Score": f"{score}/100 · {band(score)} · confiance {assessment['confidence']}",
        "Profils": " · ".join(f"{name} ({cause})" for name, cause in causes),
        "Détection": datetime.fromtimestamp(stamp, ZoneInfo(cfg.timezone)).strftime("%d/%m/%Y %H:%M:%S %Z"),
    }
    details = "\n".join(f"{name} : {value}" for name, value in fields.items())
    subject = f"{band(score)} DDR5 · {product.name[:160]} · {eur(listing.total)}"
    body = f"{details}\n\n" + "\n".join(assessment["reasons"]) + f"\n\nProduit : {listing.url}"
    return Message(kind="offer", subject=subject, body=body, payload={
        "listing_id": listing.id, "product_id": product.id, "product": product.name, "source": source.id,
        "score": score, "total": listing.total, "url": listing.url, "image": product.image,
        "coupon": promo.get("coupon"), "promo_end": promo.get("promo_end"), "stock": listing.stock,
        "checks": [], "fields": fields, "reasons": assessment["reasons"],
    }, created_at=stamp, next_at=stamp)


def send(cfg, row, message_id):
    message = EmailMessage()
    message["From"] = cfg.mail_from
    message["To"] = cfg.mail_to
    message["Subject"] = row.subject
    message["Date"] = formatdate(row.created_at, localtime=False, usegmt=True)
    message["Message-ID"] = message_id
    message.set_content(row.body)
    if row.kind == "offer":
        p = row.payload
        pairs = "".join(f"<p><strong>{html.escape(label)}</strong> {html.escape(str(value))}</p>"
                        for label, value in p["fields"].items())
        image = f'<img src="{html.escape(p["image"], quote=True)}" width="160" alt="Photo du kit DDR5">' if p.get("image") else ""
        reasons = "".join(f"<li>{html.escape(reason)}</li>" for reason in p["reasons"])
        url = html.escape(p["url"], quote=True)
        message.add_alternative(
            f'<html lang="fr"><body><h1>{html.escape(row.subject)}</h1>{image}{pairs}'
            f'<ul>{reasons}</ul><p><a href="{url}">Voir le produit</a></p></body></html>', subtype="html")
    tls = ssl.create_default_context()
    if cfg.mail_mode == "ssl":
        client = smtplib.SMTP_SSL(cfg.mail_host, cfg.mail_port, timeout=15, context=tls)
    elif cfg.mail_mode == "starttls":
        client = smtplib.SMTP(cfg.mail_host, cfg.mail_port, timeout=15)
    else:
        raise ValueError("Mode SMTP invalide")
    with client:
        if cfg.mail_mode == "starttls":
            client.starttls(context=tls)
        if cfg.mail_user:
            client.login(cfg.mail_user, cfg.mail_password)
        client.send_message(message)
