# Retailer coverage

DDR5 Deal Hunter checks eleven retailers through public product pages. Sources have their own collection interval and status in **Administration**. Offers must prove that the product is a desktop DDR5 kit with two 16 GB modules. The bot reads prices in euros and targets delivery to mainland France.

## Public collection

| Retailer | Evidence used for collection and comparison |
| --- | --- |
| Alternate France | Public product pages. When a product page omits shipping, the bot can estimate it from the standard parcel tariff. [Catalogue](https://www.alternate.fr/Subtabber-WAVE/M%C3%A9moire-vive/DDR5-RAM) · [Shipping](https://www.alternate.fr/AIDE/Options-de-commande) |
| Caseking | Public German prices. Final French VAT must be confirmed at checkout. These prices remain outside delivered-France rankings. [Catalogue](https://www.caseking.de/pc-komponenten/arbeitsspeicher/ddr5) · [Shipping](https://www.caseking.de/cp/versandkosten/cp_000014.html) |
| Cybertek | The shipping quote is used when the product page specifies France. [Catalogue](https://www.cybertek.fr/memoire-pc-2/ddr5) |
| Fnac | The primary offer, seller and available standard shipping quote come from the public product page. [Catalogue](https://www.fnac.com/informatique/ram-ddr5-32gb/q) |
| Grosbill | The shipping quote is used when the product page specifies France. [Catalogue](https://www.grosbill.com/memoire-pc-2/ddr5) |
| Instinct Gaming | Shipping for France comes from the product page's delivery data. [Catalogue](https://www.instinctgaming.gg/memoire-pc) |
| LDLC | Recent category data can confirm a direct price. The product page's cache age and unconfirmed stock are shown in the catalogue. [Catalogue](https://www.ldlc.com/informatique/pieces-informatique/memoire-pc/c4703/%2Bfv133-20073.html) |
| Materiel.net | Recent category data can confirm a direct price. Stock from an older product page remains unconfirmed. [Catalogue](https://www.materiel.net/memoire/l442/%2Bfv133-20073/) |
| Microconcept | The shipping quote is used when the product page provides a rate for France. [Catalogue](https://microconcept.com/portables/pieces/memoire.html) |
| Rue du Commerce | The product page reports the primary offer and seller. Shipping varies by seller. [Catalogue](https://www.rueducommerce.fr/r/70161/ram-pc/%2Bfv133-20073/) |
| Top Achat | Public desktop DDR5 category. Shipping depends on the checkout options. [Catalogue](https://www.topachat.com/pages/produits_cat_est_micro_puis_rubrique_est_wme_ddr5.html) |

The bot checks the first category pages and visits up to sixteen product pages per retailer per cycle. It rotates to additional products on subsequent cycles. Prices from successful checks remain current for about two collection intervals. Requests are spaced by at least two seconds per site or the stricter `robots.txt` delay. The bot respects refusals and `Retry-After`.

A product-page cache older than an hour cannot confirm stock. LDLC and Materiel.net direct prices may use a category page up to one hour old when the product page confirms the kit's identity. Shipping from an older product page is discarded in that case. Product pages cached for more than 36 hours require a recent category price. Checkout establishes the final total.

## Other sources

| Source | Current access |
| --- | --- |
| Amazon France, Germany, Spain and Italy | Automated price history and alerts require compatible permissions and data terms. [Creators API marketplaces](https://affiliate-program.amazon.com/creatorsapi/docs/en-us/locale-reference) · [Amazon partner terms](https://partenaires.amazon.fr/help/operating/policies) |
| Cdiscount | Public requests returned a bot check. Octopia provides a seller interface. [Marketplace API](https://marketplace.cdiscount.com/api/) |
| idealo | The public terms limit automated access. idealo provides product alerts for manual use. [Terms](https://www.idealo.fr/legal/mentions-legales-conditions-generales) · [Alert guide](https://www.idealo.fr/mag/e-commerce/creer-alerte-prix-acheter-prix-ideal) |
| PCPartPicker France | Automated requests received HTTP 403. The administration page links to the catalogue for manual comparison. [Robots rules](https://fr.pcpartpicker.com/robots.txt) · [Memory listings](https://fr.pcpartpicker.com/products/memory/) |
| PcComponentes France | A public product request returned HTTP 403. Its Awin catalogue requires partner access. [Affiliate programme](https://help.pccomponentes.fr/hc/fr/articles/21239066648221-FAQ-Programme-d-affiliation) |
| Proshop | The German shop lists delivery within Germany. [Customer service](https://www.proshop.de/customer-service-center.htm) |
| Memory PC | The public listings examined focused on configured PCs. [FAQ](https://www.memorypc.fr/foire-aux-questions) |
| Dealabs | The public robots rules exclude its search paths. [Robots rules](https://www.dealabs.com/robots.txt) |
| Geizhals | Retailers quote shipping to France individually and the robots rules exclude retailer redirect paths. [Shipping information](https://geizhals.de/?deals=1) · [Robots rules](https://geizhals.de/robots.txt) |

## Configure a compatible merchant feed

The optional CSV, Awin and Google Shopping XML adapters support feeds whose data terms allow price history and alerts. Put `FEED_<ID>_URL` in a private `.env` and set `FEED_<ID>_TOKEN` when the endpoint uses bearer authentication. The URL must use HTTPS. Use the `HUNTER_SOURCES` environment variable to load your own `sources.toml` from a path outside the installation directory.

The canonical CSV accepts UTF-8, optional gzip compression, and comma, semicolon, tab or pipe delimiters. Its minimum columns are `id`, `title`, `price` and `url`. The title and specifications must prove DDR5, a desktop DIMM format and the exact module count and capacity.

| CSV fields | Meaning |
| --- | --- |
| `id,title,url,price,image,brand,category` | Stable offer ID, name, HTTPS links, item price, brand and category. |
| `generation,form,capacity,modules,per_module` | DDR5, DIMM or CUDIMM, total capacity in GB, module count and GB per module. |
| `mpn,gtin` | Manufacturer reference and checked GTIN. |
| `speed,cl,expo,xmp,rgb,color,height,voltage` | Transfer rate, CAS latency, feature flags, colour, height and voltage. |
| `currency,destination_fr,vat_fr_included,shipping_fr` | EUR, verified mainland France delivery, French VAT and French shipping. Zero means verified free delivery. |
| `condition,stock,seller,seller_score,warranty` | New, refurbished or used condition, stock, seller, evidence-based score from 0 to 100 and warranty in months. |
| `reference,coupon,flash,promo_end` | Reference price, coupon, flash sale and ISO 8601 expiry with time zone. |

An immediate-stock claim requires an explicit stock field and a source configured as `stock_authoritative`. A dated feed can set `date_field` and `max_feed_age_hours`. Set `direct_sales = true` for the retailer's own sales. For a marketplace, identify each seller and supply a reliable `seller_score` or a verified `seller_scores` configuration. The default comparison threshold is 80. The Google adapter reads RSS or Atom XML and can parse explicitly national `FR` shipping zones and dated promotions.

```toml
[[source]]
id = "example_shop"
name = "Example Shop"
adapter = "csv"
interval = 1800
destination_fr = true
vat_fr_included = true
direct_sales = true
stock_authoritative = true
currency = "EUR"
full_feed = true
date_field = "updated_at"
max_feed_age_hours = 48

[source.columns]
id = "catalog_id"
title = "product_name"
url = "product_https"
price = "price_with_french_vat"
shipping_fr = "mainland_france_shipping"
form = "memory_form"
mpn = "maker_reference"
gtin = "ean13"
```
