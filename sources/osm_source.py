import logging
import time
from datetime import datetime, timezone
from typing import Iterator

import overpy

from config.settings import Settings
from pipeline.deduplicator import make_fingerprint
from sources.base_source import BaseSource
from storage.models import Lead

logger = logging.getLogger(__name__)

_ENDPOINTS = [
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass-api.de/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
    "https://overpass.openstreetmap.ru/api/interpreter",
]

# Maps CLI category key -> list of (overpass tag filter, display label)
_CATEGORY_MAP: dict[str, list[tuple[str, str]]] = {
    "restaurant": [
        ('"amenity"~"restaurant|cafe|fast_food|bar|pub|food_court|ice_cream|juice_bar"', "Food & Beverage"),
    ],
    "cafe": [
        ('"amenity"~"cafe|coffee_shop"', "Cafe"),
    ],
    "hairdresser": [
        ('"shop"~"hairdresser|barber"', "Hairdresser / Barber"),
        ('"amenity"="beauty_salon"', "Beauty Salon"),
    ],
    "beauty": [
        ('"shop"~"beauty|cosmetics|massage|nails|tattoo|tanning"', "Beauty"),
    ],
    "shop": [
        ('"shop"~"clothes|gift|books|stationery|electronics|jewellery|bakery|florist|optician|toys|sports|hardware"', "Retail"),
    ],
    "home_service": [
        ('"craft"~"electrician|plumber|carpenter|painter|cleaning|hvac|locksmith|roofer"', "Home Services"),
    ],
    "gym": [
        ('"leisure"~"fitness_centre|gym"', "Gym / Fitness"),
        ('"amenity"="gym"', "Gym"),
    ],
    "spa": [
        ('"leisure"~"spa|sauna|solarium"', "Spa / Wellness"),
        ('"shop"~"massage|spa"', "Massage / Spa"),
    ],
    "construction": [
        ('"craft"~"construction|builder|mason|tiler|floorer|plasterer|bricklayer|roofer|glazier"', "Construction"),
        ('"office"="construction_company"', "Construction Company"),
    ],
    "real_estate": [
        ('"shop"="estate_agent"', "Real Estate"),
        ('"office"~"estate_agent|property_management"', "Real Estate Office"),
    ],
    "hotel": [
        ('"tourism"~"hotel|guest_house|hostel|motel|apartment"', "Hotel / Accommodation"),
    ],
    "clinic": [
        ('"amenity"~"clinic|doctor|dentist|pharmacy|veterinary|optometrist|physiotherapist"', "Medical / Clinic"),
    ],
    "automobile": [
        ('"shop"~"car|car_repair|tyres|motorcycle|bicycle|car_parts|vehicle_inspection"', "Automobile"),
    ],
    "education": [
        ('"amenity"~"driving_school|language_school|music_school|dance_school|tutoring"', "Education / Training"),
        ('"shop"~"music|art|dance"', "Classes / Studio"),
    ],
    "laundry": [
        ('"shop"~"laundry|dry_cleaning"', "Laundry"),
    ],
    "events": [
        ('"amenity"~"events_venue|wedding_hall|banquet_hall|community_centre|conference_centre"', "Events / Venue"),
    ],
    "travel": [
        ('"shop"="travel_agency"', "Travel Agency"),
    ],
    "photography": [
        ('"shop"="photography"', "Photography"),
    ],
    "interior_design": [
        ('"office"="interior_design"', "Interior Design"),
        ('"design"="interior"', "Interior Design"),
    ],
    "interior_designers": [
        ('"office"="interior_design"', "Interior Design"),
        ('"design"="interior"', "Interior Design"),
    ],
    "Interior Designers": [
        ('"office"="interior_design"', "Interior Design"),
        ('"design"="interior"', "Interior Design"),
    ],
}

_QUERY_TEMPLATE = """
[out:json][timeout:180];
(
  node[{tag_filter}](around:{radius},{lat},{lon});
  way[{tag_filter}](around:{radius},{lat},{lon});
);
out center;
"""


class OSMSource(BaseSource):
    name = "osm"

    def __init__(self):
        self._ep_idx = 0
        self._api = overpy.Overpass(url=_ENDPOINTS[0])

    def fetch(self, settings: Settings) -> Iterator[Lead]:
        for i, cat_key in enumerate(settings.categories):
            # Be a good citizen: small delay between categories
            if i > 0:
                time.sleep(3)

            entries = _CATEGORY_MAP.get(cat_key)
            if not entries:
                logger.warning("Unknown OSM category '%s', skipping", cat_key)
                continue
            for tag_filter, label in entries:
                yield from self._fetch_one(settings, tag_filter, label)

    def _fetch_one(self, settings: Settings, tag_filter: str, label: str) -> Iterator[Lead]:
        query = _QUERY_TEMPLATE.format(
            tag_filter=tag_filter,
            radius=settings.radius_m,
            lat=settings.lat,
            lon=settings.lon,
        )
        logger.info("OSM: querying '%s' within %.1fkm", label, settings.radius_km)

        result = self._run_query(query)
        if result is None:
            return

        items = list(result.nodes) + [w for w in result.ways if w.center_lat]
        logger.info("OSM: %d results for '%s'", len(items), label)

        for item in items:
            tags = item.tags
            name = tags.get("name", "").strip()
            if not name:
                continue

            lat = float(item.lat if hasattr(item, "lat") else item.center_lat)
            lon = float(item.lon if hasattr(item, "lon") else item.center_lon)
            address = _build_address(tags)

            yield Lead(
                id=make_fingerprint(name, address),
                source="osm",
                name=name,
                category=label,
                address=address,
                city=tags.get("addr:city", settings.city_display),
                country=settings.country_code,
                phone=(
                    tags.get("phone")
                    or tags.get("contact:phone")
                    or tags.get("mobile")
                ),
                email=(
                    tags.get("email")
                    or tags.get("contact:email")
                ),
                raw_website=(
                    tags.get("website")
                    or tags.get("contact:website")
                    or tags.get("url")
                ),
                lat=lat,
                lon=lon,
                fetched_at=datetime.now(timezone.utc).isoformat(),
            )

    def _run_query(self, query: str) -> overpy.Result | None:
        for attempt in range(len(_ENDPOINTS) * 2):  # Try each endpoint twice
            try:
                return self._api.query(query)
            except (overpy.exception.OverPyException, Exception) as exc:
                # Rotate even on unexpected errors (like timeouts or 406s)
                is_406 = "406" in str(exc)
                wait_time = 30 if is_406 else 15
                
                logger.warning(
                    "OSM endpoint %s failed (%s). Rotating. Waiting %ds...",
                    _ENDPOINTS[self._ep_idx], 
                    type(exc).__name__ if not is_406 else "406 Not Acceptable",
                    wait_time
                )
                
                self._ep_idx = (self._ep_idx + 1) % len(_ENDPOINTS)
                # Re-init API with new endpoint and a custom User-Agent
                self._api = overpy.Overpass(
                    url=_ENDPOINTS[self._ep_idx],
                    headers={"User-Agent": "LeadsGenPipeline/1.0 (https://github.com/MathavanSG/leads-gen-pipeline)"}
                )
                time.sleep(wait_time)

        logger.error("All OSM endpoints failed after multiple retries")
        return None


def _build_address(tags: dict) -> str:
    parts = [
        tags.get("addr:housenumber", ""),
        tags.get("addr:street", ""),
        tags.get("addr:suburb", ""),
    ]
    return ", ".join(p for p in parts if p).strip(", ")


def resolve_labels(keys: list[str]) -> list[str]:
    labels = set()
    for key in keys:
        if entries := _CATEGORY_MAP.get(key):
            for _, label in entries:
                labels.add(label)
    return list(labels)


# Expose the full list of valid category keys for CLI help
ALL_CATEGORIES: list[str] = list(_CATEGORY_MAP.keys())