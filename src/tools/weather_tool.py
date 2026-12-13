"""Weather tool using the free Open-Meteo API (no API key needed)."""
import logging
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Tuple

import requests
from langchain_core.tools import tool

from src.tools.common import error, success
from src.utils.data_loader import normalize_city

logger = logging.getLogger(__name__)

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_LIMIT_DAYS = 15   # Open-Meteo forecasts ~16 days ahead
MAX_TRIP_DAYS = 16
REQUEST_TIMEOUT = 10       # seconds

CITY_COORDINATES: Dict[str, Tuple[float, float]] = {
    "Delhi": (28.6139, 77.2090),
    "Mumbai": (19.0760, 72.8777),
    "Goa": (15.2993, 74.1240),
    "Bangalore": (12.9716, 77.5946),
    "Chennai": (13.0827, 80.2707),
    "Hyderabad": (17.3850, 78.4867),
    "Kolkata": (22.5726, 88.3639),
    "Jaipur": (26.9124, 75.7873),
}

# WMO weather interpretation codes -> readable text.
WEATHER_CODES = {
    0: "Sunny", 1: "Mostly sunny", 2: "Partly cloudy", 3: "Overcast",
    45: "Foggy", 48: "Foggy", 51: "Light drizzle", 53: "Drizzle",
    55: "Heavy drizzle", 61: "Light rain", 63: "Rainy", 65: "Heavy rain",
    71: "Light snow", 73: "Snow", 75: "Heavy snow", 80: "Rain showers",
    81: "Rain showers", 82: "Violent rain showers", 95: "Thunderstorm",
    96: "Thunderstorm with hail", 99: "Thunderstorm with hail",
}

_WEATHER_CACHE: Dict[tuple, Dict[str, Any]] = {}


def clear_weather_cache() -> None:
    """Empty the in-memory weather cache (used by tests)."""
    _WEATHER_CACHE.clear()


def describe_weather_code(code: Any) -> str:
    """Convert a WMO weather code to text."""
    try:
        return WEATHER_CODES.get(int(code), "Unknown")
    except (TypeError, ValueError):
        return "Unknown"


def _fetch_daily(url: str, lat: float, lon: float,
                 start: date, end: date) -> Dict[str, Any]:
    """Call Open-Meteo and return the 'daily' block of the response."""
    params = {
        "latitude": lat, "longitude": lon,
        "daily": "temperature_2m_max,temperature_2m_min,weather_code",
        "timezone": "auto",
        "start_date": start.isoformat(), "end_date": end.isoformat(),
    }
    response = requests.get(url, params=params, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    daily = response.json().get("daily")
    if not daily or not daily.get("time"):
        raise ValueError("Open-Meteo returned no daily data.")
    return daily


def _build_days(daily: Dict[str, Any], requested_dates: List[date]) -> List[dict]:
    """Label API values with the requested dates (matched by position)."""
    if len(daily["time"]) != len(requested_dates):
        raise ValueError("Weather data length does not match requested dates.")
    codes = daily.get("weather_code") or daily.get("weathercode") or []
    highs = daily.get("temperature_2m_max", [])
    lows = daily.get("temperature_2m_min", [])
    days = []
    for i, day in enumerate(requested_dates):
        days.append({
            "date": day.isoformat(),
            "condition": describe_weather_code(codes[i]) if i < len(codes) else "Unknown",
            "temp_max_c": highs[i] if i < len(highs) else None,
            "temp_min_c": lows[i] if i < len(lows) else None,
        })
    return days


@tool
def weather_tool(city: str, start_date: str, end_date: str) -> dict:
    """Get the daily weather for a city between two dates.

    Use this to describe the weather for each day of the trip. Uses a live
    forecast for the next ~15 days; for dates further away it returns a
    seasonal estimate based on the same dates last year.

    Args:
        city: City name, e.g. "Goa".
        start_date: First day, format YYYY-MM-DD.
        end_date: Last day, format YYYY-MM-DD (max 16-day range).
    """
    try:
        city_name = normalize_city(city)
        if city_name not in CITY_COORDINATES:
            return error(f"Weather not available for '{city}'. "
                         f"Supported cities: {', '.join(sorted(CITY_COORDINATES))}.")
        try:
            start = datetime.strptime(start_date, "%Y-%m-%d").date()
            end = datetime.strptime(end_date, "%Y-%m-%d").date()
        except (TypeError, ValueError):
            return error("Dates must be in YYYY-MM-DD format.")
        if end < start:
            return error("end_date must not be before start_date.")
        if (end - start).days + 1 > MAX_TRIP_DAYS:
            return error(f"Date range too long (max {MAX_TRIP_DAYS} days).")

        today = date.today()
        cache_key = (city_name, start, end, today)
        if cache_key in _WEATHER_CACHE:
            return _WEATHER_CACHE[cache_key]

        lat, lon = CITY_COORDINATES[city_name]
        requested = [start + timedelta(days=i)
                     for i in range((end - start).days + 1)]

        if start >= today and end <= today + timedelta(days=FORECAST_LIMIT_DAYS):
            source, note = "forecast", "Live forecast from Open-Meteo."
            daily = _fetch_daily(FORECAST_URL, lat, lon, start, end)
        elif end < today:
            source, note = "historical", "Past dates: actual recorded weather."
            daily = _fetch_daily(ARCHIVE_URL, lat, lon, start, end)
        else:
            source = "seasonal_estimate"
            note = ("Dates are beyond the 16-day forecast range. Showing "
                    "typical seasonal weather (same dates last year).")
            shift = timedelta(days=365)
            daily = _fetch_daily(ARCHIVE_URL, lat, lon, start - shift, end - shift)

        result = success(
            {"city": city_name, "source": source, "days": _build_days(daily, requested)},
            note,
        )
        _WEATHER_CACHE[cache_key] = result
        return result
    except requests.exceptions.Timeout:
        return error("Weather service timed out. Please try again later.")
    except requests.exceptions.RequestException as exc:
        logger.error("Weather API failure: %s", exc)
        return error(f"Weather service unavailable: {exc}")
    except (ValueError, KeyError, IndexError) as exc:
        return error(f"Could not read weather data: {exc}")
    except Exception as exc:
        return error(f"Unexpected error in weather lookup: {exc}")
