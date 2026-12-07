import asyncio
from dataclasses import dataclass, field
from datetime import datetime
import hashlib
import logging
import random
import sqlite3
import smtplib
import subprocess
from time import process_time
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

try:
    import resource
except ImportError:
    resource = None

import httpx
from sqlalchemy import delete, select

from .alerts import evaluate, live_offers, undo_if_latest, has_watch
from .analytics import local_day, market_report
from .collect import config_fingerprint, ingest
from .db import Activity, DAY, LoginSession, Message, Profile, Setting, SourceState, backup_database, message_channel, now
from .desktop import send_desktop
from .mail import eur, send
from .profiles import Criteria, Preferences
from .sources.feeds import FeedError, download
from .sources.public import PublicBatchUnavailable, download_public

LOGGER = logging.getLogger("hunter")

def host_for(url):
    try:
        return urlsplit(url).hostname
    except ValueError:
        return None


def prefs_for(db):
    row = db.get(Setting, "preferences")
    return Preferences.model_validate(row.value) if row else Preferences()


def log(db, text, level="info"):
    db.add(Activity(level=level, text=text))
    getattr(LOGGER, "warning" if level == "error" else "info")(text)


def set_setting(db, key, value):
    current = db.get(Setting, key)
    if current:
        current.value = value
    else:
        db.add(Setting(key=key, value=value))


def boot(db, cfg):
    for source in cfg.sources.values():
        state = db.get(SourceState, source.id)
        fp = config_fingerprint(source)
        if not state:
            state = SourceState(id=source.id, interval=source.interval, enabled=source.configured,
                                next_at=now() + random.randint(10, 90) if source.configured else 0)
            db.add(state)
        if state.fingerprint != fp:
            state.etag = state.modified = None
            if source.configured and state.enabled:
                # A changed configuration must still respect an earlier rate-limit deadline.
                state.next_at = max(state.next_at, now() + 10) if state.failures else max(
                    (state.checked_at or 0) + max(state.interval, source.interval), now() + random.randint(10, 90))
        state.fingerprint = fp
        state.interval = max(state.interval, source.interval)
        if not source.configured:
            state.enabled = False
    if not db.get(Setting, "initialized"):
        for profile in (
            Criteria(name="DDR5 6000 · CL30 · EXPO", min_speed=6000, max_speed=6000, max_cl=30, expo=True),
            Criteria(name="Baisse exceptionnelle", min_score=85, min_discount=25, email=False),
        ):
            db.add(Profile(settings=profile.model_dump()))
        set_setting(db, "initialized", {})


@dataclass
class Service:
    cfg: object
    session: object
    client: httpx.AsyncClient
    wakeup: asyncio.Event
    busy: bool = False
    rescore: bool = True
    started: int = 0
    backup_lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    async def run(self):
        self.started = now()
        while True:
            try:
                await self.step()
            except Exception:
                LOGGER.exception("Échec du cycle du bot")
                with self.session.begin() as db:
                    log(db, "Échec du cycle. Reprise automatique au prochain passage.", "error")
            try:
                await asyncio.wait_for(self.wakeup.wait(), timeout=12)
            except TimeoutError:
                pass
            self.wakeup.clear()

    def trigger(self, *, rescore=False):
        self.rescore = self.rescore or rescore
        self.wakeup.set()

    async def step(self):
        stamp = now()
        cfg = self.cfg
        with self.session() as db:
            due = [(s.id, s.etag, s.modified) for s in db.scalars(select(SourceState).where(
                SourceState.enabled.is_(True), SourceState.next_at <= stamp
            )) if s.id in cfg.sources and cfg.sources[s.id].configured]
        scan_started = stamp if due else None
        if due:
            self.busy = True
            try:
                # Awin legacy feeds share the same service. At most one download per host.
                locks = {}
                for source_id, _, _ in due:
                    locks.setdefault(host_for(cfg.sources[source_id].url), asyncio.Lock())

                async def fetch(source_id, etag, modified):
                    source = cfg.sources[source_id]
                    async with locks[host_for(source.url)]:
                        with self.session.begin() as db:
                            state = db.get(SourceState, source_id)
                            if not state.enabled or max(state.next_at, state.hold_until) > now():
                                return
                            state.checked_at = now()
                            # Persist a provisional deadline before I/O, including on a crash.
                            state.next_at = state.checked_at + state.interval
                            rotation = db.get(Setting, f"public-cursor:{source.id}") if source.adapter == "public" else None
                            cursor = rotation.value.get("offset", 0) if rotation else 0
                        try:
                            if source.adapter == "public":
                                result = await download_public(self.client, source, cursor)
                            else:
                                result = await download(self.client, source, etag, modified)
                        except FeedError as exc:
                            self.failure(source, exc, now())
                            return
                        except Exception:
                            self.failure(source, FeedError("Erreur interne de lecture du flux"), now())
                            LOGGER.error("Erreur interne de lecture pour %s", source.id)
                            return
                        with self.session.begin() as db:
                            state = db.get(SourceState, source_id)
                            finished = now()
                            day = local_day(finished, cfg.timezone)
                            state.details = ingest(db, source, result, finished, day)
                            if result.next_cursor is not None:
                                set_setting(db, f"public-cursor:{source.id}", {"offset": result.next_cursor})
                            state.success_at = finished
                            if source.adapter == "public":
                                state.next_at = max(state.checked_at + state.interval, state.hold_until)
                            else:
                                state.next_at = finished + state.interval + random.randint(10, 60)
                            state.failures = 0
                            state.failure_since = None
                            dated_promo = any(entry.extra["promo_end"] for entry in result.entries or [])
                            state.etag, state.modified = (None, None) if dated_promo else (result.etag, result.modified)
                            log(db, f"{source.name} · {state.details}")
                        self.rescore = True

                for offset in range(0, len(due), 4):
                    await asyncio.gather(*(fetch(*row) for row in due[offset:offset + 4]))
            finally:
                self.busy = False
        stamp = now()
        day = local_day(stamp, cfg.timezone)
        with self.session.begin() as db:
            prefs = prefs_for(db)
            if self.rescore:
                count = evaluate(db, cfg, prefs, stamp, day, before=scan_started)
                if count:
                    log(db, f"{count} alerte(s) DDR5 ajoutée(s) à la file d’envoi")
                self.rescore = False
            sync = db.get(Setting, "maintenance")
            backup_due = not sync or sync.value.get("backup", 0) < stamp - DAY
            self.maintenance_messages(db, prefs, stamp, day)
        if backup_due:
            await self.backup()
        if cfg.offer_channel:
            await self.flush_notifications(now())

    def failure(self, source, error, stamp):
        with self.session.begin() as db:
            state = db.get(SourceState, source.id)
            if isinstance(error, PublicBatchUnavailable):
                set_setting(db, f"public-cursor:{source.id}", {"offset": error.next_cursor})
            state.details = str(error)
            state.failures += 1
            state.failure_since = state.failure_since or stamp
            delay = min(state.interval * 2 ** min(state.failures - 1, 6), max(state.interval, 48 * 3600))
            state.next_at = stamp + max(delay, error.retry_after) + random.randint(10, 60)
            if error.rate_limited:
                host = host_for(source.url)
                for peer in db.scalars(select(SourceState).where(SourceState.enabled.is_(True))):
                    other = self.cfg.sources.get(peer.id)
                    if peer.id != source.id and other and host_for(other.url) == host:
                        peer.hold_until = max(peer.hold_until, state.next_at)
                        peer.next_at = max(peer.next_at, peer.hold_until)
            log(db, f"{source.name} · {error}. Tentative {state.failures}.", "error")

    async def backup(self):
        async with self.backup_lock:
            return await self._backup()

    async def _backup(self):
        try:
            path = await asyncio.to_thread(backup_database, self.cfg.data, self.cfg.backup_keep)
        except (OSError, RuntimeError, sqlite3.Error) as exc:
            with self.session.begin() as db:
                set_setting(db, "maintenance", {"backup": now() - DAY + 3600})
                log(db, f"Sauvegarde interrompue ({type(exc).__name__}).", "error")
            raise RuntimeError("Échec de la sauvegarde") from exc
        with self.session.begin() as db:
            set_setting(db, "maintenance", {"backup": now()})
            db.execute(delete(LoginSession).where(LoginSession.expires < now()))
            db.execute(delete(Activity).where(Activity.at < now() - DAY * 90))
            log(db, f"Sauvegarde locale créée · {path.name}")
        return path

    def maintenance_messages(self, db, prefs, stamp, day):
        if not self.cfg.mail_ready:
            return
        cfg = self.cfg
        for state in db.scalars(select(SourceState).where(SourceState.enabled.is_(True), SourceState.failures > 0)):
            if not state.failure_since or stamp - state.failure_since < prefs.failure_hours * 3600:
                continue
            if state.id not in cfg.sources or not cfg.sources[state.id].configured:
                continue
            setting_key = f"incident:{state.id}"
            notified = db.get(Setting, setting_key)
            if notified and notified.value["start"] == state.failure_since:
                continue
            name = cfg.sources[state.id].name
            db.add(Message(kind="incident", subject=f"DDR5 · Incident prolongé sur {name}",
                           body=f"Le flux de {name} échoue depuis plus de {prefs.failure_hours} h. Dernier diagnostic : {state.details}"))
            set_setting(db, setting_key, {"start": state.failure_since})
        current = datetime.fromtimestamp(stamp, ZoneInfo(cfg.timezone))
        week = current.strftime("%G-%V")
        report = db.get(Setting, "weekly")
        if not prefs.week_report or current.weekday() != 0 or current.hour < 8 or (report and report.value["week"] == week):
            return
        offers = live_offers(db, cfg.sources, stamp)
        market = market_report(db, offers, day, 7)
        change = market["changes"][7]
        change_text = (f"{change['change']:+.1f} % sur {change['kits']} références communes."
                       if change["change"] is not None else "Pas assez de références communes pour mesurer la variation.")
        top = sorted((o for o in offers if o.score and o.total and o.stock == "in_stock"),
                     key=lambda o: (-o.score, o.total))[:5]
        leads = "\n".join(f"{cfg.sources[o.source].name} · {eur(o.total)} · {o.score}/100 · {o.url}" for o in top)
        db.add(Message(kind="report", subject=f"DDR5 · Rapport de marché {week}",
                       body=f"Kits DDR5 DIMM 2 × 16 Go\nPrix moyen actuel : {eur(market['summary']['average'])}\n"
                            f"{change_text}\n\nMeilleures offres en stock\n{leads or 'Aucune offre éligible.'}"))
        set_setting(db, "weekly", {"week": week})

    async def flush_notifications(self, stamp):
        channels = [channel for channel, enabled in (
            ("email", self.cfg.mail_ready), ("desktop", self.cfg.desktop_notifications)
        ) if enabled]
        with self.session() as db:
            due = list(db.scalars(select(Message).where(Message.status == "pending", Message.next_at <= stamp,
                                                       message_channel().in_(channels))
                                  .order_by(Message.next_at).limit(10)))
        for row in due:
            with self.session.begin() as db:
                msg = db.get(Message, row.id)
                if msg.kind == "offer":
                    live = {offer.id: offer for offer in live_offers(db, self.cfg.sources, now())}
                    listing = live.get(msg.payload["listing_id"])
                    if (not has_watch(db, msg) or not listing or listing.stock != msg.payload["stock"] or listing.total != msg.payload["total"]
                            or listing.extra.get("coupon") != msg.payload["coupon"]
                            or listing.extra.get("promo_end") != msg.payload["promo_end"]
                            or (msg.payload["promo_end"] and msg.payload["promo_end"] < now())):
                        msg.status = "cancelled"
                        msg.error = "Offre modifiée ou suivi désactivé avant l’envoi"
                        undo_if_latest(db, msg)
                        self.rescore = True
                        continue
            desktop = row.payload.get("channel") == "desktop"
            transport = "Bureau" if desktop else "SMTP"
            try:
                if desktop:
                    await asyncio.to_thread(send_desktop, row)
                else:
                    digest = hashlib.sha256(f"{self.cfg.mail_from}/{row.id}/{row.created_at}".encode()).hexdigest()[:40]
                    await asyncio.to_thread(send, self.cfg, row, f"<{digest}@ddr5-deal-hunter.local>")
            except (OSError, smtplib.SMTPException, subprocess.SubprocessError, ValueError) as exc:
                with self.session.begin() as db:
                    msg = db.get(Message, row.id)
                    msg.attempts += 1
                    msg.next_at = now() + min(60 * 2 ** (msg.attempts - 1), 3600)
                    msg.error = f"{transport} · {type(exc).__name__}"
                    if msg.attempts >= 10:
                        msg.status = "failed"
                    log(db, f"Message #{row.id} · {msg.error}, tentative {msg.attempts}", "error")
            else:
                with self.session.begin() as db:
                    msg = db.get(Message, row.id)
                    msg.status = "sent"
                    msg.sent_at = now()
                    msg.error = None
                    log(db, f"Message #{row.id} envoyé · {transport}")


def usage(started):
    elapsed = max(1, now() - started)
    peak_ram = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1) if resource else None
    return {"peak_ram_mb": peak_ram,
            "cpu_avg_pct": round(process_time() / elapsed * 100, 1),
            "uptime_seconds": elapsed}
