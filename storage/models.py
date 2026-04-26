from dataclasses import dataclass


@dataclass
class Lead:
    id: str
    source: str
    name: str
    category: str
    address: str
    city: str
    country: str
    phone: str | None
    email: str | None
    raw_website: str | None
    lat: float | None
    lon: float | None
    fetched_at: str
