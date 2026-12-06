import asyncio
import csv
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import gzip
import io
from os import getenv

from defusedxml.ElementTree import iterparse
import httpx

from .normalize import Entry, cents, date_epoch, normalize, link

MAX_COMPRESSED = 32 * 1024 * 1024
MAX_EXPANDED = 96 * 1024 * 1024

AWIN = {
    "id": ("merchant_product_id", "product_id", "aw_product_id"), "title": ("product_name",),
    "url": ("merchant_deep_link", "deep_link", "aw_deep_link"),
    "image": ("merchant_image_url", "image_url", "aw_image_url"),
    "brand": ("brand_name", "brand"), "price": ("search_price", "price"),
    "currency": ("currency",), "category": ("merchant_category", "category_name"),
    "mpn": ("mpn", "model_number"), "gtin": ("ean", "product_GTIN", "gtin", "upc"),
    "stock": ("in_stock", "availability"), "condition": ("product_condition", "condition"),
    "reference": ("rrp_price",), "color": ("colour", "color"),
}


class FeedError(Exception):
    def __init__(self, message, retry_after=0, rate_limited=False):
        super().__init__(message)
        self.retry_after = retry_after
        self.rate_limited = rate_limited


@dataclass
class Batch:
    entries: list[Entry] | None
    etag: str | None
    modified: str | None
    row_count: int = 0
    catalog_candidates: int = 0
    inspected: int = 0
    next_cursor: int | None = None


def retry_after(value: str) -> int:
    try:
        if value.isascii() and value.isdigit():
            return int(value[:10])
        return max(0, int((parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds()))
    except (ValueError, TypeError, OverflowError):
        return 0


def csv_rows(body, source):
    text = io.TextIOWrapper(io.BytesIO(body), encoding="utf-8-sig", newline="")
    sample = text.read(8192)
    if not sample.strip():
        raise FeedError("Flux CSV vide")
    text.seek(0)
    # Choose the delimiter on the header. Quoted commas in descriptions cannot skew it.
    header_line = sample.splitlines()[0]
    delimiter = max((",", ";", "\t", "|"), key=lambda d: len(next(csv.reader([header_line], delimiter=d))))
    reader = csv.DictReader(text, delimiter=delimiter)
    available = set(reader.fieldnames or [])
    alternatives = AWIN if source.adapter == "awin" else {}
    mapping = {field: next((column for column in choices if column in available), field)
               for field, choices in alternatives.items()} | source.columns
    required = {mapping.get(field, field) for field in ("id", "title", "price", "url")}
    if not required.issubset(available):
        raise FeedError("Colonnes id, title, price ou url introuvables dans le flux")
    for row in reader:
        if None in row:
            raise FeedError("Ligne CSV avec des champs excédentaires")
        out = dict(row)
        out.update({field: row.get(column) for field, column in mapping.items() if column in row})
        if source.adapter == "awin":
            for field, choices in AWIN.items():
                if field not in source.columns and not out.get(field):
                    out[field] = next((row[column] for column in choices if row.get(column)), None)
        yield out


def google_rows(body, source):
    root = None
    mapping = {"link": "url", "image_link": "image", "product_type": "category",
               "availability": "stock", "sale_price_effective_date": "period"}
    for mode, element in iterparse(io.BytesIO(body), events=("start", "end")):
        tag = element.tag.rsplit("}", 1)[-1]
        if mode == "start" and tag in {"channel", "feed"}:
            root = element
        if mode != "end" or tag not in {"item", "entry"}:
            continue
        row = {}
        shipping = []
        for field in element:
            name = field.tag.rsplit("}", 1)[-1]
            if name == "shipping":
                parts = {node.tag.rsplit("}", 1)[-1]: node.text for node in field}
                if parts.get("country") == "FR" and not any(parts.get(k) for k in ("region", "postal_code", "location_id", "location_group_name")):
                    cost = parts.get("price") or ""
                    if cost.endswith(" EUR"):
                        amount = cents(cost)
                        if amount is not None:
                            shipping.append(amount)
                        row["destination_fr"] = "true"
            elif name == "link":
                if field.get("rel", "alternate") == "alternate":
                    row["url"] = field.text or field.get("href")
            else:
                row[mapping.get(name, name)] = field.text
        if shipping:
            row["shipping_fr"] = f"{min(shipping) / 100:.2f}"
        period = (row.get("period") or "").split("/")
        stamp = int(datetime.now(timezone.utc).timestamp())
        if row.get("sale_price") and len(period) == 2:
            start, end = map(date_epoch, period)
            if start is not None and end is not None and start <= stamp < end:
                row["reference"] = row["price"]
                row["price"] = row["sale_price"]
                row["promo_end"] = period[1]
        yield row | {field: row.get(column) for field, column in source.columns.items() if column in row}
        element.clear()
        if root is not None:
            root.remove(element)


def parse(body: bytes, source) -> tuple[list[Entry], int]:
    if len(body) > MAX_EXPANDED:
        raise FeedError("Flux trop volumineux")
    if body.startswith(b"\x1f\x8b"):
        with gzip.GzipFile(fileobj=io.BytesIO(body)) as compressed:
            body = compressed.read(MAX_EXPANDED + 1)
        if len(body) > MAX_EXPANDED:
            raise FeedError("Flux décompressé trop volumineux")
    entries = []
    rows = google_rows(body, source) if source.adapter == "google" else csv_rows(body, source)
    count = 0
    age = datetime.now(timezone.utc).timestamp() - source.max_feed_age_hours * 3600
    stale_ddr5 = False
    for row in rows:
        count += 1
        entry = normalize(row, source)
        if entry:
            if source.date_field and (date_epoch(row.get(source.date_field)) or 0) < age:
                stale_ddr5 = True
                continue
            entries.append(entry)
    if stale_ddr5 and not entries:
        raise FeedError("Aucun kit avec une date de mise à jour récente et valide")
    if not count:
        raise FeedError("Flux sans ligne produit")
    return entries, count


async def download(client: httpx.AsyncClient, source, etag, modified) -> Batch:
    if not link(source.url):
        raise FeedError("Une URL HTTPS de flux est requise")
    headers = {"Accept": "text/csv, application/xml, application/gzip, application/octet-stream",
               "Accept-Encoding": "identity"}
    token = getenv(f"{source.env_prefix}_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if etag and not source.date_field:
        headers["If-None-Match"] = etag
    if modified and not source.date_field:
        headers["If-Modified-Since"] = modified
    try:
        async with asyncio.timeout(90):
            async with client.stream("GET", source.url, headers=headers) as res:
                if res.status_code == 304 and (etag or modified):
                    return Batch(None, etag, modified)
                if res.status_code != 200:
                    raise FeedError(f"Flux HTTP {res.status_code}", retry_after(res.headers.get("Retry-After", "")),
                                    rate_limited=res.status_code == 429)
                body = bytearray()
                async for chunk in res.aiter_bytes(65536):
                    body.extend(chunk)
                    if len(body) > MAX_COMPRESSED:
                        raise FeedError("Téléchargement de flux trop volumineux")
                entries, count = await asyncio.to_thread(parse, bytes(body), source)
                return Batch(entries, res.headers.get("ETag"), res.headers.get("Last-Modified"), count)
    except httpx.TimeoutException as exc:
        raise FeedError("Délai réseau dépassé") from exc
    except httpx.HTTPError as exc:
        raise FeedError("Échec réseau ou TLS") from exc
    except TimeoutError as exc:
        raise FeedError("Délai de récupération dépassé") from exc
    except FeedError:
        raise
    except (ValueError, OSError, EOFError, csv.Error, SyntaxError) as exc:
        raise FeedError("Format du flux illisible ou invalide") from exc
