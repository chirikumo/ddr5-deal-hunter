import asyncio
import gzip
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
import sqlite3

from fastapi.testclient import TestClient
import httpx
from pydantic import ValidationError
import pytest
from sqlalchemy import select

from hunter.alerts import evaluate
from hunter.analytics import local_day, daily_prices, market_report
from hunter.api import create_app
from hunter.auth import password_hash, verify
from hunter.collect import ingest
from hunter.db import DAY, Listing, Message, Product, SourceState, backup_database, now, open_database
from hunter.profiles import Preferences, cas_ns
from hunter.service import Service, boot
from hunter.settings import Settings, Source
from hunter.web_offers import MAX_AGE, WebResults, publish
from hunter.sources.feeds import Batch, FeedError, download, parse
from hunter.sources.normalize import cents, gtin, normalize


@pytest.fixture
def settings(tmp_path, monkeypatch):
    s1 = Source(id="boutique_a", name="Boutique de test A", adapter="csv", destination_fr=True,
                vat_fr_included=True, direct_sales=True, stock_authoritative=True, currency="EUR", full_feed=True)
    s2 = s1.model_copy(update={"id": "boutique_b", "name": "Boutique de test B"})
    for source in (s1, s2):
        monkeypatch.setenv(source.env_prefix + "_URL", "https://" + source.id + ".example.test/feed.csv")
    return Settings(data=tmp_path, frontend=Path("web/dist"), sources={s.id: s for s in (s1, s2)},
                    password_hash=password_hash("fixture-only password"), scheduler=False)


@pytest.fixture
def row():
    return {"id": "kit-001", "title": "G.Skill DDR5 DIMM 32 Go (2 × 16 Go) 6000 MT/s CL30 AMD EXPO",
            "price": "95.99", "currency": "EUR", "shipping_fr": "4.00",
            "brand": "G.Skill", "condition": "new", "stock": "in_stock",
            "url": "https://retailer.example.test/kit-001", "mpn": "F5-6000J3038F16GX2-TZ5N"}


@pytest.mark.parametrize("title", [
    "G.Skill DDR4 DIMM 32 Go (2x16 Go)", "G.Skill DDR5 DIMM 32 Go 1x32 Go",
    "G.Skill DDR5 DIMM 32 Go", "G.Skill DDR5 DIMM 64 Go 2x32 Go",
    "G.Skill DDR5 SO-DIMM 32 Go 2x16 Go", "G.Skill DDR5 RDIMM 32 Go 2x16 Go",
    "G.Skill DDR5 DIMM ECC 32 Go 2x16 Go", "DDR5 DIMM 32 Go 4x8 Go",
    "PC Gamer DDR5 DIMM RAM 32 Go 2x16 Go", "DDR5 DIMM 48 Go 2x24 Go",
    "GeForce GDDR5 DIMM 32 Go 2x16 Go", "DDR5 DIMM 2x16 Go ou 2x32 Go",
    "DDR5 32 Go 2x16 Go", "DDR5 DIMM 64 Go (2 × 16 Go)",
])
def test_exclusions(title, settings, row):
    assert normalize(row | {"title": title}, settings.sources["boutique_a"]) is None


@pytest.mark.parametrize("title", [
    "DDR5 UDIMM 32GB 2x16GB 6000MHz CL30",
    "DDR5-6000 CUDIMM 16 GB x 2 CL30",
    "DDR5 DIMM 32Go (2x16) 6000MHz CL30",
    "DDR5 DIMM 2×16 Go 6000 MT/s CL30 On-Die ECC",
])
def test_accepts_exact_kit(title, settings, row):
    listing = normalize(row | {"title": title}, settings.sources["boutique_a"])
    assert listing.specs["capacity"] == 32
    assert listing.specs["modules"] == 2
    assert listing.specs["per_module"] == 16
    assert cas_ns(listing.specs) == 10
    assert listing.total == 9999


def test_fiscal_shipping_and_stock_evidence(settings, row):
    source = settings.sources["boutique_a"]
    assert normalize(row | {"destination_fr": "false"}, source) is None
    assert normalize(row | {"vat_fr_included": "false"}, source).total is None
    assert normalize(row | {"shipping_fr": ""}, source).total is None
    assert normalize(row | {"shipping_fr": "0"}, source).total == 9599
    assert normalize(row | {"currency": "GBP"}, source) is None
    assert normalize(row | {"url": "javascript:alert(1)"}, source) is None
    assert normalize(row | {"modules": "1"}, source) is None
    assert normalize(row, source.model_copy(update={"stock_authoritative": False})).stock == "unknown"
    assert normalize(row, source.model_copy(update={"direct_sales": False})).seller_score is None
    assert cents("1.234,56 EUR") == 123456
    assert gtin("4006381333931") == "04006381333931"
    assert gtin("4006381333932") is None


def test_awin_and_google_feed_mapping(settings):
    awin = settings.sources["boutique_a"].model_copy(update={"adapter": "awin",
                                                              "columns": {"shipping_fr": "delivery_cost"}})
    data = ("aw_deep_link,merchant_product_id,product_name,search_price,currency,condition,in_stock,delivery_cost\n"
            "https://example.test/kit,S1,DDR5 DIMM 2x16 GB 6000 MT/s CL30,100.00,EUR,new,1,6.50\n")
    products, count = parse(gzip.compress(data.encode()), awin)
    assert count == 1 and products[0].total == 10650
    xml = b"""<rss xmlns:g="http://base.google.com/ns/1.0"><channel><item>
      <g:id>test</g:id><title>Kingston DDR5 DIMM 2x16GB 6000MHz CL30</title>
      <link>https://example.test/kit</link><g:price>80 EUR</g:price>
      <g:availability>in_stock</g:availability><g:condition>new</g:condition>
      <g:shipping><g:country>FR</g:country><g:region>75</g:region><g:price>1 EUR</g:price></g:shipping>
      <g:shipping><g:country>FR</g:country><g:price>7 EUR</g:price></g:shipping>
      </item></channel></rss>"""
    google = awin.model_copy(update={"adapter": "google", "columns": {}})
    items, count = parse(xml, google)
    assert count == 1 and items[0].total == 8700
    assert items[0].stock == "in_stock"


def test_invalid_csv_and_http_retry_after(settings):
    source = settings.sources["boutique_a"]
    with pytest.raises(FeedError):
        parse(b"<html>not a feed</html>", source)
    with pytest.raises(FeedError):
        parse(b"id,title,price,url\nt,c,p,u,extra", source)

    async def fetch():
        async def handler(request):
            assert request.headers["If-None-Match"] == '"one"'
            return httpx.Response(429, headers={"Retry-After": "7200"})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            with pytest.raises(FeedError) as err:
                await download(client, source, '"one"', None)
            assert err.value.retry_after == 7200
    asyncio.run(fetch())


def test_identity_history_market_and_stock(settings, row):
    engine, session = open_database(settings.data)
    stamp = now()
    day = local_day(stamp, settings.timezone)
    with session.begin() as db:
        boot(db, settings)
    a, b = settings.sources.values()
    with session.begin() as db:
        for index, price in enumerate(("129.00", "139.00", "149.00")):
            data = normalize(row | {"price": price}, a)
            ingest(db, a, Batch([data], None, None), stamp - (3 - index) * DAY, day - 3 + index)
        ingest(db, a, Batch([normalize(row, a)], None, None), stamp, day)
        different = row | {"id": "kit-other", "mpn": "NEW-EXACT-MODEL", "title": row["title"].replace("CL30", "CL32")}
        ingest(db, b, Batch([normalize(row | {"id": "other-id"}, b), normalize(different, b)], None, None), stamp, day)
        assert len(list(db.scalars(select(Product)))) == 2
        listings = list(db.scalars(select(Listing)))
        assert len(listings) == 3 and listings[0].product_id == listings[1].product_id
        assert listings[0].product_id != listings[2].product_id
        assert len(daily_prices(db, day, ids=[listings[0].product_id])) == 4
        market = market_report(db, listings, day, 7)
        assert market["summary"]["average"] == 9999
        assert market["changes"][7]["kits"] == 1
        bad = row | {"title": row["title"].replace("CL30", "CL36")}
        assert "1 conflits" in ingest(db, a, Batch([normalize(bad, a)], None, None), stamp + 10, day)
        assert listings[0].missing
        out = normalize(row | {"stock": "out_of_stock"}, a)
        ingest(db, a, Batch([out], None, None), stamp + 20, day)
        ingest(db, a, Batch([normalize(row, a)], None, None), stamp + 21, day)
        assert listings[0].restock_at == stamp + 21
    backup = backup_database(settings.data, 1)
    with sqlite3.connect(backup) as copy:
        assert copy.execute("SELECT COUNT(*) FROM products").fetchone() == (2,)
    engine.dispose()


@pytest.mark.parametrize("channel", ["email", "desktop"])
def test_alert_dedup_lower_price_and_delivery_retry(settings, row, monkeypatch, channel):
    from hunter.db import Profile
    from hunter.profiles import Criteria

    if channel == "email":
        settings = replace(settings, mail_host="mail.example.test", mail_to="user@example.test", mail_from="bot@example.test")
    else:
        settings = replace(settings, desktop_notifications=True)
    engine, session = open_database(settings.data)
    source = settings.sources["boutique_a"]
    stamp = now()
    day = local_day(stamp, settings.timezone)
    with session.begin() as db:
        boot(db, settings)
        p = db.get(Profile, 1)
        p.settings = Criteria(name="Prix cible de test", max_total=11000, min_score=70).model_dump()
        for price, expected, timepoint in [("95.99", 1, stamp - 3), ("95.99", 0, stamp - 2), ("85.00", 1, stamp - 1)]:
            data = normalize(row | {"price": price}, source)
            ingest(db, source, Batch([data], None, None), timepoint, day)
            assert evaluate(db, settings, Preferences(), timepoint, day, before=timepoint) == expected
        msgs = list(db.scalars(select(Message).order_by(Message.id)))
        assert len(msgs) == 2 and "CAS réel" in msgs[-1].body
        assert "2 × 16 Go" in msgs[-1].body
        assert all(m.payload["channel"] == channel for m in msgs)
        if channel == "desktop":
            db.add(Message(kind="test", subject="Ancien test SMTP", body="", next_at=stamp - 10))

    attempts = []

    def deliver(identifier):
        attempts.append(identifier)
        if len(attempts) == 1:
            raise OSError("Simulated delivery failure")

    if channel == "email":
        monkeypatch.setattr("hunter.service.send", lambda _cfg, mail, message_id: deliver((mail.id, message_id)))
    else:
        def notify(command, **_kwargs):
            assert command[0] == "notify-send"
            assert "89,00 €" in command[-2]
            assert "Total livré" in command[-1]
            deliver(command)
        monkeypatch.setattr("hunter.desktop.subprocess.run", notify)

    async def flush():
        async with httpx.AsyncClient() as client:
            service = Service(settings, session, client, asyncio.Event())
            await service.flush_notifications(stamp)
            await service.flush_notifications(stamp + 360)
    asyncio.run(flush())
    with session() as db:
        messages = list(db.scalars(select(Message).order_by(Message.id)))
        assert messages[0].status == "cancelled"
        assert messages[1].status == "sent" and messages[1].attempts == 1
        if channel == "desktop":
            assert messages[2].status == "pending" and messages[2].attempts == 0
        assert attempts[0] == attempts[1]
    engine.dispose()


def test_scheduler_304_cache_and_failure(settings, row, monkeypatch):
    source = settings.sources["boutique_a"]
    stamp = now()
    os_csv = ",".join(row) + "\n" + ",".join(row.values()) + "\n"
    results = []

    async def route(req):
        results.append(req.headers.get("If-None-Match"))
        if len(results) == 1:
            return httpx.Response(200, content=os_csv, headers={"ETag": '"A"'})
        if len(results) == 2:
            return httpx.Response(304)
        return httpx.Response(429, headers={"Retry-After": "7200"})

    engine, session = open_database(settings.data)
    with session.begin() as db:
        boot(db, settings)
        db.get(SourceState, "boutique_b").enabled = False

    async def tick():
        async with httpx.AsyncClient(transport=httpx.MockTransport(route)) as client:
            service = Service(settings, session, client, asyncio.Event())
            for _ in range(3):
                with session.begin() as db:
                    db.get(SourceState, source.id).next_at = stamp - 1
                await service.step()

    asyncio.run(tick())
    assert results == [None, '"A"', '"A"']
    with session() as db:
        state = db.get(SourceState, source.id)
        assert state.failures == 1 and state.next_at >= stamp + 7200
        assert db.scalar(select(Listing)).total == 9999
    engine.dispose()


def test_web_offer_snapshot_visibility_and_expiry(settings, monkeypatch):
    offer = {
        "name": "Kit de test DDR5 2 × 16 Go", "reference": "TEST-32", "merchant": "Marketplace de test",
        "seller": "Vendeur de test", "url": "https://shop.example.test/ram",
        "generation": "DDR5", "form": "UDIMM", "modules": 2, "per_module": 16,
        "condition": "new", "stock": "in_stock", "destination": "FR", "price": 45900, "shipping": 990,
    }
    results = WebResults(offers=[offer, offer | {"price": 48000}])
    with pytest.raises(ValidationError):
        WebResults(max_total=45000, offers=[offer])
    for bad in (offer | {"modules": 1}, offer | {"url": "http://shop.example.test/ram"}):
        with pytest.raises(ValidationError):
            WebResults(offers=[bad])

    stamp = now()
    monkeypatch.setattr("hunter.web_offers.now", lambda: stamp)
    app = create_app(settings)
    with TestClient(app) as client:
        assert client.get("/api/web-offers").status_code == 401
        assert client.post("/api/login", json={"username": "admin", "password": "fixture-only password"},
                           headers={"X-DDR5-Request": "1"}).status_code == 200
        assert client.get("/api/web-offers").json() == {"offers": [], "checked_at": None, "max_total": None}
        assert publish(settings.data, results) == 1
        response = client.get("/api/web-offers").json()
        assert response["checked_at"] == stamp
        assert response["max_total"] is None
        assert response["offers"][0]["total"] == 46890
        monkeypatch.setattr("hunter.api.now", lambda: stamp + MAX_AGE)
        assert client.get("/api/web-offers").json()["offers"] == []


def test_local_access_without_account(settings):
    app = create_app(replace(settings, local_access=True, password_hash=""))
    with TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 50000)) as client:
        assert client.get("/api/session").json()["auth_required"] is False
        assert client.get("/api/catalog").status_code == 200
        assert client.get("/api/admin").status_code == 200
        assert client.post("/api/profiles", json={"name": "Profil local"}).status_code == 403
        result = client.post("/api/profiles", json={"name": "Profil local"}, headers={"X-DDR5-Request": "1"})
        assert result.status_code == 200
        assert client.get("/api/catalog", headers={"Host": "example.test"}).status_code == 403
        assert client.get("/api/catalog", headers={"X-Forwarded-Proto": "https"}).status_code == 403
    with TestClient(app, base_url="http://127.0.0.1:8000", client=("192.0.2.1", 50000)) as client:
        assert client.get("/api/session").status_code == 403


def test_api_login_profiles_catalog_and_backup(settings, row):
    app = create_app(settings)
    client_headers = {"X-DDR5-Request": "1"}
    with TestClient(app) as client:
        assert client.get("/healthz").json()["ok"]
        assert client.get("/api/catalog").status_code == 401
        secret = {"username": "admin", "password": "fixture-only password"}
        assert client.post("/api/login", json=secret).status_code == 403
        assert client.post("/api/login", json=secret | {"password": "incorrect password"}, headers=client_headers).status_code == 401
        assert "HttpOnly" in client.post("/api/login", json=secret, headers=client_headers).headers["set-cookie"]
        assert verify(secret["password"], settings.password_hash)
        assert client.get("/api/dashboard").json()["products"] == 0
        stamp = now()
        source = settings.sources["boutique_a"]
        with app.state.session.begin() as db:
            ingest(db, source, Batch([normalize(row, source)], None, None), stamp, local_day(stamp, settings.timezone))
        listing = client.get("/api/catalog?only_stock=true&max_total=10000").json()
        item = listing["items"][0]
        identifier = item["product"]["id"]
        assert item["best"]["total"] == 9999
        assert client.get(f"/api/history?products={identifier}&days=7").json()[0]["stats"]["average"] == 9999
        assert client.put(f"/api/favorites/{identifier}", headers=client_headers, json={"target": 10000}).status_code == 200
        assert client.get("/api/favorites").json()[0]["target"] == 10000
        assert client.post("/api/profiles", headers=client_headers, json={"name": "Profil test", "max_total": 10000}).status_code == 200
        assert client.post("/api/profiles", headers=client_headers, json={"name": "A", "capacity": 64}).status_code == 422
        assert client.post("/api/profiles", headers=client_headers, content="x" * 32769).status_code == 413
        backup = client.post("/api/admin/backup", headers=client_headers)
        assert backup.status_code == 200 and backup.content.startswith(b"SQLite format 3")
        assert client.post("/api/logout", headers=client_headers).status_code == 200
        assert client.get("/api/admin").status_code == 401
