import argparse
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
from typing import Literal

from pydantic import Field, HttpUrl, ValidationError, field_validator, model_validator

from .db import now
from .settings import StrictModel

SNAPSHOT = "web-offers.json"
MAX_BYTES = 64 * 1024
MAX_AGE = 90 * 60


class WebOffer(StrictModel):
    name: str = Field(min_length=1, max_length=180)
    reference: str = Field(min_length=1, max_length=100)
    merchant: str = Field(min_length=1, max_length=100)
    seller: str | None = Field(default=None, min_length=1, max_length=100)
    url: HttpUrl
    generation: Literal["DDR5"]
    form: Literal["UDIMM", "CUDIMM"]
    modules: Literal[2]
    per_module: Literal[16]
    condition: Literal["new"]
    stock: Literal["in_stock"]
    destination: Literal["FR"]
    price: int = Field(strict=True, gt=0, le=1_000_000)
    shipping: int = Field(strict=True, ge=0, le=1_000_000)

    @field_validator("url")
    @classmethod
    def product_link(cls, url):
        if url.scheme != "https" or url.username or url.password:
            raise ValueError("Un lien produit HTTPS sans identifiants est requis")
        return url

    @property
    def total(self) -> int:
        return self.price + self.shipping


class WebResults(StrictModel):
    max_total: int | None = Field(default=None, strict=True, gt=0, le=1_000_000)
    offers: list[WebOffer] = Field(max_length=12)

    @model_validator(mode="after")
    def check_totals(self):
        if self.max_total is not None and any(offer.total > self.max_total for offer in self.offers):
            raise ValueError("Une offre dépasse le prix maximal livré")
        return self


class WebSnapshot(WebResults):
    checked_at: int = Field(strict=True, gt=0)


def publish(data: Path, results: WebResults) -> int:
    offers = {}
    for offer in sorted(results.offers, key=lambda offer: offer.total):
        key = (offer.reference.casefold(), offer.merchant.casefold(), (offer.seller or "").casefold())
        offers.setdefault(key, offer)
    snapshot = WebSnapshot(checked_at=now(), max_total=results.max_total, offers=list(offers.values()))
    path = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=data, prefix=".web-offers-",
                                suffix=".tmp", delete=False) as handle:
            path = Path(handle.name)
            handle.write(snapshot.model_dump_json())
        path.replace(data / SNAPSHOT)
    finally:
        if path is not None:
            path.unlink(missing_ok=True)
    return len(snapshot.offers)


def web_offers_view(data: Path, stamp: int) -> dict:
    try:
        with (data / SNAPSHOT).open("rb") as handle:
            raw = handle.read(MAX_BYTES + 1)
    except FileNotFoundError:
        return {"offers": [], "checked_at": None, "max_total": None}
    if len(raw) > MAX_BYTES:
        raise ValueError("Le fichier des offres Web est trop volumineux")
    snapshot = WebSnapshot.model_validate_json(raw)
    if not 0 <= stamp - snapshot.checked_at < MAX_AGE:
        snapshot.offers = []
    return {"checked_at": snapshot.checked_at, "max_total": snapshot.max_total,
            "offers": [offer.model_dump(mode="json") | {"total": offer.total} for offer in snapshot.offers]}


def main():
    parser = argparse.ArgumentParser(description="Publier un relevé vérifié de la veille Web depuis l’entrée standard.")
    parser.add_argument("--data-dir", type=Path, required=True)
    args = parser.parse_args()
    raw = sys.stdin.buffer.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        parser.exit(1, "Le relevé des offres Web est trop volumineux.\n")
    try:
        results = WebResults.model_validate_json(raw)
        count = publish(args.data_dir, results)
    except (OSError, ValidationError) as error:
        parser.exit(1, f"Relevé des offres Web refusé. {error}\n")
    print(f"Offres Web publiées dans le catalogue : {count}")


if __name__ == "__main__":
    main()
