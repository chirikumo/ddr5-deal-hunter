from collections import Counter
import hashlib
from os import getenv

from sqlalchemy import select

from .db import Identity, Listing, Observation, Product
from .sources.normalize import key


def observe(db, listing, stamp, day):
    last = db.scalar(select(Observation).where(Observation.listing_id == listing.id)
                     .order_by(Observation.observed_at.desc(), Observation.id.desc()).limit(1))
    comparable = (listing.total is not None and listing.stock == "in_stock"
                  and listing.condition != "unknown" and (listing.seller_score or 0) >= 80)
    state = (day, listing.price, listing.total, listing.stock, comparable)
    if last and state == (last.day, last.price, last.total, last.stock, last.eligible):
        return
    db.add(Observation(listing_id=listing.id, product_id=listing.product_id,
                       condition=listing.condition, observed_at=stamp, day=day,
                       price=listing.price, total=listing.total, stock=listing.stock,
                       eligible=comparable))


def product_for(db, source, entry):
    own = f"sku:{source.id}:{entry.external_id}"
    keys = [own, *entry.ids]
    existing = {row.product_id for row in db.scalars(select(Identity).where(Identity.key.in_(keys)))}
    if len(existing) > 1:
        return None
    product = db.get(Product, next(iter(existing))) if existing else None
    if product:
        if product.brand not in ("Marque inconnue", entry.brand) and entry.brand != "Marque inconnue":
            return None
        if any(value is not None and product.specs.get(field) not in (None, value)
               for field, value in entry.specs.items()):
            return None
        # A merchant SKU may never bridge two distinct manufacturer part numbers.
        existing_mpns = {i.key for i in db.scalars(select(Identity).where(
            Identity.product_id == product.id, Identity.key.startswith("mpn:")))}
        new_mpns = {k for k in entry.ids if k.startswith("mpn:")}
        if existing_mpns and new_mpns and not (existing_mpns & new_mpns):
            return None
        product.specs = product.specs | {field: value for field, value in entry.specs.items() if value is not None}
        product.image = product.image or entry.image
        if product.brand == "Marque inconnue":
            product.brand = entry.brand
    else:
        product = Product(name=entry.title, brand=entry.brand, image=entry.image, specs=entry.specs)
        db.add(product)
        db.flush()
    for alias in keys:
        if db.get(Identity, alias) is None:
            db.add(Identity(key=alias, product_id=product.id))
    return product


def ingest(db, source, batch, stamp, day):
    rows = { (row.external_id, row.seller_key, row.condition): row for row in db.scalars(
        select(Listing).where(Listing.source == source.id))}
    if batch.entries is None:
        for listing in rows.values():
            if not listing.missing:
                listing.last_seen = stamp
                observe(db, listing, stamp, day)
        return "Flux inchangé, stock du flux revérifié"
    seen = set()
    conflicted = 0
    stats = Counter()
    for entry in batch.entries:
        seller_key = key(entry.seller or "")
        listing_key = (entry.external_id, seller_key, entry.condition)
        if listing_key in seen:
            continue
        product = product_for(db, source, entry)
        if product is None:
            conflicted += 1
            continue
        listing = rows.get(listing_key)
        if not listing:
            listing = Listing(source=source.id, external_id=entry.external_id,
                              seller_key=seller_key, condition=entry.condition, product_id=product.id)
            db.add(listing)
            stats["new"] += 1
        if listing.stock == "out_of_stock" and entry.stock == "in_stock":
            listing.restock_at = stamp
            stats["restock"] += 1
        for field in ("seller", "url", "price", "shipping", "total", "stock", "seller_score",
                      "destination", "extra"):
            setattr(listing, field, getattr(entry, field))
        listing.last_seen = stamp
        listing.missing = False
        db.flush()
        observe(db, listing, stamp, day)
        seen.add(listing_key)
        if listing.stock == "in_stock" and listing.total is not None:
            stats["fr"] += 1
    if source.full_feed:
        for listing_key in rows.keys() - seen:
            rows[listing_key].missing = True
    elif source.adapter == "public":
        # Public fiches expose one main offer. An old buy-box seller stops being current when replaced.
        checked_ids = {external_id for external_id, _, _ in seen}
        for listing_key in rows.keys() - seen:
            if listing_key[0] in checked_ids:
                rows[listing_key].missing = True
    coverage = (f"{batch.catalog_candidates} kits candidats, {batch.inspected} fiches contrôlées sur ce passage, "
                if batch.next_cursor is not None else f"{batch.row_count} lignes, ")
    return (f"{coverage}{len(seen)} kits listés, {stats['fr']} offres en stock avec total France, "
            f"{stats['new']} nouvelles fiches, {stats['restock']} retours en stock, {conflicted} conflits d’identité")


def config_fingerprint(source):
    text = source.model_dump_json() + source.url + getenv(f"{source.env_prefix}_TOKEN", "")
    return hashlib.sha256(text.encode()).hexdigest()
