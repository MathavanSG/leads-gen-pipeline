import hashlib

from storage.db import Database
from storage.models import Lead


def make_fingerprint(name: str, address: str) -> str:
    key = f"{name.lower().strip()}|{address.lower().strip()}"
    return hashlib.sha256(key.encode()).hexdigest()


def upsert(db: Database, lead: Lead) -> bool:
    """Insert lead or merge fields into existing record. Returns True if new."""
    if db.exists(lead.id):
        db.merge(lead.id, lead.phone, lead.email, lead.raw_website, lead.lat, lead.lon)
        return False
    db.insert(lead)
    return True
