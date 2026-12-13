"""Flight search tool."""
from langchain_core.tools import tool

from src.tools.common import error, success
from src.utils.data_loader import (DataLoadError, get_supported_cities,
                                   load_flights, normalize_city)


@tool
def flight_search_tool(source: str, destination: str) -> dict:
    """Search flights between two Indian cities.

    Use this when the user needs flight options for a trip. Returns the
    cheapest flight, the fastest flight and up to 5 cheapest options.

    Args:
        source: Departure city, e.g. "Bangalore".
        destination: Arrival city, e.g. "Goa".
    """
    try:
        src, dest = normalize_city(source), normalize_city(destination)
        if not src or not dest:
            return error("Both source and destination cities are required.")
        if src == dest:
            return error("Source and destination must be different cities.")

        all_flights = load_flights()
        matches = [f for f in all_flights
                   if f["source"] == src and f["destination"] == dest]

        if not matches:
            reachable = sorted({f["destination"] for f in all_flights
                                if f["source"] == src})
            if reachable:
                hint = f"Flights from {src} go to: {', '.join(reachable)}."
            elif src not in get_supported_cities():
                hint = f"'{src}' is unknown. Supported: {', '.join(get_supported_cities())}."
            else:
                hint = f"No flights depart from {src}."
            return error(f"No flights found from {src} to {dest}. {hint}")

        cheapest = min(matches, key=lambda f: (f["price"], f["duration_minutes"]))
        fastest = min(matches, key=lambda f: (f["duration_minutes"], f["price"]))
        options = sorted(matches, key=lambda f: f["price"])[:5]
        return success(
            {"cheapest": cheapest, "fastest": fastest,
             "options": options, "total_found": len(matches)},
            f"Found {len(matches)} flight(s) from {src} to {dest}.",
        )
    except DataLoadError as exc:
        return error(str(exc))
    except Exception as exc:  # last-resort guard so the agent never crashes
        return error(f"Unexpected error in flight search: {exc}")
