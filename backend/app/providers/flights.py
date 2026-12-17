"""Flights provider using Duffel API (test/production) with external search link fallback."""

import os
from typing import List, Optional
from urllib.parse import quote_plus

import httpx

from app.providers.base import logger, make_provider_response, request_with_retry
from app.services.amadeus_service import resolve_iata_code
from app.utils.calculations import round_money


def search_flights(
    origin: str,
    destination: str,
    departure_date: str,
    return_date: Optional[str] = None,
    passengers: int = 1,
    currency: str = "INR",
    max_results: int = 5,
) -> dict:
    """Search flights via Duffel API or return LINK_ONLY external search links."""
    token = os.getenv("DUFFEL_ACCESS_TOKEN", "").strip()
    duffel_mode = os.getenv("DUFFEL_MODE", "test").strip().lower()
    status_label = "LIVE" if duffel_mode == "production" else "TEST"

    ext_url = (
        f"https://www.google.com/travel/flights?q=Flights+to+{quote_plus(destination)}"
        f"+from+{quote_plus(origin)}+on+{departure_date}"
    )

    if token and not token.startswith("your-"):
        try:
            origin_iata = resolve_iata_code(origin)
            dest_iata = resolve_iata_code(destination)
            slices = [{"origin": origin_iata, "destination": dest_iata, "departure_date": departure_date}]
            if return_date and return_date >= departure_date:
                slices.append({"origin": dest_iata, "destination": origin_iata, "departure_date": return_date})

            payload = {
                "data": {
                    "slices": slices,
                    "passengers": [{"type": "adult"} for _ in range(max(1, passengers))],
                    "cabin_class": "economy",
                }
            }
            headers = {
                "Authorization": f"Bearer {token}",
                "Duffel-Version": "v2",
                "Accept": "application/json",
                "Content-Type": "application/json",
            }
            with httpx.Client(timeout=15.0) as client:
                resp = request_with_retry(
                    lambda: client.post(
                        "https://api.duffel.com/air/offer_requests?return_offers=true",
                        json=payload,
                        headers=headers,
                    ),
                    "Duffel",
                )
                if resp.status_code in {401, 403}:
                    raise RuntimeError("Duffel authentication failed. Verify DUFFEL_ACCESS_TOKEN.")
                if resp.status_code == 429:
                    raise RuntimeError("Duffel rate limit exceeded (HTTP 429).")
                resp.raise_for_status()
                data = resp.json()

            offers = ((data.get("data") or {}).get("offers")) or []
            results: List[dict] = []
            for o in offers[:max_results]:
                slices_out = o.get("slices") or []
                first_slice = slices_out[0] if slices_out else {}
                segs = first_slice.get("segments") or []
                first_seg = segs[0] if segs else {}
                last_seg = segs[-1] if segs else {}
                airline = (o.get("owner") or {}).get("name", "Airline")
                total_amt = float(o.get("total_amount", 0)) if o.get("total_amount") else None
                curr = o.get("total_currency") or currency

                results.append(
                    {
                        "id": f"duffel_{o.get('id')}",
                        "name": f"{airline} ({origin_iata} → {dest_iata})",
                        "airline": airline,
                        "departure": first_seg.get("departing_at", departure_date),
                        "arrival": last_seg.get("arriving_at", ""),
                        "duration": (first_slice.get("duration") or "").replace("PT", "").lower(),
                        "description": f"{origin_iata} → {dest_iata} • {len(segs)} segment(s)",
                        "location": f"{origin} → {destination}",
                        "price": round_money(total_amt) if total_amt is not None else None,
                        "currency": curr,
                        "provider": f"Duffel ({duffel_mode.title()})",
                        "status": status_label,
                        "booking_url": ext_url,
                    }
                )

            msg = (
                f"Returned {len(results)} Duffel {duffel_mode} flight offer(s). "
                + ("Test offers are sandbox only and not real bookable tickets." if status_label == "TEST" else "")
            )
            return make_provider_response(
                provider="Duffel",
                category="flights",
                status=status_label,
                results=results,
                currency=currency,
                booking_url=ext_url,
                message=msg.strip(),
            )
        except Exception as exc:
            logger.warning("Duffel API unavailable (%s); returning external search link.", exc)
            msg = f"Duffel API unavailable ({exc}). Use the external flight search link below."
    else:
        msg = "Duffel access token not configured. Use external flight search link (no live prices invented)."

    return make_provider_response(
        provider="Google Flights (External Search)",
        category="flights",
        status="LINK_ONLY",
        results=[
            {
                "id": "flight_link_1",
                "name": f"Search Flights: {origin} → {destination}",
                "location": f"{origin} → {destination}",
                "description": f"Search live airline fares for {departure_date}" + (f" to {return_date}" if return_date else ""),
                "price": None,
                "currency": currency,
                "provider": "External Flight Search",
                "status": "LINK_ONLY",
                "booking_url": ext_url,
            }
        ],
        currency=currency,
        booking_url=ext_url,
        message=msg,
    )
