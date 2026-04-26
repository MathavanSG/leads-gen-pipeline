import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

load_dotenv()

DEFAULT_CATEGORIES = [
    "restaurant",
    "cafe",
    "hairdresser",
    "beauty",
    "shop",
    "gym",
    "spa",
    "construction",
    "real_estate",
    "hotel",
    "clinic",
    "automobile",
    "education",
    "laundry",
    "events",
    "travel",
    "photography",
    "home_service",
]


@dataclass
class Settings:
    lat: float
    lon: float
    country_code: str
    city_display: str
    radius_km: float = 5.0
    categories: list[str] = field(default_factory=lambda: list(DEFAULT_CATEGORIES))
    output_path: str = "leads.xlsx"
    db_path: str = "data/leads.db"
    verbose: bool = False
    resume: bool = False
    yelp_api_key: str | None = field(default_factory=lambda: os.getenv("YELP_API_KEY"))

    @property
    def radius_m(self) -> int:
        return int(self.radius_km * 1000)
