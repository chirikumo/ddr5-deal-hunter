from contextlib import contextmanager
from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3
import time

from sqlalchemy import (
    JSON, Boolean, ForeignKey, Index, Integer, String, Text, UniqueConstraint, create_engine, event, func
)
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


def now() -> int:
    return int(time.time())


DAY = 86400
WINDOWS = (7, 30, 90, 180, 365)


class Base(DeclarativeBase):
    pass


class Product(Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(500))
    brand: Mapped[str] = mapped_column(String(80), index=True)
    image: Mapped[str | None] = mapped_column(Text)
    specs: Mapped[dict] = mapped_column(JSON)
    added_at: Mapped[int] = mapped_column(default=now)


class Identity(Base):
    __tablename__ = "identities"
    key: Mapped[str] = mapped_column(String(350), primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)


class Listing(Base):
    __tablename__ = "listings"
    __table_args__ = (
        UniqueConstraint("source", "external_id", "seller_key", "condition"),
        Index("ix_listings_product_condition", "product_id", "condition"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    source: Mapped[str] = mapped_column(String(40), index=True)
    external_id: Mapped[str] = mapped_column(String(240))
    seller_key: Mapped[str] = mapped_column(String(160))
    seller: Mapped[str | None] = mapped_column(String(160))
    condition: Mapped[str] = mapped_column(String(16))
    url: Mapped[str] = mapped_column(Text)
    price: Mapped[int] = mapped_column()
    total: Mapped[int | None] = mapped_column()
    shipping: Mapped[int | None] = mapped_column()
    stock: Mapped[str] = mapped_column(String(16))
    destination: Mapped[bool] = mapped_column(Boolean)
    seller_score: Mapped[int | None] = mapped_column()
    extra: Mapped[dict] = mapped_column(JSON)
    score: Mapped[int | None] = mapped_column()
    assessment: Mapped[dict] = mapped_column(JSON, default=dict)
    last_seen: Mapped[int] = mapped_column()
    missing: Mapped[bool] = mapped_column(Boolean, default=False)
    restock_at: Mapped[int | None] = mapped_column()


class Observation(Base):
    __tablename__ = "observations"
    __table_args__ = (
        Index("ix_observations_product_condition_day", "product_id", "condition", "day"),
        Index("ix_observations_listing_time", "listing_id", "observed_at"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("listings.id"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    condition: Mapped[str] = mapped_column(String(16))
    price: Mapped[int] = mapped_column()
    total: Mapped[int | None] = mapped_column()
    stock: Mapped[str] = mapped_column(String(16))
    eligible: Mapped[bool] = mapped_column(Boolean)
    day: Mapped[int] = mapped_column()
    observed_at: Mapped[int] = mapped_column()


class Profile(Base):
    __tablename__ = "profiles"
    __table_args__ = {"sqlite_autoincrement": True}
    id: Mapped[int] = mapped_column(primary_key=True)
    settings: Mapped[dict] = mapped_column(JSON)


class Favorite(Base):
    __tablename__ = "favorites"
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), primary_key=True)
    target: Mapped[int] = mapped_column()


class WatchState(Base):
    __tablename__ = "watch_states"
    key: Mapped[str] = mapped_column(String(120), primary_key=True)
    last: Mapped[dict] = mapped_column(JSON)


class SourceState(Base):
    __tablename__ = "sources"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    enabled: Mapped[bool] = mapped_column(default=False)
    interval: Mapped[int] = mapped_column()
    next_at: Mapped[int] = mapped_column(default=0)
    hold_until: Mapped[int] = mapped_column(default=0)
    checked_at: Mapped[int | None] = mapped_column()
    success_at: Mapped[int | None] = mapped_column()
    failures: Mapped[int] = mapped_column(default=0)
    failure_since: Mapped[int | None] = mapped_column()
    details: Mapped[str] = mapped_column(Text, default="")
    etag: Mapped[str | None] = mapped_column(Text)
    modified: Mapped[str | None] = mapped_column(Text)
    fingerprint: Mapped[str | None] = mapped_column(Text)


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), index=True)
    status: Mapped[str] = mapped_column(String(16), index=True, default="pending")
    subject: Mapped[str] = mapped_column(String(350))
    body: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[int] = mapped_column(default=now)
    sent_at: Mapped[int | None] = mapped_column()
    next_at: Mapped[int] = mapped_column(default=now)
    attempts: Mapped[int] = mapped_column(default=0)
    error: Mapped[str | None] = mapped_column(String(250))


def message_channel():
    return func.coalesce(Message.payload["channel"].as_string(), "email")


class Activity(Base):
    __tablename__ = "activities"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[int] = mapped_column(default=now, index=True)
    level: Mapped[str] = mapped_column(String(16))
    text: Mapped[str] = mapped_column(Text)


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)


class LoginSession(Base):
    __tablename__ = "sessions"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    expires: Mapped[int] = mapped_column(index=True)


SCHEMA_VERSION = 1


@contextmanager
def lock_database(data: Path):
    with (data / ".instance.lock").open("a+b") as lockfile:
        try:
            if os.name == "nt":
                import msvcrt

                lockfile.seek(0)
                msvcrt.locking(lockfile.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lockfile, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("Une autre instance utilise ce répertoire de données") from exc
        # Closing the descriptor releases the lock, including on an exception.
        yield


def open_database(data: Path):
    data.mkdir(mode=0o700, parents=True, exist_ok=True)
    engine = create_engine(URL.create("sqlite", database=str(data / "hunter.sqlite3")), connect_args={"timeout": 12})

    @event.listens_for(engine, "connect")
    def sqlite_settings(connection, _):
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA foreign_keys=ON")

    with engine.begin() as conn:
        version = conn.exec_driver_sql("PRAGMA user_version").scalar()
        if version not in (0, SCHEMA_VERSION):
            raise RuntimeError(f"Version de la base non compatible ({version})")
        Base.metadata.create_all(conn)
        if version == 0:
            conn.exec_driver_sql(f"PRAGMA user_version={SCHEMA_VERSION}")
    return engine, sessionmaker(engine, expire_on_commit=False)


def backup_database(data: Path, keep: int) -> Path:
    folder = data / "backups"
    folder.mkdir(mode=0o700, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    target = folder / f"hunter-{stamp}.sqlite3"
    partial = target.with_suffix(".tmp")
    try:
        from contextlib import closing
        with closing(sqlite3.connect(data / "hunter.sqlite3")) as source:
            with closing(sqlite3.connect(partial)) as dest:
                source.backup(dest)
                if dest.execute("PRAGMA quick_check").fetchone() != ("ok",):
                    raise RuntimeError("Échec du contrôle de la sauvegarde")
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)
    for old in sorted(folder.glob("hunter-*.sqlite3"), reverse=True)[keep:]:
        old.unlink(missing_ok=True)
    return target


class DealDay(Base):
    __tablename__ = "deal_days"
    listing_id: Mapped[int] = mapped_column(ForeignKey("listings.id"), primary_key=True)
    day: Mapped[int] = mapped_column(primary_key=True, index=True)
