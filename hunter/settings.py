from dataclasses import dataclass
from os import getenv
from pathlib import Path
from typing import Literal
import tomllib

from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, HttpUrl

ROOT = Path(__file__).resolve().parents[1]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class Source(StrictModel):
    id: str = Field(pattern=r"^[a-z][a-z0-9_]{1,39}$")
    name: str = Field(min_length=1, max_length=80)
    adapter: str | None = None
    interval: int = Field(default=3600, ge=900, le=604800)
    destination_fr: bool = False
    vat_fr_included: bool = False
    direct_sales: bool = False
    stock_authoritative: bool = False
    currency: str | None = None
    full_feed: bool = False
    date_field: str | None = None
    max_feed_age_hours: int = Field(default=72, ge=1, le=720)
    columns: dict[str, str] = Field(default_factory=dict)
    seller_scores: dict[str, int] = Field(default_factory=dict)
    note: str = ""
    compare_url: HttpUrl | None = None
    public_layout: Literal["alternate", "cybertek", "grosbill", "ldlc", "materielnet", "topachat",
                           "rueducommerce", "caseking", "instinctgaming", "fnac", "microconcept"] | None = None
    catalog_url: str = ""
    shipping_url: str = ""
    catalog_pages: int = Field(default=1, ge=1, le=8)
    catalog_page_template: str = ""
    catalog_additional_urls: list[str] = Field(default_factory=list, max_length=7)
    product_limit: int = Field(default=12, ge=1, le=16)

    @property
    def env_prefix(self):
        return f"FEED_{self.id.upper()}"

    @property
    def url(self):
        if self.adapter == "public":
            return self.catalog_url
        return getenv(f"{self.env_prefix}_URL", "").strip()

    @property
    def configured(self):
        if self.adapter == "public":
            return bool(self.public_layout and self.catalog_url)
        return bool(self.adapter and self.url)


@dataclass(frozen=True)
class Settings:
    data: Path
    frontend: Path
    sources: dict[str, Source]
    password_hash: str
    admin_user: str = "admin"
    secure_cookies: bool = False
    timezone: str = "Europe/Paris"
    scheduler: bool = True
    backup_keep: int = 14
    mail_host: str = ""
    mail_port: int = 587
    mail_mode: str = "starttls"
    mail_user: str = ""
    mail_password: str = ""
    mail_from: str = ""
    mail_to: str = ""
    desktop_notifications: bool = False
    local_access: bool = False

    @property
    def mail_ready(self):
        return bool(self.mail_host and self.mail_from and self.mail_to)

    @property
    def offer_channel(self):
        if self.mail_ready:
            return "email"
        if self.desktop_notifications:
            return "desktop"
        return None

    @classmethod
    def load(cls):
        load_dotenv(ROOT / ".env")
        path = Path(getenv("HUNTER_SOURCES", str(ROOT / "sources.toml")))
        with path.open("rb") as f:
            entries = [Source.model_validate(row) for row in tomllib.load(f)["source"]]
        sources = {source.id: source for source in entries}
        if len(entries) != len(sources):
            raise ValueError("Identifiants de sources dupliqués")
        if any(s.adapter not in {None, "awin", "csv", "google", "public"} for s in entries):
            raise ValueError("Adaptateur de source inconnu")
        return cls(
            data=Path(getenv("HUNTER_DATA", str(ROOT / "data"))),
            frontend=Path(getenv("HUNTER_FRONTEND", str(ROOT / "web/dist"))),
            sources=sources,
            password_hash=getenv("HUNTER_PASSWORD_HASH", ""),
            admin_user=getenv("HUNTER_USER", "admin"),
            secure_cookies=getenv("HUNTER_SECURE_COOKIES", "0") == "1",
            timezone=getenv("HUNTER_TIMEZONE", "Europe/Paris"),
            backup_keep=max(1, int(getenv("HUNTER_BACKUP_KEEP", "14"))),
            mail_host=getenv("SMTP_HOST", ""),
            mail_port=int(getenv("SMTP_PORT", "587")),
            mail_mode=getenv("SMTP_MODE", "starttls"),
            mail_user=getenv("SMTP_USER", ""),
            mail_password=getenv("SMTP_PASSWORD", ""),
            mail_from=getenv("SMTP_FROM", ""),
            mail_to=getenv("SMTP_TO", ""),
            desktop_notifications=getenv("HUNTER_DESKTOP_NOTIFICATIONS", "0") == "1",
            local_access=getenv("HUNTER_LOCAL_ACCESS", "0") == "1",
        )

