import argparse
import logging
import sys
import uuid
from datetime import datetime, timezone

from config.settings import Settings, DEFAULT_CATEGORIES
from pipeline.deduplicator import upsert
from pipeline.exporter import export_to_xlsx
from sources.osm_source import OSMSource
from storage.db import Database


def _geocode(city: str) -> tuple[float, float, str]:
    from geopy.geocoders import Nominatim
    from geopy.exc import GeocoderServiceError

    geolocator = Nominatim(user_agent="leads_gen_pipeline/1.0", timeout=15)
    try:
        location = geolocator.geocode(city, addressdetails=True, language="en")
    except GeocoderServiceError as exc:
        print(f"Geocoding error: {exc}")
        sys.exit(1)

    if location is None:
        print(f"Could not geocode '{city}'. Try a more specific name e.g. 'Chennai, India'")
        sys.exit(1)

    country_code = location.raw.get("address", {}).get("country_code", "").upper()
    return location.latitude, location.longitude, country_code


def _build_settings(args: argparse.Namespace) -> Settings:
    if args.city:
        lat, lon, country_code = _geocode(args.city)
        city_display = args.city
        print(f"  Location : {city_display}")
        print(f"  Coords   : lat={lat:.4f}, lon={lon:.4f}")
        print(f"  Country  : {country_code}")
    else:
        lat, lon, country_code = args.lat, args.lon, ""
        city_display = f"{lat},{lon}"

    categories = (
        [c.strip() for c in args.categories.split(",")]
        if args.categories
        else list(DEFAULT_CATEGORIES)
    )

    return Settings(
        lat=lat,
        lon=lon,
        country_code=country_code,
        city_display=city_display,
        radius_km=args.radius,
        categories=categories,
        output_path=args.output,
        db_path=args.db,
        verbose=args.verbose,
        resume=args.resume,
    )


def _setup_logging(verbose: bool):
    logging.basicConfig(
        format="%(asctime)s  %(levelname)-8s  %(name)s: %(message)s",
        datefmt="%H:%M:%S",
        level=logging.DEBUG if verbose else logging.INFO,
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


def _run_fetch(settings: Settings, db: Database) -> int:
    run_id = str(uuid.uuid4())[:8]
    started_at = datetime.now(timezone.utc).isoformat()
    db.log_run_start(run_id, settings.city_display, settings.radius_km,
                     settings.categories, started_at)

    sources = [OSMSource()]

    total_new = 0
    for source in sources:
        print(f"\n[{source.name.upper()}] Fetching...")
        source_new = 0
        try:
            for lead in source.fetch(settings):
                if upsert(db, lead):
                    source_new += 1
                    total_new += 1
        except Exception as exc:
            logging.getLogger(__name__).error("%s fetch error: %s", source.name, exc)
        print(f"[{source.name.upper()}] {source_new} new leads added")

    db.log_run_finish(run_id, datetime.now(timezone.utc).isoformat(), total_new)
    return total_new


def main():
    parser = argparse.ArgumentParser(
        description="Leads gen pipeline - fetch nearby businesses and export to XLSX",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
examples:
  python main.py --city "Chennai, India" --radius 5 --output leads.xlsx
  python main.py --city "Austin, TX" --categories "restaurant,cafe"
  python main.py --lat 13.08 --lon 80.27 --radius 3 --output leads.xlsx
  python main.py --city "Chennai, India" --resume --output leads_v2.xlsx
        """,
    )

    loc = parser.add_mutually_exclusive_group(required=True)
    loc.add_argument("--city", metavar="CITY", help='City name e.g. "Chennai, India"')
    loc.add_argument("--lat", type=float, metavar="LAT", help="Latitude (requires --lon)")

    parser.add_argument("--lon", type=float, metavar="LON", help="Longitude (use with --lat)")
    parser.add_argument("--radius", type=float, default=5.0, metavar="KM",
                        help="Search radius in km (default: 5)")
    parser.add_argument("--categories", metavar="LIST",
                        help=f"Comma-separated: {','.join(DEFAULT_CATEGORIES)}")
    parser.add_argument("--output", default="leads.xlsx", metavar="FILE",
                        help="Output XLSX path (default: leads.xlsx)")
    parser.add_argument("--db", default="data/leads.db", metavar="FILE",
                        help="SQLite DB path (default: data/leads.db)")
    parser.add_argument("--resume", action="store_true",
                        help="Skip fetching - re-export existing DB data")
    parser.add_argument("--verbose", action="store_true", help="Enable debug logging")

    args = parser.parse_args()

    if args.lat is not None and args.lon is None:
        parser.error("--lat requires --lon")

    _setup_logging(args.verbose)

    print("\n-- Leads Generation Pipeline --")
    settings = _build_settings(args)
    print(f"  Radius   : {settings.radius_km}km")
    print(f"  Categories: {', '.join(settings.categories)}")
    print(f"  Output   : {settings.output_path}")

    db = Database(settings.db_path)

    if not settings.resume:
        total_new = _run_fetch(settings, db)
        print(f"\nNew leads fetched : {total_new}")
        print(f"Total in database : {db.count()}")
    else:
        print("\nResume mode - skipping fetch")

    print(f"\nExporting -> {settings.output_path} ...")
    city_fragment = settings.city_display.split(",")[0].strip()
    
    # Filter export by requested categories if specified
    from sources.osm_source import resolve_labels
    labels = resolve_labels(settings.categories) if settings.categories else None
    
    leads = (
        db.get_all_for_city(city_fragment, categories=labels)
        if not settings.resume
        else db.get_all()
    )
    export_to_xlsx(leads, settings.output_path)
    print(f"Done - {len(leads)} leads exported to {settings.output_path}\n")


if __name__ == "__main__":
    main()