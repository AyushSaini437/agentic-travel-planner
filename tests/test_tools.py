"""Unit tests for the data loader and the 5 tools. Run: pytest tests/ -v"""
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import pytest
import requests

from src.tools import (budget_estimation_tool, flight_search_tool,
                       hotel_recommendation_tool, places_discovery_tool,
                       weather_tool)
from src.tools.weather_tool import clear_weather_cache, describe_weather_code
from src.utils import data_loader
from src.utils.data_loader import normalize_city, parse_price


def assert_contract(result):
    """Every tool must return exactly status / data / message."""
    assert set(result) == {"status", "data", "message"}
    assert result["status"] in ("success", "error")
    assert isinstance(result["data"], dict)
    assert isinstance(result["message"], str)


# ---------------------------------------------------------------- data loader
class TestDataLoader:
    def test_normalize_city(self):
        assert normalize_city("  bombay ") == "Mumbai"
        assert normalize_city("BENGALURU") == "Bangalore"
        assert normalize_city("new   delhi") == "Delhi"
        assert normalize_city(None) == ""

    @pytest.mark.parametrize("raw,expected", [
        (4800, 4800), ("₹4,800", 4800), ("Rs. 3200", 3200),
        (None, None), ("free", None), (-5, None), (0, None), (True, None),
    ])
    def test_parse_price(self, raw, expected):
        assert parse_price(raw) == expected

    def test_loaders_return_clean_data(self):
        assert len(data_loader.load_flights()) == 30
        assert len(data_loader.load_hotels()) == 40
        assert len(data_loader.load_places()) == 40
        flight = data_loader.load_flights()[0]
        assert flight["source"] == "Hyderabad" and flight["duration_hours"] == 4.0

    def test_missing_file_raises(self, tmp_path):
        data_loader.clear_cache()
        with patch.object(data_loader, "DATA_DIR", tmp_path):
            with pytest.raises(data_loader.DataLoadError):
                data_loader.load_flights()
        data_loader.clear_cache()

    def test_corrupt_file_raises(self, tmp_path):
        (tmp_path / "hotels.json").write_text("{not json")
        data_loader.clear_cache()
        with patch.object(data_loader, "DATA_DIR", tmp_path):
            with pytest.raises(data_loader.DataLoadError):
                data_loader.load_hotels()
        data_loader.clear_cache()

    def test_bad_records_are_dropped(self, tmp_path):
        (tmp_path / "hotels.json").write_text(
            '[{"hotel_id":"1","name":"A","city":"goa","stars":4,"price_per_night":"Rs. 2,000"},'
            '{"hotel_id":"2","name":"B","city":"Goa","stars":3},'
            '{"hotel_id":"1","name":"Dup","city":"Goa","price_per_night":100},'
            '{"hotel_id":"3","name":"C","city":"Goa","price_per_night":900}]')
        data_loader.clear_cache()
        with patch.object(data_loader, "DATA_DIR", tmp_path):
            hotels = data_loader.load_hotels()
        data_loader.clear_cache()
        assert [h["hotel_id"] for h in hotels] == ["1", "3"]
        assert hotels[0]["price_per_night"] == 2000 and hotels[0]["city"] == "Goa"
        assert hotels[1]["stars"] == 0  # missing rating -> 0


# --------------------------------------------------------------------- flights
class TestFlightTool:
    def test_normal_case(self):
        result = flight_search_tool.invoke(
            {"source": "Bangalore", "destination": "Goa"})
        assert_contract(result)
        assert result["status"] == "success"
        assert result["data"]["cheapest"]["flight_id"] == "FL0021"   # 5356
        assert result["data"]["fastest"]["flight_id"] == "FL0020"    # 1 hour
        assert result["data"]["total_found"] == 2

    def test_cheapest_and_fastest_can_differ(self):
        data = flight_search_tool.invoke(
            {"source": "bangalore", "destination": "DELHI"})["data"]
        assert data["cheapest"]["price"] == 6913
        assert data["fastest"]["price"] == 8603

    def test_no_route_lists_alternatives(self):
        result = flight_search_tool.invoke(
            {"source": "Delhi", "destination": "Goa"})
        assert_contract(result)
        assert result["status"] == "error"
        assert "Kolkata" in result["message"]

    def test_bad_city(self):
        result = flight_search_tool.invoke(
            {"source": "Atlantis", "destination": "Goa"})
        assert result["status"] == "error"
        assert "unknown" in result["message"].lower()

    def test_same_city_and_empty(self):
        assert flight_search_tool.invoke(
            {"source": "Goa", "destination": "goa"})["status"] == "error"
        assert flight_search_tool.invoke(
            {"source": "", "destination": "Goa"})["status"] == "error"

    def test_alias_city(self):
        result = flight_search_tool.invoke(
            {"source": "Bengaluru", "destination": "Goa"})
        assert result["status"] == "success"

    def test_data_failure_returns_error(self):
        with patch("src.tools.flight_tool.load_flights",
                   side_effect=data_loader.DataLoadError("boom")):
            result = flight_search_tool.invoke(
                {"source": "Goa", "destination": "Delhi"})
        assert result["status"] == "error" and "boom" in result["message"]


# ---------------------------------------------------------------------- hotels
class TestHotelTool:
    def test_top_five_sorted(self):
        result = hotel_recommendation_tool.invoke({"city": "Goa"})
        assert_contract(result)
        hotels = result["data"]["hotels"]
        assert len(hotels) == 5
        assert hotels[0]["stars"] == 5
        stars = [h["stars"] for h in hotels]
        assert stars == sorted(stars, reverse=True)

    def test_filters(self):
        result = hotel_recommendation_tool.invoke(
            {"city": "Goa", "min_rating": 4, "max_price": 2500})
        names = {h["hotel_id"] for h in result["data"]["hotels"]}
        assert names == {"HOT0014", "HOT0015"}
        assert result["data"]["hotels"][0]["price_per_night"] == 1232  # 5-star first

    def test_amenity_filter(self):
        result = hotel_recommendation_tool.invoke(
            {"city": "Goa", "amenities": ["Spa"]})
        assert all("spa" in h["amenities"] for h in result["data"]["hotels"])

    def test_top_n_is_capped(self):
        result = hotel_recommendation_tool.invoke({"city": "Goa", "top_n": 50})
        assert len(result["data"]["hotels"]) <= 5

    def test_no_results(self):
        result = hotel_recommendation_tool.invoke(
            {"city": "Goa", "max_price": 100})
        assert result["status"] == "error"
        assert "cheapest" in result["message"]

    def test_bad_city(self):
        result = hotel_recommendation_tool.invoke({"city": "Paris"})
        assert result["status"] == "error"
        assert "Supported cities" in result["message"]


# ---------------------------------------------------------------------- places
class TestPlacesTool:
    def test_top_places_sorted(self):
        result = places_discovery_tool.invoke({"city": "Goa"})
        assert_contract(result)
        ratings = [p["rating"] for p in result["data"]["places"]]
        assert ratings == sorted(ratings, reverse=True)
        assert result["data"]["places"][0]["name"] == "Famous Park"  # 4.5

    def test_type_filter(self):
        result = places_discovery_tool.invoke(
            {"city": "Goa", "place_type": "FORT"})
        assert {p["type"] for p in result["data"]["places"]} == {"fort"}

    def test_min_rating(self):
        result = places_discovery_tool.invoke(
            {"city": "Goa", "min_rating": 4.4})
        assert [p["place_id"] for p in result["data"]["places"]] == ["PLC0012"]
        assert places_discovery_tool.invoke(
            {"city": "Goa", "min_rating": 4.9})["status"] == "error"

    def test_unknown_type_lists_available(self):
        result = places_discovery_tool.invoke(
            {"city": "Goa", "place_type": "casino"})
        assert result["status"] == "error"
        assert "museum" in result["message"]

    def test_bad_city(self):
        assert places_discovery_tool.invoke(
            {"city": "Nowhere"})["status"] == "error"


# --------------------------------------------------------------------- budget
class TestBudgetTool:
    def test_normal_case(self):
        result = budget_estimation_tool.invoke({
            "flight_price": 4800, "hotel_price_per_night": 3200,
            "nights": 2, "daily_expense": 800})
        assert_contract(result)
        data = result["data"]
        assert data["flight_total"] == 4800
        assert data["hotel_total"] == 6400
        assert data["food_and_local_travel"] == 2400   # 3 days x 800
        assert data["total_cost"] == 13600

    def test_round_trip_and_group(self):
        data = budget_estimation_tool.invoke({
            "flight_price": 1000, "hotel_price_per_night": 2000, "nights": 2,
            "daily_expense": 500, "travelers": 3, "round_trip": True})["data"]
        assert data["flight_total"] == 6000        # 1000 x 2 x 3
        assert data["rooms"] == 2
        assert data["hotel_total"] == 8000         # 2000 x 2 nights x 2 rooms
        assert data["food_and_local_travel"] == 4500

    @pytest.mark.parametrize("args", [
        {"flight_price": -1, "hotel_price_per_night": 1, "nights": 1},
        {"flight_price": 1, "hotel_price_per_night": 1, "nights": 0},
        {"flight_price": 1, "hotel_price_per_night": 1, "nights": 1,
         "travelers": 0},
        {"flight_price": 1, "hotel_price_per_night": 1, "nights": 1,
         "daily_expense": -10},
    ])
    def test_invalid_inputs(self, args):
        result = budget_estimation_tool.invoke(args)
        assert_contract(result)
        assert result["status"] == "error"


# --------------------------------------------------------------------- weather
def _api_payload(start, end, code=0):
    days = (end - start).days + 1
    return {"daily": {
        "time": [(start + timedelta(days=i)).isoformat() for i in range(days)],
        "temperature_2m_max": [31.0] * days,
        "temperature_2m_min": [24.0] * days,
        "weather_code": [code] * days}}


def _mock_response(payload):
    response = MagicMock()
    response.json.return_value = payload
    response.raise_for_status.return_value = None
    return response


@pytest.fixture(autouse=True)
def _fresh_weather_cache():
    clear_weather_cache()
    yield
    clear_weather_cache()


class TestWeatherTool:
    def test_live_forecast(self):
        start = date.today() + timedelta(days=1)
        end = date.today() + timedelta(days=3)
        with patch("src.tools.weather_tool.requests.get",
                   return_value=_mock_response(_api_payload(start, end))) as get:
            result = weather_tool.invoke({
                "city": "Goa", "start_date": start.isoformat(),
                "end_date": end.isoformat()})
        assert_contract(result)
        assert result["status"] == "success"
        assert result["data"]["source"] == "forecast"
        assert len(result["data"]["days"]) == 3
        assert result["data"]["days"][0]["condition"] == "Sunny"
        assert get.call_args.kwargs["timeout"] == 10

    def test_caching_avoids_second_api_call(self):
        start = date.today() + timedelta(days=1)
        args = {"city": "Goa", "start_date": start.isoformat(),
                "end_date": start.isoformat()}
        with patch("src.tools.weather_tool.requests.get",
                   return_value=_mock_response(_api_payload(start, start))) as get:
            weather_tool.invoke(args)
            weather_tool.invoke(args)
        assert get.call_count == 1

    def test_dates_beyond_forecast_use_estimate(self):
        start = date.today() + timedelta(days=100)
        end = start + timedelta(days=2)
        old_start = start - timedelta(days=365)
        payload = _api_payload(old_start, old_start + timedelta(days=2), code=63)
        with patch("src.tools.weather_tool.requests.get",
                   return_value=_mock_response(payload)):
            result = weather_tool.invoke({
                "city": "Goa", "start_date": start.isoformat(),
                "end_date": end.isoformat()})
        assert result["status"] == "success"
        assert result["data"]["source"] == "seasonal_estimate"
        assert result["data"]["days"][0]["date"] == start.isoformat()
        assert result["data"]["days"][0]["condition"] == "Rainy"

    def test_past_dates_use_archive(self):
        start, end = date(2025, 2, 12), date(2025, 2, 13)
        with patch("src.tools.weather_tool.requests.get",
                   return_value=_mock_response(_api_payload(start, end))) as get:
            result = weather_tool.invoke({
                "city": "Goa", "start_date": "2025-02-12",
                "end_date": "2025-02-13"})
        assert result["data"]["source"] == "historical"
        assert "archive" in get.call_args.args[0]

    @pytest.mark.parametrize("exc,text", [
        (requests.exceptions.ConnectionError("down"), "unavailable"),
        (requests.exceptions.Timeout(), "timed out"),
    ])
    def test_api_failure(self, exc, text):
        start = date.today() + timedelta(days=1)
        with patch("src.tools.weather_tool.requests.get", side_effect=exc):
            result = weather_tool.invoke({
                "city": "Goa", "start_date": start.isoformat(),
                "end_date": start.isoformat()})
        assert_contract(result)
        assert result["status"] == "error" and text in result["message"]

    def test_empty_api_data(self):
        start = date.today() + timedelta(days=1)
        with patch("src.tools.weather_tool.requests.get",
                   return_value=_mock_response({"daily": {}})):
            result = weather_tool.invoke({
                "city": "Goa", "start_date": start.isoformat(),
                "end_date": start.isoformat()})
        assert result["status"] == "error"

    def test_bad_city_and_dates(self):
        assert weather_tool.invoke({"city": "Paris", "start_date": "2026-12-20",
                                    "end_date": "2026-12-21"})["status"] == "error"
        assert weather_tool.invoke({"city": "Goa", "start_date": "20-12-2026",
                                    "end_date": "2026-12-21"})["status"] == "error"
        assert weather_tool.invoke({"city": "Goa", "start_date": "2026-12-22",
                                    "end_date": "2026-12-20"})["status"] == "error"
        assert weather_tool.invoke({"city": "Goa", "start_date": "2026-12-01",
                                    "end_date": "2026-12-30"})["status"] == "error"

    def test_weather_code_text(self):
        assert describe_weather_code(0) == "Sunny"
        assert describe_weather_code(95) == "Thunderstorm"
        assert describe_weather_code("abc") == "Unknown"
        assert describe_weather_code(12345) == "Unknown"
