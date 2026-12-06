from collections import defaultdict

from sqlalchemy import func, select

from .analytics import assess, inputs, offer_context, percent_drop
from .db import DealDay, Favorite, Listing, Message, Observation, Product, Profile, SourceState, WatchState
from .mail import offer_message
from .profiles import Criteria, matches


def alert_reason(profile, offer, last, record, stamp):
    if last is None:
        return "première offre éligible"
    old = last["total"]
    if profile.notify_restock and offer.stock == "in_stock" and (offer.restock_at or 0) > last["stamp"]:
        return "retour en stock"
    coupon = offer.extra.get("coupon")
    if profile.notify_promo and coupon and coupon != last["coupon"]:
        return "nouveau code promotionnel"
    promo_end = offer.extra.get("promo_end")
    if profile.notify_promo and offer.extra.get("flash") and promo_end and promo_end > stamp and promo_end != last.get("promo_end"):
        return "nouvelle vente flash"
    if profile.notify_merchant and last["source"] != offer.source and offer.total < old:
        return "nouveau marchand moins cher"
    if profile.notify_record and record is not None and offer.total < record and offer.total < old:
        return "nouveau plus bas observé"
    if percent_drop(offer.total, old) >= profile.repeat_drop:
        return "nouvelle baisse de prix"
    return None


def live_offers(db, sources, stamp):
    offer_rows = db.scalars(select(Listing).join(SourceState, SourceState.id == Listing.source)
                            .where(SourceState.enabled.is_(True), Listing.missing.is_(False)))
    intervals = {s.id: s.interval for s in db.scalars(select(SourceState))}
    return [listing for listing in offer_rows
            if listing.source in sources and sources[listing.source].configured
            and listing.last_seen >= stamp - intervals[listing.source] * 2 - 180
            and (not listing.extra.get("promo_end") or listing.extra["promo_end"] > stamp)]


def evaluate(db, cfg, prefs, stamp, day, *, before=None):
    channel = cfg.offer_channel
    offers = live_offers(db, cfg.sources, stamp)
    products = {p.id: p for p in db.scalars(select(Product))}
    hist, by_product, cohorts = offer_context(db, products, offers, day)
    profiles = [(f"profile:{profile.id}", Criteria.model_validate(profile.settings), None)
                for profile in db.scalars(select(Profile)) if profile.settings["enabled"]]
    profiles += [(f"favorite:{fav.product_id}", Criteria(name=f"Favori · {products[fav.product_id].name[:65]}",
                  max_total=fav.target, min_score=0), fav.product_id)
                 for fav in db.scalars(select(Favorite))]
    candidates = defaultdict(list)
    for offer in offers:
        product = products[offer.product_id]
        context = inputs(offer, product, hist, by_product, cohorts)
        base_score, base = assess(product, offer, *context, prefs)
        by_profile = {}
        best_score, best_assessment, score_profile = base_score, base, None
        for prefix, profile, only_id in profiles:
            if only_id is not None and only_id != product.id:
                continue
            offer.assessment = base
            if not matches(profile, product, offer):
                continue
            score, assessment = assess(product, offer, *context, prefs, profile)
            by_profile[prefix] = {"score": score, "name": profile.name}
            if score > best_score:
                best_score, best_assessment, score_profile = score, assessment, profile.name
            can_alert = (channel and profile.email and offer.total is not None and
                         (offer.stock == "in_stock" or
                          (not profile.immediate_stock and offer.stock == "preorder")) and
                         (not assessment["anomaly"] or profile.allow_anomaly) and score >= profile.min_score)
            if can_alert:
                watch_key = f"{prefix}:{product.id}:{offer.condition}"
                candidates[watch_key].append((offer, profile, score, assessment))
        offer.score = best_score
        offer.assessment = best_assessment | {"profiles": by_profile, "base_score": base_score, "score_profile": score_profile}
        if (offer.score >= 70 and offer.stock == "in_stock" and not base["anomaly"]
                and (offer.seller_score or 0) >= 80 and offer.condition != "unknown"
                and db.get(DealDay, (offer.id, day)) is None):
            db.add(DealDay(listing_id=offer.id, day=day))

    results = defaultdict(list)
    floors = dict()
    for watch_key, group in candidates.items():
        state = db.get(WatchState, watch_key)
        last = state.last if state else None
        ordered = sorted(group, key=lambda row: (row[0].total, -row[2], row[0].id))
        for offer, profile, score, assessment in ordered:
            scope = (offer.product_id, offer.condition)
            if scope not in floors:
                floors[scope] = db.scalar(select(func.min(Observation.total)).where(
                    Observation.product_id == offer.product_id, Observation.condition == offer.condition,
                    Observation.eligible.is_(True), Observation.observed_at < (before or stamp),
                    Observation.day > day - 365
                ))
            record = floors[scope]
            reason = alert_reason(profile, offer, last, record, stamp)
            if not reason:
                # A higher-priced duplicate cannot replace the best eligible offer, except a new code or restock.
                continue
            if offer is not ordered[0][0] and reason not in {"nouveau code promotionnel", "nouvelle vente flash", "retour en stock"}:
                continue
            results[offer.id].append((watch_key, profile, score, assessment | {"record": min(record, offer.total) if record is not None else offer.total}, reason))
            break
    by_id = {offer.id: offer for offer in offers}
    for listing_id, group in results.items():
        item = by_id[listing_id]
        highest = max(group, key=lambda row: row[2])
        message = offer_message(cfg, cfg.sources[item.source], products[item.product_id], item,
                                highest[2], highest[3], [(p.name, why) for _, p, _, _, why in group], stamp)
        db.add(message)
        db.flush()
        checks = []
        for watch_key, _, _, _, _ in group:
            data = {"stamp": stamp, "total": item.total, "source": item.source,
                    "coupon": item.extra.get("coupon"), "promo_end": item.extra.get("promo_end"),
                    "message": message.id}
            state = db.get(WatchState, watch_key)
            checks.append({"key": watch_key, "previous": state.last if state else None})
            if state:
                state.last = data
            else:
                db.add(WatchState(key=watch_key, last=data))
        message.payload = message.payload | {"checks": checks, "channel": channel}
    return len(results)


def undo_if_latest(db, message):
    for check in message.payload.get("checks", []):
        state = db.get(WatchState, check["key"])
        if state and state.last["message"] == message.id:
            if check["previous"]:
                previous = db.get(Message, check["previous"]["message"])
                if previous and previous.status in {"sent", "pending"}:
                    state.last = check["previous"]
                    continue
            db.delete(state)


def has_watch(db, message):
    for check in message.payload.get("checks", []):
        kind, identifier, _, _ = check["key"].split(":")
        if kind == "favorite":
            fav = db.get(Favorite, int(identifier))
            if fav and message.payload["total"] <= fav.target:
                return True
        else:
            profile = db.get(Profile, int(identifier))
            if profile and profile.settings["enabled"] and profile.settings["email"]:
                return True
    return False
