"""Trains provider using official IRCTC external search links (no scraping)."""

from app.providers.base import make_provider_response


def get_train_links(origin: str, destination: str, start_date: str) -> dict:
    """Return official IRCTC search link without inventing availability or fares."""
    irctc_url = "https://www.irctc.co.in/nget/train-search"
    return make_provider_response(
        provider="IRCTC (Official Portal)",
        category="trains",
        status="LINK_ONLY",
        booking_url=irctc_url,
        results=[
            {
                "id": "irctc_train_search",
                "name": f"Search Trains: {origin} → {destination}",
                "location": f"{origin} → {destination}",
                "description": f"Check official live train schedules, availability, and fares for {start_date} on IRCTC.",
                "price": None,
                "currency": "INR",
                "provider": "IRCTC",
                "status": "LINK_ONLY",
                "booking_url": irctc_url,
            }
        ],
        message="Official IRCTC external search link provided. Live train fares and seat availability are not scraped or invented.",
    )
