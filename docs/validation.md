# Validation

## Run the tests

```sh
python -m pip install -r requirements-dev.txt
python -m pytest
npm --prefix web ci
npm --prefix web run build
python tests/smoke_install.py
```

The unit and integration suite covers exact kit selection, retailer parsing, `robots.txt` and HTTP retry handling, mainland France shipping, identity and price history, alert deduplication, notification retries, profiles, favourites, SQLite backups, and authentication. The installer smoke test uses a temporary installation and a test catalogue configuration. It starts the installed launcher, loads the built dashboard, checks the catalogue and administration APIs without a session cookie, and verifies that another hostname and an unsigned settings request are rejected. CI checks the regular installer on Windows, Ubuntu, Alpine and Arch Linux. The Nix job installs the package into a profile, checks the menu file and runs the same smoke test against the Nix launcher.

## Collection and price checks

The eleven active adapters were checked against public retailer pages. Each cycle inspects a limited batch, and later cycles resume the rotation. The exact France destination, new condition and stock must be verified for the Web Offers panel. A retailer can qualify for catalogue monitoring while some of its offers have no confirmed French delivered total. [Coverage by retailer](sources.md)

- Prices are stored as integer euro cents. Total delivered price is the kit price plus shipping. The dashboard marks totals derived from a public shipping tariff as estimated.
- Price-history windows are 7, 30, 90, 180 and 365 days. Each daily observation compares like-for-like references and condition. The 30-day median for savings excludes the current day.
- CAS latency is `CL × 2000 / MT/s`. The score combines price comparisons, technical characteristics, stock, seller reliability and shipping. Live stock and a delivered total qualify an offer for price alerts.
- SQLite runs in WAL mode. Collection groups products by verified GTIN or brand and maker reference, with a retailer identifier as fallback. Conflicting identities are logged and excluded.
- Alerts are deduplicated by profile, reference and condition. New seller lows, further price drops, restocks and dated promotions can trigger another alert. A crash immediately after SMTP acceptance can produce a repeated delivery with the same message identifier.

## Notification and deployment checks

The Linux local setup was verified with the dashboard's notification test. SMTP transport is covered with test fixtures. Use **Tester l’e-mail** after configuring a mailbox to check actual delivery. Windows desktop notifications require an interactive Windows session with notifications enabled.
