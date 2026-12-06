from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
import html
import re
import unicodedata
from urllib.parse import urlsplit


CAPACITY = r"(?:gb|go|gib)(?![a-z])"
MULTIPLIER = r"(?:x|×|\*)"
KIT = re.compile(rf"\b(\d{{1,2}})\s*{MULTIPLIER}\s*(\d{{1,3}})\s*{CAPACITY}", re.I)
REVERSED_KIT = re.compile(rf"\b(\d{{1,3}})\s*{CAPACITY}\s*{MULTIPLIER}\s*(\d{{1,2}})\b", re.I)
NO_UNIT_KIT = re.compile(rf"\b32\s*{CAPACITY}\s*[\[(]\s*2\s*{MULTIPLIER}\s*16\s*[\])]", re.I)
UNSUPPORTED = re.compile(
    r"\b(?:so[\s-]*dimm|(?:lr|l|r|fb|n[v]?)dimm|registered|load[ -]reduced|"
    r"lpcamm2?|camm2?|lpddr[0-9x]*|ddr[1-4]|gddr\d*|288p[ -]?rdimm)\b", re.I
)
SYSTEM = re.compile(
    r"\b(?:pc (?:gamer|gaming|bureau|complet|assemblé)|gaming[ -]pc|"
    r"ordinateur(?:s)?(?: de bureau| portable)?|notebooks?|"
    r"motherboards?|cartes? mères?|mainboards?|"
    r"(?:upgrade|bundle|kit) (?:pc|carte mère|processeur)|"
    r"(?:ram|memory) (?:cooler|heatsink)|dissipateur (?:ram|mémoire)|"
    r"mini[ -]pc|barebones?)\b", re.I
)
BRAND = re.compile(r"\b(corsair|g[. ]?skill|kingston|crucial|team[ ._-]?group|patriot|adata|xpg|lexar|pny|"
                   r"klevv|goodram|thermaltake|silicon power|v[ -]?color|gigabyte|acer|mushkin)\b", re.I)
BRAND_NAMES = {"gskill": "G.Skill", "teamgroup": "TeamGroup", "adata": "ADATA", "xpg": "ADATA",
               "pny": "PNY", "klevv": "KLEVV", "goodram": "GOODRAM", "vcolor": "V-Color"}


def clean(value, size=500):
    return " ".join(html.unescape(str(value if value is not None else "")).split())[:size]


def key(value):
    return unicodedata.normalize("NFKC", value).strip().casefold()


def brand_name(value, title):
    supplied = clean(value, 80)
    found = BRAND.search(title)
    if not supplied and not found:
        return "Marque inconnue"
    name = supplied or found[0]
    return BRAND_NAMES.get(re.sub(r"[ ._-]", "", key(name)), name.title())


def link(value):
    try:
        if not isinstance(value, str) or len(value) > 4000 or re.search(r"[\\\x00-\x20]", value):
            return None
        parsed = urlsplit(value)
        if parsed.scheme == "https" and parsed.hostname and not (parsed.username or parsed.password):
            return value
    except ValueError:
        pass
    return None


def truth(value):
    return {"true": True, "yes": True, "1": True, "oui": True, "false": False,
            "no": False, "0": False, "non": False}.get(key(clean(value)))


def number(value, suffix_pattern="", decimal=False):
    val = key(clean(value, 50)).replace(",", ".")
    if not re.fullmatch(rf"\d+(?:\.\d+)?\s*(?:{suffix_pattern})", val):
        return None
    raw = re.match(r"[\d.]+", val)[0]
    return float(raw) if decimal else (int(raw) if raw.isdigit() else None)


def cents(value):
    value = clean(value, 55).upper().replace("EUR", "").replace("€", "").strip()
    if not re.fullmatch(r"(?:\d+|\d{1,3}(?:[ .]\d{3})+)(?:[.,]\d{1,2})?", value):
        return None
    if "," in value:
        value = value.replace(".", "").replace(",", ".")
    elif "." in value and len(value.rsplit(".", 1)[1]) == 3:
        value = value.replace(".", "")
    try:
        result = Decimal(value.replace(" ", "")) * 100
        return int(result) if result == result.to_integral_value() and 0 <= result <= 1_000_000 else None
    except InvalidOperation:
        return None


def gtin(value):
    gtin = clean(value, 25).replace(" ", "")
    if not (gtin.isascii() and gtin.isdigit() and len(gtin) in {8, 12, 13, 14} and int(gtin)):
        return None
    weighted = sum(int(ch) * (1 if pos % 2 == 0 else 3) for pos, ch in enumerate(reversed(gtin)))
    return gtin.zfill(14) if weighted % 10 == 0 else None


def specs_from(row, title):
    category = clean(row.get("category"))
    form = clean(row.get("form"))
    typed = clean(row.get("generation"))
    text = " ".join((title, category, form, typed))
    if not re.search(r"\bddr5\b", text, re.I) or UNSUPPORTED.search(text) or SYSTEM.search(title):
        return None
    if not re.search(r"(?<!-)\b(?:(?:cu|u)?dimm|288[ -]*(?:pins?|broches))\b", text, re.I):
        return None
    if re.search(r"\becc\b", re.sub(r"\b(?:non[ -]?ecc|on[ -]die ecc)\b", "", text, flags=re.I), re.I):
        return None
    modules = number(row.get("modules"))
    per_module = number(row.get("per_module"), r"gb|go|gib|")
    size = number(row.get("capacity"), r"gb|go|gib|")
    if modules not in (2, None) or per_module not in (16, None) or size not in (32, None):
        return None
    forward = list(KIT.finditer(title))
    reverse = [m for m in REVERSED_KIT.finditer(title)
               if not re.match(r"\s*(?:gb|go|gib)\b", title[m.end():], re.I)]
    configurations = {(int(m[1]), int(m[2])) for m in forward} | {(int(m[2]), int(m[1])) for m in reverse}
    if configurations - {(2, 16)}:
        return None
    if not ((modules, per_module) == (2, 16) or configurations or NO_UNIT_KIT.search(title)):
        return None
    spans = [m.span() for m in forward + reverse]
    other_sizes = [int(m[1]) for m in re.finditer(rf"\b(\d{{1,4}})\s*{CAPACITY}", title, re.I)
                   if not any(start <= m.start() < end for start, end in spans)]
    if any(size != 32 for size in other_sizes):
        return None

    def tech(field, pattern, low, high, decimal=False, suffix=""):
        found = number(row.get(field), suffix, decimal)
        if found is None:
            match = re.search(pattern, title, re.I)
            if match:
                found = float(match[1].replace(",", ".")) if decimal else int(match[1])
        return found if found is not None and low <= found <= high else None

    def feature(field, pattern):
        result = truth(row.get(field))
        if result is not None:
            return result
        if re.search(rf"\b(?:no|sans|non|without|kein(?:e|en)?)\s+{pattern}", title, re.I):
            return False
        return True if re.search(pattern, title, re.I) else None

    color = clean(row.get("color"), 40)
    color_match = re.search(r"\b(white|blanc(?:he)?|weiß|bianc[oa]|blanc[oa]|black|noir[e]?|schwarz|ner[oa]|negr[oa])\b", color or title, re.I)
    if color_match:
        color = "Blanc" if key(color_match[1]) in {"white", "blanc", "blanche", "weiß", "bianco", "bianca", "blanco", "blanca"} else "Noir"
    return {
        "capacity": 32, "modules": 2, "per_module": 16,
        "form": "CUDIMM" if re.search(r"\bcudimm\b", text, re.I) else "DIMM",
        "speed": tech("speed", r"\bddr5[ -](\d{4,5})\b", 3200, 20000, suffix=r"mt/s|mhz|")
                 or tech("speed", r"\b(\d{4,5})\s*(?:mt/s|mhz)\b", 3200, 20000, suffix=r"mt/s|mhz|"),
        "cl": tech("cl", r"\b(?:cl|cas)\s*(\d{1,3})\b", 8, 200),
        "expo": feature("expo", r"\b(?:amd\s+)?expo\b"),
        "xmp": feature("xmp", r"\bxmp\s*3\.0\b"),
        "rgb": feature("rgb", r"\b(?:a[- ]?)?rgb\b"),
        "color": color or None,
        "height": tech("height", r"\b(\d{1,3}(?:[.,]\d+)?)\s*mm\b", 15, 150, True, r"mm|"),
        "voltage": tech("voltage", r"\b(\d(?:[.,]\d+)?)\s*v\b", 0.8, 2.5, True, r"v|"),
    }


@dataclass(frozen=True)
class Entry:
    external_id: str
    title: str
    brand: str
    specs: dict
    ids: tuple[str, ...]
    image: str | None
    url: str
    seller: str | None
    seller_score: int | None
    condition: str
    price: int
    shipping: int | None
    total: int | None
    destination: bool
    stock: str
    extra: dict


def date_epoch(value):
    try:
        when = datetime.fromisoformat(clean(value, 64).replace("Z", "+00:00"))
        return int(when.timestamp()) if when.tzinfo else None
    except (ValueError, OverflowError):
        return None


def normalize(row, source):
    title = clean(row.get("title"))
    external_id = clean(row.get("id"), 240)
    url = link(row.get("url"))
    if not title or not external_id or not url:
        return None
    specs = specs_from(row, title)
    if not specs:
        return None
    price_text = clean(row.get("price"))
    currency = clean(row.get("currency")).upper()
    if not currency:
        currency = "EUR" if re.search(r"EUR|€", price_text, re.I) else source.currency
    price = cents(price_text)
    if currency != "EUR" or not price:
        return None
    condition = {"new": "new", "neuf": "new", "neu": "new", "nuevo": "new",
                 "refurbished": "refurbished", "reconditionné": "refurbished",
                 "used": "used", "occasion": "used", "gebraucht": "used"}.get(key(clean(row.get("condition"))), "unknown")
    stock = key(clean(row.get("stock")))
    in_stock = {"in stock", "instock", "in_stock", "1", "yes", "true", "en stock"}
    out = {"out of stock", "out_of_stock", "outofstock", "0", "no", "false", "rupture"}
    if stock in in_stock and source.stock_authoritative:
        stock = "in_stock"
    elif stock in out:
        stock = "out_of_stock"
    elif stock in {"preorder", "backorder", "précommande"}:
        stock = "preorder"
    else:
        stock = "unknown"
    travels = truth(row.get("destination_fr"))
    destination = travels if travels is not None else source.destination_fr
    if not destination:
        return None
    vat = truth(row.get("vat_fr_included"))
    vat = vat if vat is not None else source.vat_fr_included
    shipping = cents(row.get("shipping_fr"))
    total = price + shipping if vat and destination and shipping is not None else None
    seller = clean(row.get("seller"), 160) or None
    seller_score = number(row.get("seller_score"))
    if seller_score is None and seller:
        seller_score = {key(name): score for name, score in source.seller_scores.items()}.get(key(seller))
    sale_direct = source.direct_sales and (not seller or key(seller) == key(source.name))
    if sale_direct:
        seller_score = 95
        seller = None
    if seller_score is not None and not 0 <= seller_score <= 100:
        seller_score = None
    brand = brand_name(row.get("brand"), title)
    manufacturer = clean(row.get("mpn"), 110)
    code = gtin(row.get("gtin"))
    ids = []
    if code:
        ids.append(f"gtin:{code}")
    if brand != "Marque inconnue" and re.fullmatch(r"[a-z0-9][a-z0-9. /_-]{2,109}", manufacturer, re.I):
        if not re.fullmatch(r"(?:unknown|none|n/?a|non applicable|inconnu|sans|0+)", manufacturer, re.I):
            ids.append(f"mpn:{key(brand)}:{key(manufacturer)}")
    promo_end = date_epoch(row.get("promo_end"))
    active_promo = not promo_end or promo_end > datetime.now().timestamp()
    ext = {
        "coupon": (clean(row.get("coupon"), 70) or None) if active_promo else None,
        "promo_end": promo_end if active_promo else None,
        "reference": cents(row.get("reference")),
        "warranty": number(row.get("warranty")),
        "flash": active_promo and truth(row.get("flash")) is True,
        "mpn": manufacturer or None, "gtin": code, "sale_direct": sale_direct,
        "shipping_estimated": truth(row.get("shipping_estimated")) is True,
        "public_cache_age": row.get("public_cache_age") if source.adapter == "public" else None,
        "price_country": row.get("price_country") if source.adapter == "public" else None,
    }
    return Entry(external_id, title, brand, specs, tuple(ids), link(row.get("image")), url, seller,
                 seller_score, condition, price, shipping, total, destination, stock, ext)
