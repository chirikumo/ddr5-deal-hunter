from collections import defaultdict
from statistics import mean, median
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from .db import DAY, WINDOWS, Listing, Observation, Product
from .profiles import cas_ns


def summary(values):
    return {"days": len(values), "min": min(values, default=None), "max": max(values, default=None),
            "average": round(mean(values)) if values else None,
            "median": round(median(values)) if values else None}


def local_day(stamp, zone):
    return datetime.fromtimestamp(stamp, ZoneInfo(zone)).date().toordinal()


def daily_prices(db, day, *, ids=None, condition="new", days=365, listing=None):
    stmt = select(Observation.product_id, Observation.day, func.min(Observation.total)).where(
        Observation.eligible.is_(True), Observation.condition == condition,
        Observation.day > day - days, Observation.day <= day
    )
    if ids is not None:
        stmt = stmt.where(Observation.product_id.in_(ids))
    if listing is not None:
        stmt = stmt.where(Observation.listing_id == listing)
    return db.execute(stmt.group_by(Observation.product_id, Observation.day)
                      .order_by(Observation.day)).all()


def history_stats(day, points, windows=WINDOWS):
    return {str(window): summary([price for observed, price in points if observed > day - window])
            for window in windows}


def band(score):
    return ("Exceptionnelle" if score >= 95 else "Excellente affaire" if score >= 85
            else "Bonne affaire" if score >= 70 else "Prix correct" if score >= 50
            else "Peu intéressante")


def percent_drop(price, baseline):
    return round((baseline - price) / baseline * 100, 1) if baseline else None


def assess(product, listing, previous, peer_prices, category_prices, prefs, profile=None):
    price = listing.total
    hist = summary(previous.values())
    median_30 = hist["median"] if hist["days"] >= prefs.min_history_days else None
    saving = percent_drop(price, median_30) if price is not None else None
    reasons = []
    data = {"reasons": reasons, "saving": saving, "history": hist,
            "per_gb": round(price / 32) if price is not None else None}
    listing_reference = listing.extra.get("reference")
    if median_30 and listing_reference and listing_reference > (median_30 - (listing.shipping or 0)) * 1.15:
        reasons.append("Prix barré supérieur de plus de 15 % à la médiane observée, hors port actuel.")
        data["inflated"] = True
    if price is None:
        return 0, data | {"confidence": "faible", "band": band(0), "anomaly": False}

    peer_median = median(peer_prices) if peer_prices else None
    category_median = median(category_prices) if len(category_prices) >= 3 else None
    peer_saving = percent_drop(price, peer_median)
    category_saving = percent_drop(price, category_median)
    targets = [p for p in (profile.max_total if profile else None,
                           (profile.max_per_gb or 0) * 32 if profile else None) if p]
    target = min(targets, default=None)
    ms = percent_drop(price, target)
    anomaly = ((prefs.anomalous_floor and price < prefs.anomalous_floor) or
               any(p is not None and p >= prefs.anomaly_discount for p in
                   (saving, peer_saving if len(peer_prices) >= 2 else None,
                    category_saving if len(category_prices) >= 5 else None)))
    if anomaly:
        reasons.append("Prix anormalement bas. Vérification du panier et de la référence conseillée.")
    if saving is not None:
        reasons.append(f"{saving:+.1f} % d’économie vs médiane sur 30 jours ({hist['days']} jours observés).")
    elif hist["days"]:
        reasons.append(f"Médiane en cours de constitution ({hist['days']} jours observés).")
    if peer_saving is not None:
        reasons.append(f"{peer_saving:+.1f} % vs {len(peer_prices)} autre(s) marchand(s) pour la même référence.")
    if ms is not None:
        reasons.append(f"Le total est {abs(ms):.1f} % {'sous' if ms >= 0 else 'au-dessus du'} seuil du profil.")
    if category_saving is not None:
        reasons.append(f"{category_saving:+.1f} % vs {len(category_prices)} kits comparables à caractéristiques appariées.")
    ns = cas_ns(product.specs)
    if ns is not None:
        reasons.append(f"CAS réel de {ns:.2f} ns à {product.specs['speed']} MT/s.")
    if listing.seller_score is None:
        reasons.append("Fiabilité du vendeur non documentée.")
    else:
        reasons.append(f"Fiabilité vendeur déclarée {listing.seller_score}/100.")
    reasons.append("Stock confirmé par le flux." if listing.stock == "in_stock" else "Stock immédiat non confirmé.")
    reasons.append("Livraison incluse." if listing.shipping == 0 else f"Livraison de {listing.shipping / 100:.2f} € incluse.")
    if listing.extra.get("shipping_estimated"):
        reasons.append("Port estimé d’après le barème public du colis standard France. Vérifiez le panier.")
    if listing.extra.get("flash"):
        reasons.append("Vente flash signalée par la source.")
    if listing.extra.get("coupon"):
        reasons.append(f"Code signalé par la source · {listing.extra['coupon']}.")
    signals = [(saving, 3), (peer_saving, 2), (category_saving, 1), (ms, 2)]
    known = [(value, weight) for value, weight in signals if value is not None]
    market = sum(value * weight for value, weight in known) / sum(weight for _, weight in known) if known else 0
    score = 41.0 + max(-28, min(30, market * 22 / prefs.market_drop))
    if target and price <= target:
        score += 12
    if listing.stock == "in_stock":
        score += 8
    elif listing.stock == "out_of_stock":
        score -= 15
    if ns is not None:
        score += max(-5, min(7, (13 - ns) * 1.5))
        score += max(0, min(3, (product.specs["speed"] - 5600) / 800))
    score += (listing.seller_score or 0) / 100 * 8
    score -= min(8, listing.shipping / price * 40)
    if anomaly:
        score -= 12
    score = max(0, min(100, round(score)))
    confidence = ("élevée" if hist["days"] >= 14 and len(peer_prices) >= 2 and listing.seller_score is not None
                  else "moyenne" if (median_30 is not None or peer_median is not None)
                  and listing.seller_score is not None else "faible")
    return score, data | {"confidence": confidence, "band": band(score), "anomaly": bool(anomaly)}


def category(product):
    s = product.specs
    if any(s.get(field) is None for field in ("speed", "cl")):
        return None
    return tuple(s.get(field) for field in ("form", "speed", "cl", "expo", "xmp", "rgb", "color"))


def offer_context(db, products, offers, day):
    by_product = defaultdict(dict)
    cohorts = defaultdict(dict)
    hist = defaultdict(dict)
    for condition in {listing.condition for listing in offers} - {"unknown"}:
        for product_id, obs_day, price in daily_prices(db, day - 1, condition=condition, days=30):
            hist[product_id, condition][obs_day] = price
    for offer in offers:
        if offer.stock != "in_stock" or offer.total is None or (offer.seller_score or 0) < 80:
            continue
        key = offer.product_id, offer.condition
        merchant = by_product[key]
        merchant[offer.source] = min(merchant.get(offer.source, offer.total), offer.total)
        group = category(products[offer.product_id])
        if group is not None:
            competing = cohorts[group, offer.condition]
            competing[offer.product_id] = min(competing.get(offer.product_id, offer.total), offer.total)
    return hist, by_product, cohorts


def inputs(listing, product, hist, by_product, cohorts):
    group = category(product)
    peers = [price for source, price in by_product[product.id, listing.condition].items()
             if source != listing.source]
    equivalents = [price for prod, price in cohorts[group, listing.condition].items()
                   if prod != product.id]
    return hist[product.id, listing.condition], peers, equivalents


def market_report(db, offers, day, days):
    products = {p.id: p for p in db.scalars(select(Product))}
    groups = defaultdict(list)
    for product_id, obs_day, price in daily_prices(db, day, days=days):
        groups[obs_day].append(price)
    series = [{"day": d, "price": round(mean(vals)), "per_gb": round(mean(vals) / 32), "kits": len(vals)}
              for d, vals in sorted(groups.items())]
    latest = defaultdict(dict)
    price_per_product = {}
    for offer in offers:
        if (offer.condition != "new" or offer.total is None or offer.stock != "in_stock"
                or (offer.seller_score or 0) < 80 or offer.assessment.get("anomaly")):
            continue
        pid = offer.product_id
        price_per_product[pid] = min(price_per_product.get(pid, offer.total), offer.total)
        group = category(products[pid])
        if group is not None:
            latest[group].setdefault(pid, {})[offer.source] = min(
                latest[group].get(pid, {}).get(offer.source, offer.total), offer.total
            )
    cohorts = []
    for specs, members in latest.items():
        minima = {pid: min(merchants.values()) for pid, merchants in members.items()}
        brands = defaultdict(list)
        sellers = defaultdict(list)
        for pid, amount in minima.items():
            ratio = amount / median(minima.values())
            brands[products[pid].brand].append(ratio)
            merchants = members[pid]
            if len(merchants) > 1:
                for merchant, price in merchants.items():
                    sellers[merchant].append(price / amount)
        avg = round(mean(minima.values()))
        cohorts.append({
            "form": specs[0], "speed": specs[1], "cl": specs[2], "expo": specs[3], "xmp": specs[4],
            "rgb": specs[5], "color": specs[6], "kits": len(members), "average": avg,
            "median": round(median(minima.values())), "per_gb": round(avg / 32),
            "ns": specs[2] * 2000 / specs[1],
            "brands": [{"name": brand, "index": round(100 * mean(ratios)), "kits": len(ratios)}
                       for brand, ratios in sorted(brands.items(), key=lambda row: mean(row[1]))] if len(brands) > 1 else [],
            "merchants": [{"name": seller, "index": round(100 * mean(ratios)), "kits": len(ratios)}
                          for seller, ratios in sorted(sellers.items(), key=lambda row: mean(row[1]))],
        })
    changes = {}
    for window in WINDOWS:
        days_in_window = [d for d in sorted(groups) if d > day - window]
        if len(days_in_window) < 2:
            changes[window] = {"change": None, "kits": 0}
            continue
        first, last = days_in_window[0], days_in_window[-1]
        endpoints = defaultdict(dict)
        for p, d, price in daily_prices(db, day, days=window):
            if d in (first, last):
                endpoints[p][d] = price
        matched = [100 * (points[last] / points[first] - 1) for points in endpoints.values() if len(points) == 2]
        changes[window] = {"change": round(mean(matched), 1) if matched else None, "kits": len(matched)}
    performance = defaultdict(lambda: defaultdict(list))
    for specs, members in latest.items():
        latency = round(specs[2] * 2000 / specs[1], 1)
        comparison_key = (specs[0], latency, *specs[3:])
        for merchants in members.values():
            performance[comparison_key][specs[1]].append(min(merchants.values()))
    frequency_groups = [
        {"form": group[0], "ns": group[1], "expo": group[2], "xmp": group[3], "rgb": group[4], "color": group[5],
         "frequencies": sorted([{"speed": speed, "median": round(median(values)), "kits": len(values)}
                                for speed, values in frequencies.items()], key=lambda result: result["median"])}
        for group, frequencies in performance.items() if len(frequencies) > 1
    ]
    return {"series": series, "summary": summary(list(price_per_product.values())),
            "cohorts": sorted(cohorts, key=lambda group: (-group["kits"], group["speed"], group["cl"])),
            "changes": changes, "performance": sorted(frequency_groups, key=lambda group: group["ns"])}
