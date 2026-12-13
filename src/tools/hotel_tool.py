"""Hotel recommendation tool."""
from typing import List, Optional

from langchain_core.tools import tool

from src.tools.common import error, success
from src.utils.data_loader import (DataLoadError, get_supported_cities,
                                   load_hotels, normalize_city)

MAX_RESULTS = 5


@tool
def hotel_recommendation_tool(
    city: str,
    min_rating: float = 0,
    max_price: Optional[float] = None,
    amenities: Optional[List[str]] = None,
    top_n: int = 5,
) -> dict:
    """Recommend hotels in a city, best first (highest stars, then cheapest).

    Use this to choose accommodation. Returns at most 5 hotels.

    Args:
        city: City to stay in, e.g. "Goa".
        min_rating: Minimum star rating (0-5). Default 0 means any.
        max_price: Maximum price per night in INR. Omit for no limit.
        amenities: Optional required amenities, e.g. ["pool", "wifi"].
        top_n: How many hotels to return (1-5). Default 5.
    """
    try:
        city_name = normalize_city(city)
        if not city_name:
            return error("A city is required.")
        top_n = max(1, min(int(top_n), MAX_RESULTS))

        city_hotels = [h for h in load_hotels() if h["city"] == city_name]
        if not city_hotels:
            return error(f"No hotels found in '{city_name}'. "
                         f"Supported cities: {', '.join(get_supported_cities())}.")

        results = [h for h in city_hotels if h["stars"] >= min_rating]
        if max_price is not None:
            results = [h for h in results if h["price_per_night"] <= max_price]
        for wanted in (amenities or []):
            results = [h for h in results if wanted.strip().lower() in h["amenities"]]

        if not results:
            cheapest = min(h["price_per_night"] for h in city_hotels)
            return error(
                f"No hotels in {city_name} match min_rating={min_rating}, "
                f"max_price={max_price}, amenities={amenities}. "
                f"The cheapest hotel there costs {cheapest} per night."
            )

        results.sort(key=lambda h: (-h["stars"], h["price_per_night"]))
        return success(
            {"hotels": results[:top_n], "total_matches": len(results)},
            f"Returning top {min(top_n, len(results))} of {len(results)} "
            f"matching hotel(s) in {city_name}.",
        )
    except DataLoadError as exc:
        return error(str(exc))
    except Exception as exc:
        return error(f"Unexpected error in hotel search: {exc}")
