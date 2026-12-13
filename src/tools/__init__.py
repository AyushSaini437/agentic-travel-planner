"""LangChain tools for the travel planning agent."""
from src.tools.budget_tool import budget_estimation_tool
from src.tools.flight_tool import flight_search_tool
from src.tools.hotel_tool import hotel_recommendation_tool
from src.tools.places_tool import places_discovery_tool
from src.tools.weather_tool import weather_tool

ALL_TOOLS = [
    flight_search_tool,
    hotel_recommendation_tool,
    places_discovery_tool,
    weather_tool,
    budget_estimation_tool,
]

__all__ = ["ALL_TOOLS", "flight_search_tool", "hotel_recommendation_tool",
           "places_discovery_tool", "weather_tool", "budget_estimation_tool"]
