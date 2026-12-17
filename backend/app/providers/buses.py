"""Buses provider using redBus external search links (no scraping)."""

from urllib.parse import quote_plus
from app.providers.base import make_provider_response


def get_bus_links(origin: str, destination: str, start_date: str) -> dict:
    """Return redBus external search link without inventing availability or fares."""
    origin_slug = quote_plus(origin.strip().lower().replace(" ", "-"))
    dest_slug = quote_plus(destination.strip().lower().replace(" ", "-"))
    redbus_url = f"https://www.redbus.in/bus-tickets/{origin_slug}-to-{dest_slug}?onward={start_date}"

    return make_provider_response(
        provider="redBus (External Search)",
        category="buses",
        status="LINK_ONLY",
        booking_url=redbus_url,
        results=[
            {
                "id": "redbus_search",
                "name": f"Search Buses: {origin} → {destination}",
                "location": f"{origin} → {destination}",
                "description": f"Search intercity buses and live seat prices for {start_date} on redBus.",
                "price": None,
                "currency": "INR",
                "provider": "redBus",
                "status": "LINK_ONLY",
                "booking_url": redbus_url,
            }
        ],
        message="External redBus search link provided. Bus availability and ticket prices are not scraped or invented.",
    )
