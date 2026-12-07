"""The best verified offers from the bot's own collection."""

from sqlalchemy import func, select

from .alerts import live_offers
from .db import Product, SourceState


MAX_OFFERS = 12


def web_offers_view(db, sources, stamp):
    configured = [source.id for source in sources.values() if source.configured]
    checked_at = db.scalar(select(func.max(SourceState.success_at)).where(
        SourceState.enabled.is_(True), SourceState.id.in_(configured)))
    offers = [offer for offer in live_offers(db, sources, stamp)
              if offer.stock == "in_stock" and offer.condition == "new" and offer.destination
              and offer.total is not None and offer.shipping is not None
              and not offer.extra.get("shipping_estimated")]
    offers.sort(key=lambda offer: (offer.total, offer.id))
    best = offers[:MAX_OFFERS]
    products = {p.id: p for p in db.scalars(select(Product).where(Product.id.in_([o.product_id for o in best])))}
    return {
        "checked_at": checked_at,
        "max_total": None,
        "offers": [{
            "name": products[offer.product_id].name,
            "reference": offer.extra.get("mpn") or offer.extra.get("gtin") or offer.external_id,
            "merchant": sources[offer.source].name,
            "seller": offer.seller,
            "url": offer.url,
            "price": offer.price,
            "shipping": offer.shipping,
            "total": offer.total,
        } for offer in best],
    }
