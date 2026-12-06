from typing import Literal
from pydantic import Field
from .settings import StrictModel


class Criteria(StrictModel):
    name: str = Field(min_length=1, max_length=80)
    enabled: bool = True
    email: bool = True
    brands: list[str] = Field(default_factory=list, max_length=40)
    conditions: list[Literal["new", "refurbished", "used"]] = Field(default_factory=lambda: ["new"], min_length=1)
    min_speed: int | None = Field(default=None, ge=3200, le=20000)
    max_speed: int | None = Field(default=None, ge=3200, le=20000)
    max_cl: int | None = Field(default=None, ge=8, le=200)
    max_ns: float | None = Field(default=None, gt=0, le=100)
    expo: bool | None = None
    xmp: bool | None = None
    rgb: bool | None = None
    color: str | None = Field(default=None, max_length=40)
    max_height: float | None = Field(default=None, gt=0, le=150)
    max_voltage: float | None = Field(default=None, gt=0, le=5)
    min_warranty: int | None = Field(default=None, ge=0, le=1200)
    max_total: int | None = Field(default=None, ge=1, le=1_000_000)
    max_per_gb: int | None = Field(default=None, ge=1, le=100_000)
    max_shipping: int | None = Field(default=None, ge=0, le=100_000)
    min_seller_score: int = Field(default=80, ge=0, le=100)
    min_score: int = Field(default=70, ge=0, le=100)
    min_discount: float | None = Field(default=None, ge=0, le=99)
    repeat_drop: float = Field(default=5, gt=0, le=90)
    notify_restock: bool = True
    notify_promo: bool = True
    notify_record: bool = True
    notify_merchant: bool = True
    allow_anomaly: bool = False
    immediate_stock: bool = True


class Preferences(StrictModel):
    week_report: bool = False
    failure_hours: int = Field(default=24, ge=1, le=168)
    min_history_days: int = Field(default=5, ge=2, le=30)
    anomaly_discount: int = Field(default=55, ge=25, le=95)
    anomalous_floor: int = Field(default=1500, ge=0, le=100000)
    market_drop: int = Field(default=15, ge=5, le=60)


def cas_ns(specs):
    speed, cl = specs.get("speed"), specs.get("cl")
    return cl * 2000 / speed if speed and cl else None


def matches(criteria, product, offer):
    specs = product.specs
    if offer.condition not in criteria.conditions:
        return False
    if criteria.brands and product.brand.casefold() not in {b.casefold() for b in criteria.brands}:
        return False
    for field in ("expo", "xmp", "rgb", "color"):
        expected = getattr(criteria, field)
        if expected is not None and str(expected).casefold() != str(specs.get(field)).casefold():
            return False
    limits = (
        (criteria.max_speed, specs.get("speed")),
        (criteria.max_cl, specs.get("cl")),
        (criteria.max_ns, cas_ns(specs)),
        (criteria.max_height, specs.get("height")),
        (criteria.max_voltage, specs.get("voltage")),
        (criteria.max_total, offer.total),
        (criteria.max_per_gb, offer.total / 32 if offer.total is not None else None),
        (criteria.max_shipping, offer.shipping),
    )
    if any(limit is not None and (value is None or value > limit) for limit, value in limits):
        return False
    for limit, value in (
        (criteria.min_speed, specs.get("speed")),
        (criteria.min_warranty, offer.extra.get("warranty")),
        (criteria.min_discount, offer.assessment.get("saving")),
    ):
        if limit is not None and (value is None or value < limit):
            return False
    return (not criteria.min_seller_score or
            (offer.seller_score is not None and offer.seller_score >= criteria.min_seller_score))
