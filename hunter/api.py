from collections import defaultdict
from contextlib import asynccontextmanager
import asyncio
import fcntl
import hmac
import logging
import os
import secrets
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import httpx
from pydantic import ConfigDict, Field
from sqlalchemy import delete, func, select

from .alerts import live_offers
from .analytics import daily_prices, history_stats, local_day, market_report, summary
from .auth import COOKIE, TTL, LoginLimits, csrf, local_request, require_auth, session_key, valid_hash, verify
from .db import Activity, DealDay, Favorite, Identity, LoginSession, Message, Product, Profile, SourceState, WatchState, WINDOWS, message_channel, now, open_database
from .profiles import Criteria, Preferences, cas_ns, matches
from .service import Service, boot, log, prefs_for, set_setting, usage
from .settings import Settings, StrictModel
from .web_offers import web_offers_view

LOGGER = logging.getLogger("hunter")
Conditions = Literal["new", "refurbished", "used"]


class Credentials(StrictModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=False)

    username: str = Field(max_length=80)
    password: str = Field(max_length=256)


class Target(StrictModel):
    target: int = Field(ge=1, le=1_000_000)


class SourceEdit(StrictModel):
    enabled: bool
    interval: int = Field(ge=900, le=604800)


class RequestLimit:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "DELETE", "PATCH"}:
            await self.app(scope, receive, send)
            return
        buffer = bytearray()
        while True:
            update = await receive()
            if update["type"] == "http.disconnect":
                return
            buffer.extend(update.get("body", b""))
            if len(buffer) > 32768:
                await JSONResponse({"detail": "Requête trop volumineuse"}, 413)(scope, receive, send)
                return
            if not update.get("more_body"):
                break
        ready = False

        async def limited_receive():
            nonlocal ready
            if ready:
                return await receive()
            ready = True
            return {"type": "http.request", "body": bytes(buffer), "more_body": False}

        await self.app(scope, limited_receive, send)


def product_view(p):
    return {"id": p.id, "name": p.name, "brand": p.brand, "image": p.image,
            "specs": p.specs, "ns": cas_ns(p.specs), "added_at": p.added_at}


def listing_view(o, cfg):
    return {"id": o.id, "product_id": o.product_id, "source": o.source,
            "merchant": cfg.sources[o.source].name if o.source in cfg.sources else o.source,
            "seller": o.seller, "seller_score": o.seller_score, "condition": o.condition, "url": o.url,
            "price": o.price, "total": o.total, "shipping": o.shipping, "stock": o.stock,
            "destination": o.destination, "extra": o.extra, "score": o.score,
            "assessment": o.assessment, "last_seen": o.last_seen, "restock_at": o.restock_at}


def group_offers(offers):
    grouped = defaultdict(list)
    for offer in sorted(offers, key=lambda o: (o.stock != "in_stock", o.total is None, o.total or o.price, o.id)):
        grouped[offer.product_id].append(offer)
    return grouped


def create_app(settings=None):
    @asynccontextmanager
    async def lifespan(app):
        cfg = settings or Settings.load()
        if cfg.local_access and cfg.secure_cookies:
            raise RuntimeError("Le mode local sans mot de passe est réservé à un lancement direct sur ce PC")
        if not cfg.local_access and not valid_hash(cfg.password_hash):
            raise RuntimeError("Définissez HUNTER_PASSWORD_HASH via python -m hunter.auth")
        ZoneInfo(cfg.timezone)
        if cfg.mail_mode not in {"starttls", "ssl"}:
            raise RuntimeError("SMTP_MODE doit être starttls ou ssl")
        os.umask(0o077)
        cfg.data.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (cfg.data / ".instance.lock").open("a") as lockfile:
            try:
                fcntl.flock(lockfile, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise RuntimeError("Une autre instance utilise ce répertoire de données") from exc
            engine, session = open_database(cfg.data)
            app.state.cfg, app.state.session = cfg, session
            app.state.limiter = LoginLimits()
            app.state.login_capacity = asyncio.Semaphore(2)
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(connect=10, read=25, write=15, pool=10),
                limits=httpx.Limits(max_connections=4), follow_redirects=False,
                headers={"User-Agent": "DDR5DealHunter/1.0 (authorized feed consumer)"}, trust_env=False
            ) as client:
                service = Service(cfg, session, client, asyncio.Event(), started=now())
                app.state.service = service
                with session.begin() as db:
                    boot(db, cfg)
                task = asyncio.create_task(service.run()) if cfg.scheduler else None
                try:
                    yield
                finally:
                    if task:
                        task.cancel()
                        await asyncio.gather(task, return_exceptions=True)
                    engine.dispose()

    app = FastAPI(title="DDR5 Deal Hunter", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(RequestLimit)

    @app.exception_handler(RequestValidationError)
    async def validation_errors(_request, exc):
        detail = [{"loc": error["loc"], "msg": error["msg"]} for error in exc.errors()]
        return JSONResponse({"detail": detail}, status_code=422)

    @app.middleware("http")
    async def security_headers(request, call_next):
        if request.app.state.cfg.local_access and not local_request(request):
            return JSONResponse({"detail": "Accès réservé à ce PC"}, status_code=403)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' https:; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        )
        if request.url.path.startswith("/api") or request.url.path == "/":
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/healthz")
    def health():
        with app.state.session() as db:
            db.scalar(select(func.count()).select_from(SourceState))
        return {"ok": True}

    @app.post("/api/login", dependencies=[Depends(csrf)])
    async def login(data: Credentials, request: Request, response: Response):
        state = request.app.state
        state.limiter.check(request.client.host if request.client else "local")
        async with state.login_capacity:
            verified = await asyncio.to_thread(verify, data.password, state.cfg.password_hash)
        if not verified or not hmac.compare_digest(
            data.username.encode(), state.cfg.admin_user.encode()
        ):
            raise HTTPException(401, "Identifiants invalides")
        token = secrets.token_urlsafe(32)
        with state.session.begin() as db:
            old_token = request.cookies.get(COOKIE, "")
            if old_token and len(old_token) < 70:
                old = db.get(LoginSession, session_key(old_token))
                if old:
                    db.delete(old)
            db.add(LoginSession(digest=session_key(token), expires=now() + TTL))
        response.set_cookie(COOKIE, token, max_age=TTL, httponly=True, secure=state.cfg.secure_cookies,
                            samesite="strict", path="/")
        return {"ok": True}

    api = APIRouter(prefix="/api", dependencies=[Depends(require_auth)])

    @api.get("/session")
    def session_info():
        cfg = app.state.cfg
        return {"user": cfg.admin_user, "timezone": cfg.timezone, "auth_required": not cfg.local_access}

    @api.post("/logout", dependencies=[Depends(csrf)])
    def logout(request: Request, response: Response):
        token = request.cookies.get(COOKIE, "")
        with app.state.session.begin() as db:
            row = db.get(LoginSession, session_key(token)) if token else None
            if row:
                db.delete(row)
        response.delete_cookie(COOKIE, secure=app.state.cfg.secure_cookies, httponly=True, samesite="strict")
        return {"ok": True}

    @api.get("/dashboard")
    def dashboard():
        cfg = app.state.cfg
        stamp = now()
        day = local_day(stamp, cfg.timezone)
        with app.state.session() as db:
            states = [s for s in db.scalars(select(SourceState)) if s.id in cfg.sources]
            enabled = [s for s in states if s.enabled and cfg.sources[s.id].configured]
            live = live_offers(db, cfg.sources, stamp)
            eligible = sorted((o for o in live if o.stock == "in_stock" and o.total is not None
                               and o.condition != "unknown" and (o.seller_score or 0) >= 80
                               and not o.assessment.get("anomaly")), key=lambda o: (-(o.score or 0), o.total))
            top = []
            seen = set()
            for item in eligible:
                if item.product_id not in seen:
                    top.append({"product": product_view(db.get(Product, item.product_id)), "offer": listing_view(item, cfg)})
                    seen.add(item.product_id)
                if len(top) == 6:
                    break
            market = market_report(db, live, day, 30)
            channel = message_channel()
            sent = dict(db.execute(select(channel, func.count()).where(Message.status == "sent")
                                   .group_by(channel)).all())
            return {
                "products": db.scalar(select(func.count()).select_from(Product)),
                "active_sources": len(enabled), "deals_today": db.scalar(
                    select(func.count()).select_from(DealDay).where(DealDay.day == day)),
                "email_sent": sent.get("email", 0), "desktop_sent": sent.get("desktop", 0),
                "top": top, "market": market,
                "running": cfg.scheduler, "busy": app.state.service.busy, "smtp": cfg.mail_ready,
                "offer_channel": cfg.offer_channel,
                "last": max((s.checked_at or 0 for s in states), default=0) or None,
                "next": (min((s.next_at for s in enabled), default=0) or None) if cfg.scheduler else None,
                "errors": sum(s.failures > 0 for s in enabled),
            }

    @api.get("/web-offers")
    def web_offers():
        try:
            return web_offers_view(app.state.cfg.data, now())
        except (OSError, ValueError):
            raise HTTPException(503, "Le dernier relevé de la veille Web est illisible")

    @api.get("/catalog")
    def catalog(
        q: str = Query("", max_length=100), sort: Literal["score", "price", "item_price", "speed", "latency", "recent"] = "score",
        page: int = Query(1, ge=1), size: int = Query(24, ge=1, le=100),
        min_speed: int | None = Query(None, ge=3200, le=20000), max_cl: int | None = Query(None, ge=8, le=200),
        max_total: int | None = Query(None, ge=1, le=1_000_000), condition: Conditions | None = None,
        only_stock: bool = False, expo: bool | None = None, xmp: bool | None = None, rgb: bool | None = None,
        profile_id: int | None = None, merchant: str | None = Query(None, max_length=40),
    ):
        cfg = app.state.cfg
        with app.state.session() as db:
            grouped = group_offers(live_offers(db, cfg.sources, now()))
            selector = db.get(Profile, profile_id) if profile_id else None
            if profile_id and not selector:
                raise HTTPException(404, "Profil introuvable")
            criteria = Criteria.model_validate(selector.settings) if selector else None
            needle = q.casefold().strip()
            reference_matches = set(db.scalars(select(Identity.product_id).where(
                Identity.key.contains(needle, autoescape=True)
            ))) if needle else set()
            views = []
            for product in db.scalars(select(Product)):
                if needle not in f"{product.name} {product.brand}".casefold() and product.id not in reference_matches:
                    continue
                specs = product.specs
                if any(expected is not None and specs.get(field) != expected
                       for field, expected in (("expo", expo), ("xmp", xmp), ("rgb", rgb))):
                    continue
                if ((min_speed and (specs.get("speed") or 0) < min_speed)
                        or (max_cl and (specs.get("cl") is None or specs["cl"] > max_cl))):
                    continue
                offers = [o for o in grouped.get(product.id, []) if
                          (not condition or o.condition == condition) and (not merchant or o.source == merchant)
                          and (not only_stock or o.stock == "in_stock")
                          and (not max_total or (o.total is not None and o.total <= max_total))
                          and (criteria is None or matches(criteria, product, o))]
                if (condition or merchant or only_stock or max_total or criteria) and not offers:
                    continue
                if sort == "item_price":
                    offers.sort(key=lambda offer: (offer.price, offer.stock != "in_stock"))
                views.append({"product": product_view(product), "best": listing_view(offers[0], cfg) if offers else None,
                              "shops": len({o.source for o in offers})})

            def sort_key(v):
                p, o = v["product"], v["best"] or {}
                return {
                    "price": o.get("total") if o.get("total") is not None else float("inf"),
                    "item_price": o.get("price", float("inf")),
                    "speed": -(p["specs"].get("speed") or 0), "latency": p["ns"] or float("inf"),
                    "recent": -p["added_at"], "score": -(o.get("score") or -1)
                }[sort], p["id"]

            views.sort(key=sort_key)
            return {"total": len(views), "items": views[(page - 1) * size:page * size]}

    @api.get("/products/{identifier}")
    def details(identifier: int, condition: Conditions = "new"):
        cfg = app.state.cfg
        day = local_day(now(), cfg.timezone)
        with app.state.session() as db:
            product = db.get(Product, identifier)
            if not product:
                raise HTTPException(404, "Kit introuvable")
            offers = group_offers(live_offers(db, cfg.sources, now())).get(identifier, [])
            points = [(d, amount) for _, d, amount in daily_prices(db, day, ids=[identifier], condition=condition)]
            return {"product": product_view(product), "offers": [listing_view(o, cfg) for o in offers],
                    "stats": history_stats(day, points), "favorite": db.get(Favorite, identifier).target if db.get(Favorite, identifier) else None}

    @api.get("/history")
    def history(
        products: list[int] = Query(..., min_length=1, max_length=5),
        days: int = 30, condition: Conditions = "new",
    ):
        if days not in WINDOWS:
            raise HTTPException(422, 'Période non prise en charge')
        day = local_day(now(), app.state.cfg.timezone)
        with app.state.session() as db:
            points = defaultdict(list)
            for product_id, d, price in daily_prices(db, day, days=days, ids=products, condition=condition):
                points[product_id].append({"day": d, "price": price, "per_gb": round(price / 32)})
            return [{"product": product_view(p), "points": points[p.id],
                     "stats": summary([i["price"] for i in points[p.id]])}
                    for p in db.scalars(select(Product).where(Product.id.in_(products)).order_by(Product.id))]

    @api.get("/market")
    def market(days: int = 30):
        if days not in WINDOWS:
            raise HTTPException(422, 'Période non prise en charge')
        cfg = app.state.cfg
        with app.state.session() as db:
            return market_report(db, live_offers(db, cfg.sources, now()), local_day(now(), cfg.timezone), days)

    @api.get("/profiles")
    def profiles():
        with app.state.session() as db:
            return [{"id": p.id, **p.settings} for p in db.scalars(select(Profile).order_by(Profile.id))]

    def save_profile(data, identifier=None):
        if data.min_speed and data.max_speed and data.min_speed > data.max_speed:
            raise HTTPException(422, "La fréquence minimale dépasse la valeur maximale")
        with app.state.session.begin() as db:
            if identifier:
                row = db.get(Profile, identifier)
                if not row:
                    raise HTTPException(404, "Profil introuvable")
                row.settings = data.model_dump()
            else:
                row = Profile(settings=data.model_dump())
                db.add(row)
            db.flush()
            result = {"id": row.id, **row.settings}
        app.state.service.trigger(rescore=True)
        return result

    @api.post("/profiles", dependencies=[Depends(csrf)])
    async def add_profile(data: Criteria):
        return save_profile(data)

    @api.put("/profiles/{identifier}", dependencies=[Depends(csrf)])
    async def edit_profile(identifier: int, data: Criteria):
        return save_profile(data, identifier)

    @api.delete("/profiles/{identifier}", dependencies=[Depends(csrf)])
    async def remove_profile(identifier: int):
        with app.state.session.begin() as db:
            row = db.get(Profile, identifier)
            if not row:
                raise HTTPException(404, "Profil introuvable")
            db.delete(row)
            db.execute(delete(WatchState).where(WatchState.key.startswith(f"profile:{identifier}:")))
        app.state.service.trigger(rescore=True)
        return {"ok": True}

    @api.get("/favorites")
    def favorites():
        cfg = app.state.cfg
        with app.state.session() as db:
            grouped = group_offers(live_offers(db, cfg.sources, now()))
            return [{"product": product_view(db.get(Product, f.product_id)), "target": f.target,
                     "offers": [listing_view(o, cfg) for o in grouped.get(f.product_id, [])]}
                    for f in db.scalars(select(Favorite))]

    @api.put("/favorites/{identifier}", dependencies=[Depends(csrf)])
    async def favorite(identifier: int, data: Target):
        with app.state.session.begin() as db:
            if not db.get(Product, identifier):
                raise HTTPException(404, "Kit introuvable")
            existing = db.get(Favorite, identifier)
            if existing:
                existing.target = data.target
            else:
                db.add(Favorite(product_id=identifier, target=data.target))
        app.state.service.trigger(rescore=True)
        return {"ok": True}

    @api.delete("/favorites/{identifier}", dependencies=[Depends(csrf)])
    async def remove_favorite(identifier: int):
        with app.state.session.begin() as db:
            row = db.get(Favorite, identifier)
            if row:
                db.delete(row)
                db.execute(delete(WatchState).where(WatchState.key.startswith(f"favorite:{identifier}:")))
        app.state.service.trigger(rescore=True)
        return {"ok": True}

    @api.get("/alerts")
    def alerts(page: int = Query(1, ge=1)):
        cfg = app.state.cfg
        with app.state.session() as db:
            live = {o.id: o for o in live_offers(db, cfg.sources, now())}
            rows = db.scalars(select(Message).order_by(Message.created_at.desc(), Message.id.desc())
                              .limit(50).offset((page - 1) * 50))
            return [{"id": m.id, "kind": m.kind, "status": m.status, "subject": m.subject, "at": m.created_at,
                     "sent_at": m.sent_at, "attempts": m.attempts, "error": m.error,
                     "channel": m.payload.get("channel", "email"),
                     "details": {f: m.payload.get(f) for f in ("product", "total", "score", "url", "source", "stock")},
                     "merchant": cfg.sources[m.payload["source"]].name if m.payload.get("source") in cfg.sources else None,
                     "live_stock": live[m.payload["listing_id"]].stock if m.payload.get("listing_id") in live else None}
                    for m in rows]

    @api.get("/admin")
    def admin():
        cfg = app.state.cfg
        with app.state.session() as db:
            states = {s.id: s for s in db.scalars(select(SourceState))}
            return {
                "sources": [{"id": s.id, "name": s.name, "note": s.note, "ready": s.configured, "mode": "public" if s.adapter == "public" else "feed",
                             "compare_url": s.compare_url,
                             "minimum": s.interval, "interval": states[s.id].interval, "enabled": states[s.id].enabled,
                             "last": states[s.id].checked_at, "next": states[s.id].next_at,
                             "failures": states[s.id].failures, "details": states[s.id].details}
                            for s in cfg.sources.values()],
                "preferences": prefs_for(db).model_dump(), "smtp": cfg.mail_ready, "scheduler": cfg.scheduler,
                "desktop_notifications": cfg.desktop_notifications, "offer_channel": cfg.offer_channel,
                "busy": app.state.service.busy,
                "resources": usage(app.state.service.started),
                "logs": [{"at": a.at, "level": a.level, "text": a.text}
                         for a in db.scalars(select(Activity).order_by(Activity.id.desc()).limit(100))],
            }

    @api.put("/admin/sources/{source_id}", dependencies=[Depends(csrf)])
    async def update_source(source_id: str, data: SourceEdit):
        cfg = app.state.cfg
        source = cfg.sources.get(source_id)
        if not source:
            raise HTTPException(404, "Source inconnue")
        if data.enabled and not source.configured:
            raise HTTPException(409, "Flux autorisé manquant dans la configuration")
        if data.interval < source.interval:
            raise HTTPException(422, f"Intervalle minimal de cette source : {source.interval} s")
        with app.state.session.begin() as db:
            row = db.get(SourceState, source_id)
            if not row.failures:
                row.next_at = max(now(), row.hold_until, (row.checked_at or 0) + data.interval)
            row.enabled = data.enabled
            row.interval = data.interval
        app.state.service.trigger(rescore=True)
        return {"ok": True}

    @api.put("/admin/preferences", dependencies=[Depends(csrf)])
    async def update_preferences(data: Preferences):
        with app.state.session.begin() as db:
            set_setting(db, "preferences", data.model_dump())
        app.state.service.trigger(rescore=True)
        return {"ok": True}

    @api.post("/admin/scan", dependencies=[Depends(csrf)])
    async def scan():
        cfg = app.state.cfg
        if not cfg.scheduler:
            raise HTTPException(409, "Planificateur désactivé")
        with app.state.session.begin() as db:
            enabled = [s for s in db.scalars(select(SourceState).where(SourceState.enabled.is_(True)))
                       if s.id in cfg.sources and cfg.sources[s.id].configured]
            if not enabled:
                raise HTTPException(409, "Aucun flux autorisé actif")
            for row in enabled:
                if not row.failures:
                    row.next_at = max(row.hold_until, min(row.next_at, max(now(), (row.checked_at or 0) + cfg.sources[row.id].interval)))
            log(db, "Analyse manuelle demandée. Les délais de chaque source restent applicables.")
        app.state.service.trigger(rescore=True)
        return {"ok": True}

    def queue_test(channel, subject, body):
        with app.state.session.begin() as db:
            if db.scalar(select(Message.id).where(Message.kind == "test", message_channel() == channel,
                                                 Message.created_at > now() - 60).limit(1)):
                raise HTTPException(429, "Un test a été demandé dans la dernière minute")
            db.add(Message(kind="test", subject=subject, body=body, payload={"channel": channel}))
        app.state.service.trigger()
        return {"ok": True}

    @api.post("/admin/test-email", dependencies=[Depends(csrf)])
    async def test_email():
        cfg = app.state.cfg
        if not cfg.mail_ready or not cfg.scheduler:
            raise HTTPException(409, "SMTP ou planificateur non configuré")
        return queue_test("email", "DDR5 Deal Hunter · Test SMTP",
                          "DDR5 Deal Hunter a envoyé ce message de vérification.")

    @api.post("/admin/test-notification", dependencies=[Depends(csrf)])
    async def test_notification():
        cfg = app.state.cfg
        if not cfg.desktop_notifications or not cfg.scheduler:
            raise HTTPException(409, "Notifications de bureau ou planificateur non configurés")
        return queue_test("desktop", "DDR5 Deal Hunter · Test des notifications",
                          "Le bot utilise ce canal pour les offres de kits DDR5 2 × 16 Go qui atteignent tes critères.")

    @api.post("/admin/backup", dependencies=[Depends(csrf)])
    async def backup():
        if app.state.service.backup_lock.locked():
            raise HTTPException(409, "Sauvegarde déjà en cours")
        path = await app.state.service.backup()
        return FileResponse(path, filename=path.name, media_type="application/x-sqlite3")

    app.include_router(api)
    asset_dir = (settings.frontend if settings else Settings.load().frontend) / "assets"
    app.mount("/assets", StaticFiles(directory=asset_dir, check_dir=False), name="assets")

    @app.get("/")
    def index():
        frontend = app.state.cfg.frontend / "index.html"
        if not frontend.is_file():
            raise HTTPException(503, "Compilez l’interface avec npm ci puis npm run build dans web/")
        return FileResponse(frontend)

    return app


app = create_app()
