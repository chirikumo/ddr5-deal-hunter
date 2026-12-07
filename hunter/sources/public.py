"""Small, anonymous retail checks using catalog links and public Product data."""

import asyncio
import json
import re
from urllib.parse import unquote, urljoin, urlsplit

from bs4 import BeautifulSoup
import httpx
from protego import Protego

from .feeds import Batch, FeedError, retry_after
from .normalize import clean, cents, key, link, normalize, specs_from

AGENT = "DDR5DealHunter"
ORIGINS = {
    "alternate": "www.alternate.fr",
    "cybertek": "www.cybertek.fr",
    "grosbill": "www.grosbill.com",
    "ldlc": "www.ldlc.com",
    "materielnet": "www.materiel.net",
    "topachat": "www.topachat.com",
    "rueducommerce": "www.rueducommerce.fr",
    "caseking": "www.caseking.de",
    "instinctgaming": "www.instinctgaming.gg",
    "fnac": "www.fnac.com",
    "microconcept": "microconcept.com",
}
SELLERS = {
    "alternate": {"alternate", "alternate gmbh"},
    "cybertek": {"cybertek", "groupe cybertek"},
    "grosbill": {"grosbill", "gros bill", "groupe cybertek"},
    "ldlc": {"ldlc", "groupe ldlc"},
    "materielnet": {"materiel.net", "matériel.net", "groupe ldlc"},
    "topachat": {"topachat", "top achat", "groupe ldlc"},
    "rueducommerce": {"rue du commerce", "rueducommerce", "rue du commerce rdc"},
    "caseking": {"caseking", "caseking gmbh"},
    "instinctgaming": {"instinct gaming"},
    "fnac": {"fnac", "fnac direct", "fnac.com"},
    "microconcept": {"microconcept", "micro concept"},
}
PRODUCT_PATHS = {
    "alternate": re.compile(r"/[^/]+/[^/]+/html/product/\d+"),
    "cybertek": re.compile(r"/[^/]+-\d+"),
    "grosbill": re.compile(r"/[^/]+-\d+"),
    "ldlc": re.compile(r"/fiche/PB\d+\.html"),
    "materielnet": re.compile(r"/produit/\d+\.html"),
    "topachat": re.compile(r"/pages/detail2_cat_est_micro_puis_rubrique_est_wme_ddr5_puis_ref_est_in\d+\.html"),
    "rueducommerce": re.compile(r"/p/[rm]\d+\.html"),
    "caseking": re.compile(r"/[^/]+/[A-Z]+-[0-9]+\.html"),
    "instinctgaming": re.compile(r"/memoire-pc/[A-Za-z0-9_.-]+"),
    "fnac": re.compile(r"/[^/]+/a\d+/w-4"),
    "microconcept": re.compile(r"/catalog/product/view/id/\d+/s/[^/]+/category/\d+/"),
}
STOCK = {
    "instock": "in_stock",
    "limitedavailability": "in_stock",
    "outofstock": "out_of_stock",
    "soldout": "out_of_stock",
    "preorder": "preorder",
    "presale": "preorder",
    "backorder": "backorder",
}
CONDITION = {"newcondition": "new", "refurbishedcondition": "refurbished", "usedcondition": "used"}
CACHED_PAGES = {"ldlc", "materielnet", "rueducommerce"}
MAX_CURRENT_CACHE_AGE = 3600
MAX_PUBLISHED_CACHE = 36 * 3600
NOT_DESKTOP = re.compile(r"\b(?:so[ -]?dimm|rdimm|lrdimm|sodimm|registered|camm2?)\b", re.I)
LDLC_OFFER_BLOCK = re.compile(r"""document\.querySelectorAll\('\[id\*="pdt"\]\[data-offer-id="([\w-]+)"\]'\);""")
LDLC_PRICE_HTML = re.compile(r"""querySelector\('\.price'\)\.outerHTML\s*=\s*'([^']*)'""")


class PublicBatchUnavailable(FeedError):
    def __init__(self, next_cursor):
        super().__init__("Fiches publiques temporairement inaccessibles ou en cache trop ancien")
        self.next_cursor = next_cursor


def public_url(url, host):
    """Gate the network and product links to the configured public HTTPS origin."""
    if not link(url):
        return False
    parsed = urlsplit(url)
    return parsed.hostname == host and parsed.netloc == host and not parsed.fragment


class PublicReader:
    def __init__(self, client, host, max_age):
        self.client = client
        self.host = host
        self.max_age = max_age
        self.robots = None
        self.spacing = 2.0
        self.last_request = None
        self.last_age = 0

    async def get(self, url, *, robots=False, fresh=True):
        if not public_url(url, self.host):
            raise FeedError("Adresse publique hors du domaine marchand")
        if not robots and (self.robots is None or not self.robots.can_fetch(url, AGENT)):
            raise FeedError("Chemin écarté par robots.txt", retry_after=86400)
        if self.last_request is not None:
            elapsed = asyncio.get_running_loop().time() - self.last_request
            if elapsed < self.spacing:
                await asyncio.sleep(self.spacing - elapsed)
        self.last_request = asyncio.get_running_loop().time()
        headers = {
            "User-Agent": AGENT + "/1.1",
            "Accept": "text/plain" if robots else "text/html",
            "Accept-Language": "fr-FR,fr;q=0.9",
            "Cache-Control": "no-cache",
        }
        try:
            # Explicitly avoid cookies, credentials and redirects for public price checks.
            req = self.client.build_request("GET", url, headers=headers)
            for name in ("Cookie", "Authorization"):
                req.headers.pop(name, None)
            res = await self.client.send(req, stream=True, follow_redirects=False)
            try:
                if res.status_code != 200:
                    delay = retry_after(res.headers.get("Retry-After", ""))
                    if res.status_code in {401, 403}:
                        delay = max(delay, 86400)
                    raise FeedError(f"Page publique HTTP {res.status_code}", delay, rate_limited=res.status_code == 429)
                content_type = res.headers.get("Content-Type", "").lower()
                if ("text/plain" if robots else "text/html") not in content_type:
                    raise FeedError("Type de page publique inattendu")
                age = res.headers.get("Age", "")
                self.last_age = int(age[:10]) if age.isascii() and age.isdigit() else 0
                if fresh and self.last_age > self.max_age:
                    raise FeedError("Page en cache chez le marchand au-delà de la fenêtre de fraîcheur")
                limit = 512_000 if robots else 2_500_000
                body = bytearray()
                async for part in res.aiter_bytes(32768):
                    body.extend(part)
                    if len(body) > limit:
                        raise FeedError("Page publique trop volumineuse")
                return bytes(body)
            finally:
                await res.aclose()
        except httpx.HTTPError as error:
            raise FeedError("Lecture de la page publique interrompue") from error

    async def rules(self):
        content = await self.get(f"https://{self.host}/robots.txt", robots=True, fresh=False)
        self.robots = Protego.parse(content.decode("utf-8-sig", errors="replace"))
        self.spacing = max(self.spacing, self.robots.crawl_delay(AGENT) or 0)
        rate = self.robots.request_rate(AGENT)
        if rate and rate.requests:
            self.spacing = max(self.spacing, rate.seconds / rate.requests)


def candidate_urls(html, url, layout):
    soup = BeautifulSoup(html, "html.parser")
    selectors = {
        "alternate": ("a.productBox", ".product-name"),
        "cybertek": ("a.card-name", None),
        "grosbill": ("a.p-name", None),
        "ldlc": ("li.pdt-item h3 a[href]", None),
        "materielnet": ("a.c-product__link", ".c-product__title"),
        "topachat": ("a.product-list__product", ".product__label"),
        "rueducommerce": (".listing-product__infos a[href]", "h3"),
        "caseking": ('a[data-qa="product-tile-name-link"]', None),
        "instinctgaming": (".product-container .product-name a[href]", None),
        "fnac": ("a.Article-title[href]", None),
        "microconcept": ("a.c-preview__link[href]", ".c-preview__name"),
    }
    selector, title_selector = selectors[layout]
    anchors = soup.select(selector)
    if not anchors:
        raise FeedError("Cartes produit introuvables dans le catalogue public")
    host = ORIGINS[layout]
    eligible = []
    for anchor in anchors:
        title = anchor.select_one(title_selector) if title_selector else anchor
        if title is None:
            continue
        label = title.get_text(" ", strip=True)
        probable_caseking_kit = layout == "caseking" and re.search(r"\bDDR5\b.*\b32\s*GB\s+Dual-Kit\b", label, re.I)
        if not (specs_from({"form": "DIMM"}, label) or probable_caseking_kit):
            continue
        target = urljoin(url, anchor.get("href") or "")
        parsed = urlsplit(target)
        if (public_url(target, host) and not parsed.query
                and PRODUCT_PATHS[layout].fullmatch(unquote(parsed.path))):
            eligible.append(target)
    return list(dict.fromkeys(eligible)), len(anchors)


def structured_product(soup):
    found = []
    for node in soup.select('script[type="application/ld+json"]'):
        try:
            value = json.loads(node.string or node.get_text())
        except (ValueError, RecursionError):
            continue
        if isinstance(value, dict):
            value = value.get("@graph", [value])
        if not isinstance(value, list):
            continue
        found.extend(item for item in value if isinstance(item, dict) and item.get("@type") == "Product")
    return found[0] if len(found) == 1 else None


def last_segment(value):
    return key(clean(value).rstrip("/").rsplit("/", 1)[-1])


def field_map(soup):
    fields = {}
    for tr in soup.select("tr"):
        cells = [cell.get_text(" ", strip=True) for cell in tr.find_all(["td", "th"], recursive=False)]
        if len(cells) >= 2:
            fields[key(cells[0])] = cells[-1]
    for label in soup.select("table.c-specs__table td.label"):
        value = label.find_next_sibling("td", class_="value")
        if value:
            fields[key(label.get_text(" ", strip=True))] = value.get_text(" ", strip=True)
    for row in soup.select(".ps-preview-spec__row, .product-attributes-label"):
        if row.name == "span":
            value = row.parent.select_one(".product-attributes-value")
            if value:
                fields[key(row.get_text(" ", strip=True))] = value.get_text(" ", strip=True)
        else:
            label, value = row.select_one("dt"), row.select_one("dd")
            if label and value:
                fields[key(label.get_text(" ", strip=True))] = value.get_text(" ", strip=True)
    for label in soup.select(".data-sheet dt, .f-productProperties__item dt"):
        value = label.find_next_sibling()
        if value and value.name == "dd":
            fields[key(label.get_text(" ", strip=True))] = value.get_text(" ", strip=True)
    return fields


def price_text(value):
    return f"{value // 100}.{value % 100:02d}" if value is not None else ""


def exact_shipping(offer):
    details = offer.get("shippingDetails", [])
    if isinstance(details, dict):
        details = [details]
    values = []
    for option in details if isinstance(details, list) else []:
        if not isinstance(option, dict):
            continue
        zone, rate = option.get("shippingDestination"), option.get("shippingRate")
        if not isinstance(zone, dict) or not isinstance(rate, dict):
            continue
        if zone.get("addressCountry") != "FR" or any(zone.get(k) for k in ("addressRegion", "postalCode", "postalCodeRange")):
            continue
        if isinstance(rate.get("value"), (str, int, float)) and rate.get("currency") == "EUR":
            amount = cents(rate["value"])
            if amount is not None:
                values.append(amount)
    return min(values, default=None)


def tariff_alternate(html):
    matches = [
        cents(row.select("td")[-1].get_text(" ", strip=True))
        for row in BeautifulSoup(html, "html.parser").select("tr")
        if len(row.select("td")) == 2 and
        key(row.select_one("td").get_text(" ", strip=True)) == "marchandises expédiées dans un colis standard"
    ]
    return matches[0] if len(matches) == 1 else None


def tariff_caseking(html):
    for script in BeautifulSoup(html, "html.parser").find_all("script"):
        match = re.search(r"'Frankreich'\s*:\s*\{\s*'DHL'\s*:\s*\[[^\n]+\],\s*'UPS'\s*:\s*\[([\d.]+),",
                          script.string or "")
        if match:
            return cents(match[1])
    return None


def material_prices(html, url):
    """Price of the direct offer embedded in the current category, independent of older fiches."""
    prices = {}
    for card in BeautifulSoup(html, "html.parser").select('.c-product-block[data-is-marketplace="0"]'):
        anchor = card.select_one("a.c-product__link[href]")
        price = card.select_one(".o-product__price")
        if anchor and price:
            amount = cents(price.get_text("", strip=True).replace("€", "."))
            if amount is not None:
                prices[urljoin(url, anchor["href"])] = amount
    return prices


def ldlc_prices(html, url):
    soup = BeautifulSoup(html, "html.parser")
    offer_prices = {}
    for script in soup.find_all("script"):
        # LDLC renders the displayed price from inline data keyed by the card's offer ID.
        blocks = LDLC_OFFER_BLOCK.split(script.string or "")
        for offer_id, block in zip(blocks[1::2], blocks[2::2], strict=True):
            fragment = LDLC_PRICE_HTML.search(block)
            if fragment:
                displayed = BeautifulSoup(fragment[1], "html.parser").get_text("", strip=True)
                offer_prices[offer_id] = cents(displayed.replace("€", "."))

    prices = {}
    for card in soup.select("li.pdt-item[data-offer-id]"):
        anchor = card.select_one("h3 a[href]")
        direct = card.select_one('button.add-to-cart[data-is-marketplace="0"]')
        offer_id = card["data-offer-id"]
        if anchor and direct and direct.get("data-offer-id") == offer_id and offer_prices.get(offer_id):
            prices[urljoin(url, anchor["href"])] = offer_prices[offer_id]
    return prices


CATALOG_PRICE_READERS = {"ldlc": ldlc_prices, "materielnet": material_prices}


def local_seller(soup, offer, layout):
    data = offer.get("seller") or {}
    name = clean(data.get("name")) if isinstance(data, dict) else ""
    if not name and layout == "caseking":
        # The public Caseking storefront sells its own products; its Offer has no seller object.
        name = "Caseking"
    if key(name) in SELLERS[layout]:
        return "", None
    if name and layout == "fnac":
        panel = soup.select_one(".f-faMpSeller--priceBox")
        merchant = panel.select_one(".f-faMpSeller__name") if panel else None
        if not merchant or key(merchant.get_text(" ", strip=True)) != key(name):
            return None, None
        rating = panel.select_one(".f-rating__average")
        votes = panel.select_one(".f-rating__labelNum")
        mean = cents(rating.get_text(strip=True)) if rating else None
        sales = re.sub(r"\s+", "", votes.get_text(strip=True)) if votes else ""
        score = round(mean / 5) if mean is not None and 0 <= mean <= 500 and sales.isascii() and sales.isdecimal() and int(sales) >= 20 else None
        return name, score
    if not name or layout != "rueducommerce":
        return None, None
    panel = soup.select_one(".product__seller")
    rating = re.search(r"note de\s+(\d+(?:[,.]\d+)?)\s*/\s*10\s*,\s*(\d+)\s+avis",
                       panel.get_text(" ", strip=True) if panel else "", re.I)
    score = round(float(rating[1].replace(",", ".")) * 10) if rating and int(rating[2]) >= 20 else None
    return name, score


def fnac_shipping(soup, seller):
    # Use the dated standard delivery quote from the same buy box, outside membership offers.
    if seller:
        quote = soup.select_one(".f-buyBox-shipping .f-buyBox-delivery .f-deliveryInfo__price")
        date = soup.select_one('.f-buyBox-shipping [data-automation-id="product-shipping-date"]')
    else:
        delivery = soup.select_one('.f-buyBox-shipping .f-deliveryInfo[data-shp-id="1"]')
        quote = delivery.select_one(".f-deliveryInfo__price") if delivery else None
        date = delivery.find_next_sibling() if delivery else None
        if date and "f-deliveryInfo__date" not in date.get("class", []):
            date = None
    if quote and date and date.get_text(strip=True):
        label = quote.get_text(" ", strip=True)
        if key(label) == "gratuit":
            return 0
        if "€" in label:
            return cents(label)
    return None


def product_entry(html, url, source, tariff, *, cache_age=0, catalog_price=None):
    soup = BeautifulSoup(html, "html.parser")
    data = structured_product(soup)
    if data is None or not isinstance(data.get("offers"), dict):
        return None
    offer = data["offers"]
    if offer.get("@type") != "Offer":
        return None
    layout = source.public_layout
    seller, seller_score = local_seller(soup, offer, layout)
    if seller is None:
        return None
    if layout == "microconcept":
        if not PRODUCT_PATHS[layout].fullmatch(urlsplit(url).path):
            return None
        product_id = urlsplit(url).path.split("/")[5]
        published_url = offer.get("url")
        if not public_url(published_url, ORIGINS[layout]) or not urlsplit(published_url).path.endswith(f"-{product_id}.html"):
            return None
    elif offer.get("url") and unquote(str(offer["url"])) != unquote(url):
        return None
    if layout == "fnac" and unquote(str(data.get("url", ""))) != unquote(url):
        return None
    fields = field_map(soup)
    title = clean(data.get("name"))
    brand = data.get("brand", {})
    brand = clean(brand.get("name")) if isinstance(brand, dict) else clean(brand)
    description = clean(data.get("description"), 2500)
    detail_text = clean(" ".join(node.get_text(" ", strip=True) for node in soup.select(".pdp-desc-row__text")), 4000)
    form = (fields.get("conception") or fields.get("support de mémoire") or fields.get("format de mémoire")
            or fields.get("format de la mémoire") or fields.get("format") or fields.get("speicherbauform"))
    if layout == "instinctgaming":
        form = fields.get("type de mémoire")
    elif layout == "microconcept":
        detail = soup.select_one(".tab-content .std")
        detail_text = clean(detail.get_text(" ", strip=True), 4000) if detail else detail_text
    if layout == "caseking":
        kit = re.search(r"\b2\s*[x×]\s*16\s*GB\b", description, re.I)
        if not kit or not form:
            return None
        title += " (2 × 16 GB)"
    if layout == "topachat" and not form and key(fields.get("type de mémoire", "")) == "ddr5" and "cudimm" in fields:
        # wme_ddr5 is the desktop category; Top Achat lists portable SO-DIMM in a separate category.
        form = "CUDIMM" if key(fields["cudimm"]) == "oui" else "DIMM"
    proof = " ".join((title, form or "", description, detail_text))
    if NOT_DESKTOP.search(proof):
        return None
    if not form and re.search(r"\b(?:(?:cu|u)?dimm|288[ -]*(?:pins?|broches)|(?:pc|ordinateurs?) de bureau)\b", proof, re.I):
        form = "DIMM"
    if not specs_from({"form": form}, title):
        return None
    contains_brand = not brand or re.search(r"(?<!\w)" + re.escape(brand) + r"(?!\w)", title, re.I)
    name = title if contains_brand else f"{brand} {title}"
    speed = (fields.get("fréquence (mhz)") or fields.get("fréquence") or fields.get("arbeitsspeicher takt")
             or fields.get("fréquence mémoire"))
    latency = fields.get("latence cas (cl)") or fields.get("latence cas") or fields.get("cas latency")
    if layout == "caseking":
        latency = re.search(r"CL\s*(\d{2,3})", fields.get("speicherlatenzen", ""), re.I)
        latency = latency[1] if latency else None
    timings = next((tr.get_text(" ", strip=True) for tr in soup.select("tr")
                    if "CAS Latency (CL)" in tr.get_text(" ", strip=True)), "")
    cas = re.search(r"\b(\d{2,3})\s*(?:ms)?$", latency or timings)
    speed_value = re.search(r"\b(\d{4,5})\s*(?:mhz|mt/s)\b", (speed or "") + " " + description, re.I)
    features = " ".join(tr.get_text(" ", strip=True) for tr in soup.select("tr")
                        if tr.get_text(" ", strip=True).casefold().startswith(("profils ", "profil oc ")))
    verified_stock = cache_age <= MAX_CURRENT_CACHE_AGE
    catalog_amount = catalog_price if not seller else None
    if cache_age > MAX_PUBLISHED_CACHE and catalog_amount is None:
        return None
    shipping = exact_shipping(offer) if verified_stock or catalog_amount is None else None
    if layout == "fnac" and shipping is None and verified_stock:
        shipping = fnac_shipping(soup, seller)
    image = data.get("image")
    if isinstance(image, list):
        image = image[0] if image else None
    amount = cents(offer.get("price"))
    if catalog_amount is not None:
        amount = catalog_amount
    if amount is None:
        return None
    estimated = shipping is None and tariff is not None
    country = "DE" if layout == "caseking" else None
    condition = CONDITION.get(last_segment(offer.get("itemCondition")), "unknown")
    if layout == "caseking" and condition == "unknown" and not re.search(r"b[ -]ware|gebraucht|refurbished", title, re.I):
        # The dedicated Caseking DDR5 retail catalog is separate from the refurbished outlet.
        condition = "new"
    mpn = fields.get("mpn") if layout == "caseking" else data.get("mpn") or fields.get("modèle") or fields.get("référence fabricant")
    if layout == "fnac":
        reference = re.search(r"\bréférence\s+([A-Z0-9][A-Z0-9_-]*\d[A-Z0-9_-]+)\b", description)
        mpn = reference[1] if reference else mpn
        if re.search(r"\bCrucial\b", title, re.I) and key(brand) == "micron technology":
            brand = "Crucial"
            name = title
    if layout == "topachat" and re.fullmatch(r"(?:BUN|IN)\d+", str(mpn or ""), re.I):
        mpn = None
    # Keep the offer id stable across all existing sources.
    leaf = urlsplit(url).path.rsplit("/", 1)[-1]
    identifier = leaf if layout == "caseking" else leaf.rsplit("-", 1)[-1]
    if layout == "instinctgaming":
        identifier = leaf
    if layout == "fnac":
        identifier = urlsplit(url).path.split("/")[-2]
    if layout == "microconcept":
        identifier = product_id
    return normalize({
        "id": identifier,
        "title": name, "form": form, "brand": brand, "url": url, "image": image,
        "mpn": mpn, "gtin": data.get("gtin13") or data.get("gtin14") or data.get("gtin8") or data.get("gtin") or fields.get("ean"),
        "stock": STOCK.get(last_segment(offer.get("availability")), "unknown") if verified_stock else "unknown",
        "condition": condition,
        "price": price_text(amount), "currency": offer.get("priceCurrency"),
        "shipping_fr": price_text(tariff if estimated else shipping),
        "shipping_estimated": estimated,
        "public_cache_age": cache_age,
        "price_country": country,
        "speed": speed_value[1] if speed_value else speed,
        "cl": cas[1] if cas else None,
        "expo": True if re.search(r"\bEXPO\b", features) else None,
        "xmp": True if re.search(r"\bXMP\s*(?:\(version\s*)?3\.0", features, re.I) else None,
        "rgb": {"rgb": True, "sans rgb": False}.get(key(fields.get("eclairage rgb", ""))),
        "color": fields.get("couleur"),
        "capacity": fields.get("capacité ram"), "modules": fields.get("nombre de barrettes"),
        "seller": seller, "seller_score": seller_score,
    }, source)


def select_batch(links, cursor, limit):
    options = list(dict.fromkeys(links))
    if not options:
        return [], 0
    start = cursor % len(options)
    take = min(limit, len(options))
    batch = (options[start:] + options[:start])[:take]
    return batch, (start + take) % len(options)


async def download_public(client, source, cursor=0):
    host = ORIGINS[source.public_layout]
    reader = PublicReader(client, host, MAX_CURRENT_CACHE_AGE)
    read_catalog_prices = CATALOG_PRICE_READERS.get(source.public_layout)
    try:
        async with asyncio.timeout(150):
            await reader.rules()
            links = []
            count = 0
            prices = {}
            for index in range(source.catalog_pages):
                if not index:
                    url = source.url
                elif index <= len(source.catalog_additional_urls):
                    url = source.catalog_additional_urls[index - 1]
                elif source.catalog_page_template:
                    url = source.catalog_page_template.replace("{page}", str(index + 1))
                else:
                    url = f"{source.url}?page={index + 1}"
                if not reader.robots.can_fetch(url, AGENT):
                    if index == 0:
                        raise FeedError("Le catalogue est écarté par robots.txt", retry_after=86400)
                    break
                try:
                    html = await reader.get(url, fresh=read_catalog_prices is None)
                    if reader.last_age > MAX_PUBLISHED_CACHE:
                        raise FeedError("Catalogue marchand en cache depuis plus de 36 heures")
                    page_links, cards = await asyncio.to_thread(candidate_urls, html, url, source.public_layout)
                except FeedError as err:
                    if index and not err.retry_after and not err.rate_limited:
                        break
                    raise
                count += cards
                links.extend(page_links)
                if read_catalog_prices and reader.last_age <= MAX_CURRENT_CACHE_AGE:
                    prices.update(await asyncio.to_thread(read_catalog_prices, html, url))
            tariff = None
            if source.shipping_url and reader.robots.can_fetch(source.shipping_url, AGENT):
                parse_tariff = tariff_caseking if source.public_layout == "caseking" else tariff_alternate
                tariff = await asyncio.to_thread(parse_tariff, await reader.get(source.shipping_url, fresh=False))
            entries = []
            accessible = 0
            inspected, next_cursor = select_batch(links, cursor, source.product_limit)
            if prices and source.product_limit > 1 and not any(url in prices for url in inspected):
                # Keep rotating through the catalogue while reserving slots for current direct prices.
                priced_links = [url for url in links if url in prices]
                fallback, _ = select_batch(priced_links, cursor, min(2, source.product_limit - 1))
                inspected, next_cursor = select_batch(links, cursor, source.product_limit - len(fallback))
                inspected.extend(fallback)
            for url in inspected:
                if not reader.robots.can_fetch(url, AGENT):
                    continue
                try:
                    html = await reader.get(url, fresh=source.public_layout not in CACHED_PAGES)
                    if reader.last_age > MAX_PUBLISHED_CACHE and url not in prices:
                        continue
                except FeedError as err:
                    if not err.retry_after and not err.rate_limited:
                        continue
                    raise
                accessible += 1
                row = await asyncio.to_thread(product_entry, html, url, source, tariff,
                                              cache_age=reader.last_age, catalog_price=prices.get(url))
                if row is not None:
                    entries.append(row)
            if inspected and not accessible:
                raise PublicBatchUnavailable(next_cursor)
            return Batch(entries, None, None, count, len(set(links)), len(inspected), next_cursor)
    except TimeoutError as error:
        raise FeedError("Délai maximum de relevé des pages publiques dépassé") from error
