import asyncio
import html
import json

import httpx
import pytest

from hunter.settings import Source
from hunter.sources.feeds import FeedError
from hunter.sources.public import PublicBatchUnavailable, PublicReader, candidate_urls, download_public, product_entry, tariff_alternate


HOST = "www.alternate.fr"
URL = f"https://{HOST}/Patriot/Kit-test-2x16/html/product/123"
ROW = Source(
    id="alternate", name="Alternate", adapter="public", public_layout="alternate",
    catalog_url=f"https://{HOST}/catalog-test", destination_fr=True, direct_sales=True,
    vat_fr_included=True, stock_authoritative=True,
)


def fiche(*, title="DDR5-6000 32 Go (2 × 16 Go) TEST", form="DIMM", country="DE",
          price="600.00", seller="ALTERNATE GmbH"):
    data = {
        "@type": "Product", "name": title, "brand": {"name": "Patriot"},
        "offers": {
            "@type": "Offer", "url": URL, "seller": {"name": seller}, "price": price, "priceCurrency": "EUR",
            "availability": "https://schema.org/InStock", "itemCondition": "NewCondition",
            "shippingDetails": {
                "shippingDestination": {"addressCountry": country},
                "shippingRate": {"value": "9.90", "currency": "EUR"},
            },
        },
    }
    return (
        '<script type="application/ld+json">' + json.dumps([data]) + '</script>'
        '<table><tr><td>Conception</td><td>' + html.escape(form) + '</td></tr>'
        '<tr><td>Timings</td><td>CAS Latency (CL)</td><td>30</td></tr></table>'
    ).encode()


def test_public_country_and_shipping_evidence():
    tariff = tariff_alternate(
        "<table><tr><td>Marchandises expédiées dans un colis standard</td><td>€ 10.98</td></tr></table>".encode()
    )
    estimate = product_entry(fiche(), URL, ROW, tariff)
    assert estimate.stock == "in_stock" and estimate.condition == "new"
    assert estimate.total == 61098 and estimate.extra["shipping_estimated"]
    assert estimate.specs["cl"] == 30
    exact = product_entry(fiche(country="FR"), URL, ROW, tariff)
    assert exact.total == 60990 and not exact.extra["shipping_estimated"]
    assert product_entry(fiche(), URL, ROW, None).total is None


def test_instinct_gaming_uses_the_maker_reference_and_french_shipping():
    url = "https://www.instinctgaming.gg/memoire-pc/CT2K16G48C40U5"
    source = ROW.model_copy(update={"id": "instinctgaming", "public_layout": "instinctgaming",
                                    "name": "Instinct Gaming", "catalog_url": "https://www.instinctgaming.gg/memoire-pc"})
    body = fiche(title="Crucial DDR5-4800 32 Go (2 × 16 Go)", country="FR", seller="Instinct Gaming", form="")
    body = body.replace(URL.encode(), url.encode())
    details = b"<dl class='data-sheet'><dt>Type de m&eacute;moire</dt><dd>DDR5 UDIMM</dd><dt>R&eacute;f&eacute;rence Fabricant</dt><dd>CT2K16G48C40U5</dd></dl>"
    offer = product_entry(body + details, url, source, None)
    assert offer.external_id == offer.extra["mpn"] == "CT2K16G48C40U5"
    assert offer.stock == "in_stock" and offer.total == 60990


def test_fnac_checks_the_main_seller_and_shipping_quote():
    url = "https://www.fnac.com/GSkill-DDR5/a120/w-4"
    source = ROW.model_copy(update={"id": "fnac", "public_layout": "fnac", "name": "Fnac",
                                    "catalog_url": "https://www.fnac.com/informatique/ram-ddr5-32gb/q"})
    body = fiche(country="DE", seller="Marchand A").replace(URL.encode(), url.encode())
    body = body.replace(b'"@type": "Product"', b'"@type": "Product", "url": "' + url.encode() + b'"')
    seller = b'<div class="f-faMpSeller--priceBox"><a class="f-faMpSeller__name">Marchand A</a><span class="f-rating__average">4,7</span><span class="f-rating__labelNum">100</span></div>'
    quote = b'<p class="f-buyBox-shipping"><span class="f-buyBox-delivery"><span class="f-deliveryInfo__price">gratuit</span></span><span data-automation-id="product-shipping-date">Livraison le 10/12</span></p>'
    offer = product_entry(body + seller + quote, url, source, None)
    assert offer.total == 60000 and offer.seller == "Marchand A" and offer.seller_score == 94
    assert product_entry(body + seller, url, source, None).total is None
    assert product_entry(body + seller.replace(b"Marchand A", b"Marchand B") + quote, url, source, None) is None
    direct = body.replace(b"Marchand A", b"FNAC.COM").replace(b">DIMM<", b"><")
    standard = b'''<dl class="f-productProperties__item"><dt>Format de la m&eacute;moire</dt><dd>DIMM</dd></dl>
      <div class="f-buyBox-shipping">
        <div class="f-deliveryInfo" data-shp-id="1"><span class="f-deliveryInfo__price">4,90 &euro;</span></div>
        <span class="f-deliveryInfo__date">Le 10/12</span>
        <div class="f-deliveryInfo" data-shp-id="71"><span class="f-deliveryInfo__price">Gratuit</span></div>
      </div>'''
    offer = product_entry(direct + standard, url, source, None)
    assert offer.total == 60490 and offer.seller is None and offer.seller_score == 95


@pytest.mark.parametrize("changes", [
    {"form": "SO-DIMM"}, {"form": "RDIMM"}, {"form": ""},
    {"title": "DDR5 32 Go (1 × 32 Go)"}, {"title": "DDR4 32 Go (2 × 16 Go)"},
    {"seller": "Vendeur tiers"}, {"price": "non disponible"},
])
def test_public_rejects_unproven_kits(changes):
    assert product_entry(fiche(**changes), URL, ROW, None) is None


def test_catalog_navigation_stays_on_expected_public_product_pages():
    links = (
        (URL, "DDR5-6000 32 Go 2x16 Go"),
        ("https://example.test/Patriot/Kit-test/html/product/456", "DDR5 32 Go 2×16 Go"),
        ("/Patriot/Kit-test/html/product/789", "DDR5 64 Go 2x32 Go"),
        ("/login", "DDR5 32 Go 2x16 Go"),
    )
    content = "".join(f'<a class="productBox" href="{link}"><span class="product-name">{title}</span></a>' for link, title in links)
    found, count = candidate_urls(content, ROW.url, ROW.public_layout)
    assert found == [URL]
    assert count == len(links)


def test_public_reader_obeys_robots_and_retry_after():
    requested = []

    async def route(req):
        requested.append(req.url.path)
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /limited*\n", headers={"Content-Type": "text/plain"})
        assert req.headers["User-Agent"].startswith("DDR5DealHunter")
        assert "Cookie" not in req.headers
        return httpx.Response(429, headers={"Retry-After": "30"})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(route), cookies={"test": "temporary"}) as client:
            reader = PublicReader(client, HOST, 3600)
            await reader.rules()
            with pytest.raises(FeedError, match="robots"):
                await reader.get(f"https://{HOST}/limited-for-test")
            reader.last_request = None
            with pytest.raises(FeedError) as err:
                await reader.get(URL)
            assert err.value.rate_limited and err.value.retry_after == 30
    asyncio.run(run())
    assert len(requested) == 2


def test_public_rotation_eventually_covers_candidates_beyond_first_page():
    from hunter.sources.public import select_batch

    urls = ["/one", "/two", "/three", "/four", "/five"]
    first, cursor = select_batch(urls, 0, 3)
    second, cursor = select_batch(urls, cursor, 3)
    assert first == ["/one", "/two", "/three"]
    assert second == ["/four", "/five", "/one"]
    assert cursor == 1
    assert select_batch([], 8, 3) == ([], 0)


def test_old_public_stock_is_not_used_for_immediate_availability():
    row = product_entry(fiche(country="FR"), URL, ROW, None, cache_age=7200)
    assert row.stock == "unknown"
    assert row.price == 60000 and row.extra["public_cache_age"] == 7200


@pytest.mark.parametrize("layout", ["ldlc", "materielnet"])
def test_fresh_catalog_price_survives_old_product_cache(layout):
    domain = "www.ldlc.com" if layout == "ldlc" else "www.materiel.net"
    host = f"https://{domain}"
    product = "/fiche/PB00742030.html" if layout == "ldlc" else "/produit/202605200069.html"
    next_product = "/fiche/PB00742031.html" if layout == "ldlc" else "/produit/202605200070.html"
    third_product = "/fiche/PB00742032.html" if layout == "ldlc" else "/produit/202605200071.html"
    seller = "LDLC" if layout == "ldlc" else "Materiel.net"
    source = ROW.model_copy(update={"id": layout, "public_layout": layout,
                                    "catalog_url": host + "/catalog-test", "product_limit": 1, "interval": 1800})
    if layout == "ldlc":
        catalog = f'''
        <li class="pdt-item" data-offer-id="AR01"><h3><a href="{product}">DDR5 32 Go 2x16 Go</a></h3>
        <button class="add-to-cart" data-offer-id="AR01" data-is-marketplace="0"></button></li>
        <li class="pdt-item" data-offer-id="AR02"><h3><a href="{next_product}">DDR5 32 Go 2x16 Go</a></h3></li>
        <li class="pdt-item"><h3><a href="{third_product}">DDR5 32 Go 2x16 Go</a></h3></li>
        <script>
        var pdtElements = document.querySelectorAll('[id*="pdt"][data-offer-id="AR01"]');
        pdtElements.forEach((card) => {{ card.querySelector('.price').outerHTML = '<div>519€<sup>95</sup></div>'; }});
        var pdtElements = document.querySelectorAll('[id*="pdt"][data-offer-id="AR02"]');
        pdtElements.forEach((card) => {{ card.querySelector('.price').outerHTML = '<div>1&nbsp;200€<sup>30</sup></div>'; }});
        </script>'''
    else:
        catalog = f'''
        <div class="c-product-block" data-is-marketplace="0">
        <a class="c-product__link" href="{product}"><span class="c-product__title">DDR5 32 Go 2x16 Go</span></a>
        <span class="o-product__price">519€<sup>95</sup></span></div>
        <div class="c-product-block" data-is-marketplace="1">
        <a class="c-product__link" href="{next_product}"><span class="c-product__title">DDR5 32 Go 2x16 Go</span></a>
        <span class="o-product__price">449€<sup>95</sup></span></div>
        <a class="c-product__link" href="{third_product}"><span class="c-product__title">DDR5 32 Go 2x16 Go</span></a>'''

    async def run(catalog_age, cursor=0, product_limit=1):
        async def route(req):
            if req.url.path == "/robots.txt":
                return httpx.Response(200, text="User-agent: *\nAllow: /\n")
            if req.url.path == "/catalog-test":
                return httpx.Response(200, text=catalog, headers={"Content-Type": "text/html", "Age": str(catalog_age)})
            body = fiche(seller=seller, country="FR").replace(URL.encode(), str(req.url).encode())
            return httpx.Response(200, content=body, headers={"Content-Type": "text/html", "Age": "190000"})

        async with httpx.AsyncClient(transport=httpx.MockTransport(route)) as client:
            return await download_public(client, source.model_copy(update={"product_limit": product_limit}), cursor)

    batch = asyncio.run(run(2700))
    assert len(batch.entries) == 1
    entry, = batch.entries
    assert entry.price == 51995 and entry.stock == "unknown"
    assert entry.shipping is None and entry.total is None
    with pytest.raises(PublicBatchUnavailable) as stale_catalog:
        asyncio.run(run(7200))
    assert stale_catalog.value.next_cursor == 1
    with pytest.raises(PublicBatchUnavailable):
        asyncio.run(run(2700, cursor=1))

    batch = asyncio.run(run(2700, cursor=1, product_limit=2))
    assert batch.entries == [entry]
    assert batch.inspected == 2 and batch.next_cursor == 2


def test_caseking_uses_retailer_id_and_keeps_german_price_separate():
    url = "https://www.caseking.de/gskill-ddr5-test/MEGS-273.html"
    source = ROW.model_copy(update={
        "id": "caseking", "name": "Caseking", "public_layout": "caseking", "catalog_url": url,
        "vat_fr_included": False,
    })
    html = (
        '<script type="application/ld+json">' + json.dumps({
            "@type": "Product", "name": "Test DDR5-6000 32 GB Dual-Kit", "brand": {"name": "G.Skill"},
            "description": "DDR5 32 GB Dual-Kit (2x 16 GB)",
            "offers": {"@type": "Offer", "url": url, "price": "600.00", "priceCurrency": "EUR",
                       "availability": "InStock"}
        }) + '</script><table><tr><td>Speicherbauform</td><td>DIMM</td></tr></table>'
    ).encode()
    row = product_entry(html, url, source, 1299)
    assert row.external_id == "MEGS-273.html" and row.price == 60000
    assert row.shipping == 1299 and row.total is None and row.extra["price_country"] == "DE"


def test_public_buy_box_replacement_preserves_other_rotation_entries(tmp_path):
    from dataclasses import replace
    from sqlalchemy import select
    from hunter.collect import ingest
    from hunter.db import Listing, open_database
    from hunter.sources.feeds import Batch

    engine, session = open_database(tmp_path)
    entry = product_entry(fiche(country="FR"), URL, ROW, None)
    other = replace(entry, external_id="another-reference")
    try:
        with session.begin() as db:
            ingest(db, ROW, Batch([entry, other], None, None), 10, 1)
            ingest(db, ROW, Batch([replace(entry, seller="Vendeur tiers")], None, None), 20, 1)
            rows = {item.seller: item for item in db.scalars(select(Listing).where(Listing.external_id == entry.external_id))}
            assert rows[None].missing is True and rows["Vendeur tiers"].missing is False
            untouched = db.scalar(select(Listing).where(Listing.external_id == other.external_id))
            assert untouched.missing is False
    finally:
        engine.dispose()
