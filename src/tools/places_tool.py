"""Places / attractions discovery tool."""
from typing import Optional

from langchain_core.tools import tool

from src.tools.common import error, success
from src.utils.data_loader import (DataLoadError, get_supported_cities,
                                   load_places, normalize_city)


@tool
def places_discovery_tool(
    city: str,
    place_type: Optional[str] = None,
    min_rating: float = 0,
    top_n: int = 5,
) -> dict:
    """Find top-rated attractions in a city, best rating first.

    Use this to fill the day-wise itinerary. Place types in the data:
    beach, fort, lake, market, monument, museum, park, temple.

    Args:
        city: City to explore, e.g. "Goa".
        place_type: Optional type filter, e.g. "beach". Omit for all types.
        min_rating: Minimum rating (0-5). Default 0 means any.
        top_n: How many places to return (1-15). Default 5.
    """
    try:
        city_name = normalize_city(city)
        if not city_name:
            return error("A city is required.")
        top_n = max(1, min(int(top_n), 15))

        city_places = [p for p in load_places() if p["city"] == city_name]
        if not city_places:
            return error(f"No places found in '{city_name}'. "
                         f"Supported cities: {', '.join(get_supported_cities())}.")

        available_types = sorted({p["type"] for p in city_places})
        results = city_places
        if place_type:
            wanted = place_type.strip().lower()
            results = [p for p in results if p["type"] == wanted]
            if not results:
                return error(f"No '{wanted}' places in {city_name}. "
                             f"Available types: {', '.join(available_types)}.")
        results = [p for p in results if p["rating"] >= min_rating]
        if not results:
            return error(f"No places in {city_name} with rating >= {min_rating}.")

        results.sort(key=lambda p: (-p["rating"], p["name"]))
        return success(
            {"places": results[:top_n], "total_matches": len(results),
             "available_types": available_types},
            f"Returning top {min(top_n, len(results))} of {len(results)} "
            f"place(s) in {city_name}.",
        )
    except DataLoadError as exc:
        return error(str(exc))
    except Exception as exc:
        return error(f"Unexpected error in places search: {exc}")
