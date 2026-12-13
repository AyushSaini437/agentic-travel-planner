"""Streamlit Web Application for the Agentic AI-Based Travel Planning Assistant."""

from datetime import date, timedelta
import os
from typing import Any

from dotenv import load_dotenv
import pandas as pd
import streamlit as st

from src.utils.logger import get_logger

load_dotenv()
logger = get_logger(__name__)

st.set_page_config(
    page_title="Agentic AI Travel Planner",
    page_icon="✈️",
    layout="wide",
    initial_sidebar_state="expanded",
)

PREFERENCE_OPTIONS = [
    "Culture & Heritage",
    "Food & Cafes",
    "Beaches & Relaxation",
    "Adventure & Outdoors",
    "Nature & Sightseeing",
    "Shopping & Markets",
]


def get_mock_itinerary(
    source: str,
    destination: str,
    start_date: date,
    end_date: date,
    budget: float,
    preferences: list[str],
    provider: str,
) -> dict[str, Any]:
    """Generate a realistic mock itinerary matching the agreed agent output schema.

    Args:
        source: Departure city name.
        destination: Destination city name.
        start_date: Trip start date.
        end_date: Trip end date.
        budget: Total user budget in INR.
        preferences: List of selected travel preference tags.
        provider: Selected LLM provider name.

    Returns:
        Dictionary containing status, summary, reasoning, flight, hotel,
        weather, day_wise_plan, and budget details.
    """
    trip_days = (end_date - start_date).days + 1
    nights = max(1, trip_days - 1)

    if budget < 8000:
        return {
            "status": "error",
            "message": (
                f"Budget of ₹{budget:,.0f} is too low for round-trip flights and "
                f"{nights} nights in {destination}. Increase your budget or shorten the trip."
            ),
        }

    flight_cost = 6500
    hotel_per_night = 2800
    hotel_total = hotel_per_night * nights
    daily_local = 1500
    local_total = daily_local * trip_days
    total_cost = flight_cost + hotel_total + local_total
    pref_text = ", ".join(preferences) if preferences else "General Sightseeing"

    day_plan = []
    for day_num in range(1, trip_days + 1):
        current_day = start_date + timedelta(days=day_num - 1)
        if day_num == 1:
            morning = f"Depart {source} and arrive in {destination}; hotel check-in."
            afternoon = f"Explore central {destination} landmarks and local orientation walk."
            evening = f"Welcome dinner focused on {pref_text.lower()}."
        elif day_num == trip_days:
            morning = "Breakfast at hotel, souvenir shopping, and local market visit."
            afternoon = "Check out and transfer to airport for return flight."
            evening = f"Return arrival in {source}."
        else:
            morning = f"Guided visit to top-rated {destination} attraction ({pref_text})."
            afternoon = "Local lunch spot and afternoon cultural/scenic exploration."
            evening = "Sunset viewpoint and dinner at a highly rated neighborhood spot."

        day_plan.append(
            {
                "day": day_num,
                "date": current_day.isoformat(),
                "title": f"Day {day_num} — {destination} Highlights",
                "morning": morning,
                "afternoon": afternoon,
                "evening": evening,
                "estimated_cost": daily_local,
            }
        )

    return {
        "status": "success",
        "message": "Itinerary generated successfully (Mock Mode).",
        "summary": (
            f"A {trip_days}-day trip from {source} to {destination} tailored for "
            f"{pref_text}, staying within your ₹{budget:,.0f} budget "
            f"(simulated via {provider.upper()})."
        ),
        "reasoning": (
            f"We selected the non-stop morning flight for the best price-to-time ratio, "
            f"paired it with a 4.4-star central hotel in {destination} to minimize local "
            f"commute costs, and balanced sightseeing with your preferences ({pref_text})."
        ),
        "flight": {
            "airline": "IndiGo 6E-214 (Cheapest & Fastest)",
            "route": f"{source} → {destination}",
            "departure": f"{start_date.isoformat()} 07:30",
            "arrival": f"{start_date.isoformat()} 10:05",
            "duration": "2h 35m",
            "price": flight_cost,
        },
        "hotel": {
            "name": f"The Central Residency, {destination}",
            "rating": 4.4,
            "price_per_night": hotel_per_night,
            "nights": nights,
            "total_price": hotel_total,
        },
        "weather": {
            "summary": "Mostly sunny with pleasant evenings",
            "avg_temp_c": 26,
            "note": "Light cotton wear recommended; carry a light jacket for evenings.",
        },
        "day_wise_plan": day_plan,
        "budget": {
            "flight": flight_cost,
            "hotel": hotel_total,
            "local_expenses": local_total,
            "total": total_cost,
            "remaining": budget - total_cost,
        },
    }


def _friendly_error_message(exc: Exception, provider: str) -> str:
    """Translate raw API or runtime exceptions into friendly UI messages."""
    err_str = str(exc).lower()
    if "429" in err_str or "rate limit" in err_str or "quota" in err_str:
        return (
            f"Rate limit reached on {provider.upper()}. Please wait 30–60 seconds, "
            "switch LLM provider in the sidebar, or enable Demo / Mock Mode."
        )
    if "api_key" in err_str or "api key" in err_str or "unauthorized" in err_str:
        return (
            f"Missing or invalid API key for {provider.upper()}. "
            "Check your .env file (see .env.example)."
        )
    return f"Something went wrong while planning your trip: {exc}"


def run_travel_agent(
    source: str,
    destination: str,
    start_date: date,
    end_date: date,
    budget: float,
    preferences: list[str],
    provider: str,
    use_mock: bool,
) -> dict[str, Any]:
    """Run the real LangChain agent when connected, or return the mock itinerary."""
    logger.info(
        "Planning trip: %s -> %s (%s to %s), budget=%s, provider=%s, mock=%s",
        source,
        destination,
        start_date,
        end_date,
        budget,
        provider,
        use_mock,
    )

    if use_mock:
        return get_mock_itinerary(
            source, destination, start_date, end_date, budget, preferences, provider
        )

    try:
        os.environ["LLM_PROVIDER"] = provider
        from src.agent import plan_trip  # type: ignore

        return plan_trip(
            source=source,
            destination=destination,
            start_date=start_date.isoformat(),
            end_date=end_date.isoformat(),
            budget=budget,
            preferences=preferences,
            provider=provider,
        )
    except ImportError:
        logger.warning("Real agent not found in src/agent; falling back to Mock Mode.")
        st.info(
            "Real agent module (`src/agent`) is not connected yet. "
            "Showing Mock Mode output instead."
        )
        return get_mock_itinerary(
            source, destination, start_date, end_date, budget, preferences, provider
        )
    except Exception as exc:  # pylint: disable=broad-except
        logger.exception("Agent execution failed: %s", exc)
        return {"status": "error", "message": _friendly_error_message(exc, provider)}


def render_itinerary(result: dict[str, Any]) -> None:
    """Render the trip summary, reasoning, cards, day plan, and budget breakdown."""
    if result.get("status") == "error":
        st.error(result.get("message", "Unable to generate itinerary."))
        return

    st.subheader("Trip Summary")
    st.write(result.get("summary", ""))

    reasoning = result.get("reasoning")
    if reasoning:
        st.info(f"**Why we selected this?**\n\n{reasoning}")

    col1, col2, col3 = st.columns(3)

    flight = result.get("flight", {})
    with col1:
        with st.container(border=True):
            st.markdown("### ✈️ Flight")
            st.write(f"**Airline:** {flight.get('airline', 'N/A')}")
            st.write(f"**Route:** {flight.get('route', 'N/A')}")
            st.write(f"**Departure:** {flight.get('departure', 'N/A')}")
            st.write(f"**Duration:** {flight.get('duration', 'N/A')}")
            st.metric("Flight Cost", f"₹{flight.get('price', 0):,.0f}")

    hotel = result.get("hotel", {})
    with col2:
        with st.container(border=True):
            st.markdown("### 🏨 Hotel")
            st.write(f"**Name:** {hotel.get('name', 'N/A')}")
            st.write(f"**Rating:** {hotel.get('rating', 'N/A')} / 5.0")
            st.write(
                f"**Rate:** ₹{hotel.get('price_per_night', 0):,.0f} × "
                f"{hotel.get('nights', 0)} nights"
            )
            st.metric("Hotel Total", f"₹{hotel.get('total_price', 0):,.0f}")

    weather = result.get("weather", {})
    with col3:
        with st.container(border=True):
            st.markdown("### 🌤️ Weather")
            st.write(f"**Forecast:** {weather.get('summary', 'N/A')}")
            st.write(f"**Avg Temp:** {weather.get('avg_temp_c', 'N/A')} °C")
            st.caption(weather.get("note", ""))

    st.divider()
    st.subheader("Day-by-Day Itinerary")
    for day in result.get("day_wise_plan", []):
        label = f"{day.get('title', 'Day')} ({day.get('date', '')})"
        with st.expander(label, expanded=day.get("day") == 1):
            st.write(f"**Morning:** {day.get('morning', '')}")
            st.write(f"**Afternoon:** {day.get('afternoon', '')}")
            st.write(f"**Evening:** {day.get('evening', '')}")
            st.caption(f"Estimated daily local spend: ₹{day.get('estimated_cost', 0):,.0f}")

    st.divider()
    st.subheader("Budget Breakdown")
    budget_data = result.get("budget", {})
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Flight", f"₹{budget_data.get('flight', 0):,.0f}")
    m2.metric("Hotel", f"₹{budget_data.get('hotel', 0):,.0f}")
    m3.metric("Local Expenses", f"₹{budget_data.get('local_expenses', 0):,.0f}")
    m4.metric(
        "Total Estimated",
        f"₹{budget_data.get('total', 0):,.0f}",
        delta=f"₹{budget_data.get('remaining', 0):,.0f} left",
    )

    chart_df = pd.DataFrame(
        {
            "Category": ["Flight", "Hotel", "Local Expenses"],
            "Amount (INR)": [
                budget_data.get("flight", 0),
                budget_data.get("hotel", 0),
                budget_data.get("local_expenses", 0),
            ],
        }
    ).set_index("Category")
    st.bar_chart(chart_df)


def main() -> None:
    """Render the Streamlit sidebar inputs and main itinerary workspace."""
    st.title("Agentic AI Travel Planning Assistant")
    st.caption(
        "Plan a 3–7 day trip with autonomous flight, hotel, places, weather, and budget tools."
    )

    with st.sidebar:
        st.header("Trip Preferences")
        source = st.text_input("Source City", value="Delhi").strip()
        destination = st.text_input("Destination City", value="Goa").strip()

        default_start = date.today() + timedelta(days=7)
        start_date = st.date_input("Start Date", value=default_start)
        end_date = st.date_input("End Date", value=default_start + timedelta(days=3))

        budget = st.number_input(
            "Total Budget (INR)", min_value=1000, max_value=500000, value=35000, step=1000
        )
        preferences = st.multiselect(
            "Preferences",
            options=PREFERENCE_OPTIONS,
            default=["Beaches & Relaxation", "Food & Cafes"],
        )

        st.divider()
        st.header("Model Settings")
        provider = st.selectbox("LLM Provider", options=["gemini", "groq", "ollama"])
        use_mock = st.toggle(
            "Demo / Mock Mode",
            value=True,
            help="Uses mock itinerary data until Member B connects the live LangChain agent.",
        )

        plan_clicked = st.button("Generate Itinerary", type="primary", use_container_width=True)

    if plan_clicked:
        if not source or not destination:
            st.warning("Please enter both a source city and a destination city.")
            return
        if source.lower() == destination.lower():
            st.warning("Source and destination cities must be different.")
            return
        if end_date < start_date:
            st.error("End date cannot be earlier than start date.")
            return

        trip_days = (end_date - start_date).days + 1
        if trip_days < 3 or trip_days > 7:
            st.warning(
                f"Selected trip is {trip_days} days. Please choose dates for a 3–7 day trip."
            )
            return

        with st.spinner("Planning your itinerary..."):
            result = run_travel_agent(
                source=source,
                destination=destination,
                start_date=start_date,
                end_date=end_date,
                budget=float(budget),
                preferences=preferences,
                provider=provider,
                use_mock=use_mock,
            )
        st.session_state["last_itinerary"] = result

    if "last_itinerary" in st.session_state:
        render_itinerary(st.session_state["last_itinerary"])
    else:
        st.info("Configure your trip in the sidebar and click **Generate Itinerary** to begin.")


if __name__ == "__main__":
    main()
