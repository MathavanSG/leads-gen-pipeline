# Leads Generation Pipeline

A free, zero-account CLI tool that finds nearby businesses and exports them to a structured Excel spreadsheet. Built to surface local businesses with no website or a weak online presence — ideal for pitching web development services.

---

## What It Does

1. Geocodes a city name to coordinates (free, via OpenStreetMap Nominatim)
2. Fetches all nearby businesses by category from OpenStreetMap (Overpass API) and a region-aware directory scraper
3. Deduplicates across sources using a SHA-256 fingerprint
4. Exports a formatted `.xlsx` file ready to use in Excel or Google Sheets

---

## Output

Each run produces a spreadsheet with these columns:

| Name | Category | Address | City | Country | Phone | Website | Source | Lat | Lon |
|------|----------|---------|------|---------|-------|---------|--------|-----|-----|

---

## Supported Regions

| Country | Directory Source |
|---------|-----------------|
| India | JustDial |
| US, UK, Australia, Canada | Yelp |
| France | PagesJaunes |
| All others | OpenStreetMap only |

---

## Setup

**Requirements:** Python 3.11+

```bash
git clone <repo-url>
cd leads_gen_pipeline

python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

pip install -r requirements.txt
```

### Optional: Yelp API key (US/UK/AU — 500 free calls/day)

```bash
cp .env.example .env
# Edit .env and add: YELP_API_KEY=your_key_here
```

Without a key, the Yelp scraper is used automatically.

---

## Usage

```bash
# By city name
python main.py --city "Chennai, India" --radius 5 --output leads.xlsx

# By coordinates
python main.py --lat 13.08 --lon 80.27 --radius 3 --output leads.xlsx

# Specific categories only
python main.py --city "Austin, TX" --categories "restaurant,cafe" --output austin.xlsx

# Re-export existing data without re-fetching
python main.py --city "Chennai, India" --resume --output leads_v2.xlsx

# Verbose logging
python main.py --city "London, UK" --radius 5 --output london.xlsx --verbose
```

### All flags

| Flag | Default | Description |
|------|---------|-------------|
| `--city` | — | City name e.g. `"Chennai, India"` |
| `--lat` / `--lon` | — | Coordinates (alternative to `--city`) |
| `--radius` | `5` | Search radius in km |
| `--categories` | all | Comma-separated list (see below) |
| `--output` | `leads.xlsx` | Output file path |
| `--db` | `data/leads.db` | SQLite database path |
| `--resume` | off | Skip fetching, re-export only |
| `--verbose` | off | Debug-level logging |

### Available categories

```
restaurant   cafe   hairdresser   beauty   shop   home_service
```

---

## Architecture

```
leads_gen_pipeline/
├── main.py                          # CLI entry point
├── config/settings.py               # Configuration dataclass
├── storage/
│   ├── models.py                    # Lead dataclass
│   └── db.py                        # SQLite (dedup + persistence)
├── sources/
│   ├── osm_source.py                # OpenStreetMap via Overpass API
│   └── local_directory_source.py    # JustDial / Yelp / PagesJaunes
├── pipeline/
│   ├── deduplicator.py              # Fingerprint-based dedup
│   └── exporter.py                  # XLSX formatter
└── utils/
    ├── rate_limiter.py              # Token-bucket rate limiting
    └── http_client.py              # Shared HTTP client with retry
```

### How deduplication works

Each lead gets a SHA-256 fingerprint of `name + address`. Re-running the pipeline on the same city is safe — existing records are updated (not duplicated) and only new businesses are inserted. The SQLite database persists across runs.

### Rate limiting

All scrapers and APIs are rate-limited to avoid bans:

| Source | Rate |
|--------|------|
| Overpass API | 1 request per category |
| JustDial | 1 req / 3.5s + jitter |
| Yelp | 1 req / 2s + jitter |
| PagesJaunes | 1 req / 3s + jitter |

---

## Dependencies

| Package | Version | Purpose |
|---------|---------|---------|
| httpx | 0.28 | HTTP client with retry logic |
| overpy | 0.7 | OpenStreetMap Overpass API |
| beautifulsoup4 | 4.14 | HTML parsing for directory scrapers |
| pandas | 3.0 | DataFrame operations |
| openpyxl | 3.1 | XLSX write with formatting |
| geopy | 2.4 | City name → coordinates |
| python-dotenv | 1.0 | Optional `.env` support |

---

## Roadmap

- [ ] Website quality scorer (detect dead, parked, or mobile-unfriendly sites)
- [ ] Lead classification: `no_website` vs `poor_website`
- [ ] Instagram handle finder via public profile search
- [ ] Email enrichment from social bios and Google search
- [ ] JustDial Playwright scraper for JavaScript-rendered pages
- [ ] Google Maps fallback for uncovered regions