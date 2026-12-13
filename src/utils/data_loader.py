"""Load and clean the flights, hotels and places JSON datasets.

Cleaning steps: normalise city names, convert prices to numbers, fill or drop
missing values, remove duplicates, and compute flight durations.
Results are cached so the files are read only once per run.
"""
import json
import logging
import re
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).resolve().parents[2] / "data"

# Alternative / old city names -> the name used in our datasets.
CITY_ALIASES = {
    "bombay": "Mumbai",
    "bengaluru": "Bangalore",
    "bangaluru": "Bangalore",
    "calcutta": "Kolkata",
    "madras": "Chennai",
    "new delhi": "Delhi",
    "panaji": "Goa",
    "panjim": "Goa",
    "north goa": "Goa",
    "south goa": "Goa",
}


class DataLoadError(Exception):
    """Raised when a dataset file is missing, unreadable or malformed."""


def normalize_city(name: Any) -> str:
    """Return a clean, title-cased city name with aliases resolved.

    Example: ' bombay ' -> 'Mumbai'.
    """
    if name is None:
        return ""
    cleaned = re.sub(r"\s+", " ", str(name)).strip().title()
    return CITY_ALIASES.get(cleaned.lower(), cleaned)


def parse_price(value: Any) -> Optional[float]:
    """Convert a price such as 4800, '₹4,800' or 'Rs. 4800' to a number.

    Returns None when the value is missing, invalid or not positive.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        price = float(value)
    else:
        match = re.search(r"\d[\d,]*(?:\.\d+)?", str(value))
        if not match:
            return None
        price = float(match.group().replace(",", ""))
    if price <= 0:
        return None
    return int(price) if price.is_integer() else price


def _read_json(filename: str) -> List[Dict[str, Any]]:
    """Read a JSON list from the data folder, raising DataLoadError on failure."""
    path = DATA_DIR / filename
    try:
        with open(path, "r", encoding="utf-8") as file:
            records = json.load(file)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Data file is not valid JSON: {path}") from exc
    except OSError as exc:
        raise DataLoadError(f"Could not read {path}: {exc}") from exc
    if not isinstance(records, list):
        raise DataLoadError(f"{filename} must contain a JSON list of records")
    return records


def _parse_datetime(value: Any) -> Optional[datetime]:
    """Parse an ISO datetime string; return None if invalid."""
    try:
        return datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


@lru_cache(maxsize=1)
def _load_flights() -> Tuple[Dict[str, Any], ...]:
    flights, seen_ids, skipped = [], set(), 0
    for raw in _read_json("flights.json"):
        source = normalize_city(raw.get("from") or raw.get("source"))
        destination = normalize_city(raw.get("to") or raw.get("destination"))
        price = parse_price(raw.get("price"))
        departure = _parse_datetime(raw.get("departure_time"))
        arrival = _parse_datetime(raw.get("arrival_time"))
        flight_id = raw.get("flight_id")

        valid = all([source, destination, price, departure, arrival])
        if not valid or flight_id in seen_ids or source == destination:
            skipped += 1
            continue
        minutes = (arrival - departure).total_seconds() / 60
        if minutes <= 0:
            skipped += 1
            continue
        seen_ids.add(flight_id)
        flights.append({
            "flight_id": flight_id,
            "airline": str(raw.get("airline", "Unknown")).strip(),
            "source": source,
            "destination": destination,
            "departure_time": departure.isoformat(),
            "arrival_time": arrival.isoformat(),
            "duration_minutes": int(minutes),
            "duration_hours": round(minutes / 60, 1),
            "price": price,
        })
    if skipped:
        logger.warning("Skipped %d invalid flight records", skipped)
    return tuple(flights)


@lru_cache(maxsize=1)
def _load_hotels() -> Tuple[Dict[str, Any], ...]:
    hotels, seen_ids, skipped = [], set(), 0
    for raw in _read_json("hotels.json"):
        city = normalize_city(raw.get("city"))
        price = parse_price(raw.get("price_per_night"))
        hotel_id = raw.get("hotel_id")
        if not city or not price or hotel_id in seen_ids:
            skipped += 1
            continue
        try:
            stars = float(raw.get("stars") or 0)  # missing rating -> 0
        except (TypeError, ValueError):
            stars = 0.0
        seen_ids.add(hotel_id)
        hotels.append({
            "hotel_id": hotel_id,
            "name": str(raw.get("name", "Unknown")).strip(),
            "city": city,
            "stars": int(stars) if stars.is_integer() else stars,
            "price_per_night": price,
            "amenities": [str(a).strip().lower()
                          for a in (raw.get("amenities") or [])],
        })
    if skipped:
        logger.warning("Skipped %d invalid hotel records", skipped)
    return tuple(hotels)


@lru_cache(maxsize=1)
def _load_places() -> Tuple[Dict[str, Any], ...]:
    places, seen_ids, skipped = [], set(), 0
    for raw in _read_json("places.json"):
        city = normalize_city(raw.get("city"))
        name = str(raw.get("name") or "").strip()
        place_id = raw.get("place_id")
        if not city or not name or place_id in seen_ids:
            skipped += 1
            continue
        try:
            rating = float(raw.get("rating") or 0)  # missing rating -> 0
        except (TypeError, ValueError):
            rating = 0.0
        seen_ids.add(place_id)
        places.append({
            "place_id": place_id,
            "name": name,
            "city": city,
            "type": str(raw.get("type", "other")).strip().lower(),
            "rating": rating,
        })
    if skipped:
        logger.warning("Skipped %d invalid place records", skipped)
    return tuple(places)


def load_flights() -> List[Dict[str, Any]]:
    """Return cleaned flights (keys: source, destination, price, duration...)."""
    return list(_load_flights())


def load_hotels() -> List[Dict[str, Any]]:
    """Return cleaned hotels (keys: city, stars, price_per_night, amenities...)."""
    return list(_load_hotels())


def load_places() -> List[Dict[str, Any]]:
    """Return cleaned places (keys: city, type, rating...)."""
    return list(_load_places())


def get_supported_cities() -> List[str]:
    """Return a sorted list of every city that appears in the datasets."""
    cities = {f["source"] for f in _load_flights()}
    cities |= {f["destination"] for f in _load_flights()}
    cities |= {h["city"] for h in _load_hotels()}
    cities |= {p["city"] for p in _load_places()}
    return sorted(cities)


def clear_cache() -> None:
    """Clear cached datasets (used by tests)."""
    _load_flights.cache_clear()
    _load_hotels.cache_clear()
    _load_places.cache_clear()


def export_cleaned_data(output_dir: Optional[Path] = None) -> Path:
    """Write the cleaned datasets to data/cleaned/ and return that folder."""
    output_dir = Path(output_dir) if output_dir else DATA_DIR / "cleaned"
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, records in (("flights", load_flights()),
                          ("hotels", load_hotels()),
                          ("places", load_places())):
        with open(output_dir / f"{name}.json", "w", encoding="utf-8") as file:
            json.dump(records, file, indent=2, ensure_ascii=False)
    return output_dir


if __name__ == "__main__":
    print("Cleaned data written to:", export_cleaned_data())
    print("Cities:", get_supported_cities())
