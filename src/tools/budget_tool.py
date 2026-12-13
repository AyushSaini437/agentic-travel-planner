"""Budget estimation tool."""
import math

from langchain_core.tools import tool

from src.tools.common import error, success


@tool
def budget_estimation_tool(
    flight_price: float,
    hotel_price_per_night: float,
    nights: int,
    daily_expense: float = 1000,
    travelers: int = 1,
    round_trip: bool = False,
) -> dict:
    """Estimate total trip cost in INR.

    Formula: flight + hotel x nights + daily_expense x days (days = nights + 1).
    Use this after choosing a flight and hotel.

    Args:
        flight_price: Price of ONE flight ticket per person.
        hotel_price_per_night: Price of one hotel room per night.
        nights: Number of nights (>= 1).
        daily_expense: Food + local travel per person per day. Default 1000.
        travelers: Number of travelers (>= 1). Rooms = 2 travelers per room.
        round_trip: True to double the flight cost (return ticket).
    """
    try:
        numbers = {"flight_price": flight_price,
                   "hotel_price_per_night": hotel_price_per_night,
                   "daily_expense": daily_expense}
        for name, value in numbers.items():
            if value is None or float(value) < 0:
                return error(f"{name} must be a non-negative number.")
        if int(nights) < 1:
            return error("nights must be at least 1.")
        if int(travelers) < 1:
            return error("travelers must be at least 1.")

        nights, travelers = int(nights), int(travelers)
        days = nights + 1
        rooms = math.ceil(travelers / 2)
        tickets = 2 if round_trip else 1

        flight_total = float(flight_price) * tickets * travelers
        hotel_total = float(hotel_price_per_night) * nights * rooms
        local_total = float(daily_expense) * days * travelers
        total = flight_total + hotel_total + local_total

        return success(
            {"flight_total": round(flight_total, 2),
             "hotel_total": round(hotel_total, 2),
             "food_and_local_travel": round(local_total, 2),
             "total_cost": round(total, 2),
             "nights": nights, "days": days,
             "travelers": travelers, "rooms": rooms, "currency": "INR"},
            f"Estimated total for {travelers} traveler(s), {days} days: "
            f"INR {total:,.0f}.",
        )
    except (TypeError, ValueError) as exc:
        return error(f"Invalid budget input: {exc}")
    except Exception as exc:
        return error(f"Unexpected error in budget estimation: {exc}")
