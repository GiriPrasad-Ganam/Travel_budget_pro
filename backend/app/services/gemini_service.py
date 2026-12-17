"""Google Gemini API service using the official google-genai SDK.

Supports:
- Structured JSON output validated against GeminiTravelPlanOutput
- Google Search grounding & Google Maps grounding (with graceful fallback)
- Grounding citation URL extraction without fabricating sources
- Smart 429 classification (grounding restriction vs RPM backoff vs daily quota exhaustion)
- In-memory TTL caching and safe logging (never exposing API keys)
"""

import asyncio
import logging
import os
import re
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from dotenv import load_dotenv
from google import genai
from google.genai import types

from app.schemas.gemini_schema import GeminiTravelPlanOutput
from app.services import places_service

_BACKEND_ENV_PATH = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(dotenv_path=_BACKEND_ENV_PATH, override=False)

logger = logging.getLogger(__name__)

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
_GEMINI_CACHE: Dict[str, Tuple[float, dict]] = {}
GEMINI_CACHE_TTL = 900  # 15 minutes


def get_gemini_model() -> str:
    return (os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL


def is_gemini_configured() -> bool:
    key = (os.getenv("GEMINI_API_KEY") or "").strip()
    return bool(key and not key.startswith("your_") and not key.startswith("your-"))


def clear_gemini_cache() -> None:
    _GEMINI_CACHE.clear()


def _extract_retry_seconds(exc: Exception) -> Optional[float]:
    """Extract Retry-After or Gemini retryDelay seconds from an exception if present."""
    resp = getattr(exc, "response", None)
    if resp is not None:
        headers = getattr(resp, "headers", None) or {}
        ra = headers.get("retry-after") or headers.get("Retry-After")
        if ra:
            try:
                return min(10.0, max(0.5, float(ra)))
            except ValueError:
                pass
    match = re.search(r"retry(?:Delay| in)\s*[:=]?\s*[\"']?(\d+(?:\.\d+)?)\s*s", str(exc), re.I)
    if match:
        return min(10.0, max(0.5, float(match.group(1))))
    return None


def _is_daily_or_billing_exhausted(err_str: str) -> bool:
    """Return True when a 429 error indicates daily quota exhaustion or billing/plan limit: 0."""
    lower = err_str.lower()
    return any(
        marker in lower
        for marker in [
            "per day",
            "per_day",
            "daily",
            "limit: 0",
            "check your plan and billing",
            "billing",
        ]
    )


def _log_gemini_error(exc: Exception, model_name: str, use_search: bool, use_maps: bool) -> None:
    status_code = getattr(exc, "code", getattr(exc, "status_code", None))
    retry_sec = _extract_retry_seconds(exc)
    safe_msg = str(exc).replace(os.getenv("GEMINI_API_KEY", "") or "__NONE__", "[REDACTED]")
    logger.warning(
        "Gemini error | model=%s search=%s maps=%s status=%s retry_after=%s msg=%s",
        model_name,
        use_search,
        use_maps,
        status_code,
        retry_sec,
        safe_msg[:300],
    )


def _extract_grounding_sources(response) -> List[dict]:
    """Extract real citation titles and URLs from Gemini grounding metadata."""
    sources: List[dict] = []
    seen_uris = set()
    try:
        candidates = getattr(response, "candidates", None) or []
        if not candidates:
            return sources
        meta = getattr(candidates[0], "grounding_metadata", None)
        if not meta:
            return sources
        chunks = getattr(meta, "grounding_chunks", None) or []
        for chunk in chunks:
            web = getattr(chunk, "web", None)
            if web and getattr(web, "uri", None):
                uri = str(web.uri)
                if uri not in seen_uris:
                    seen_uris.add(uri)
                    sources.append(
                        {
                            "title": getattr(web, "title", None) or "Google Search Source",
                            "uri": uri,
                            "sourceType": "Google Search",
                        }
                    )
            maps = getattr(chunk, "maps", None)
            if maps and getattr(maps, "uri", None):
                uri = str(maps.uri)
                if uri not in seen_uris:
                    seen_uris.add(uri)
                    sources.append(
                        {
                            "title": getattr(maps, "title", None) or "Google Maps Place",
                            "uri": uri,
                            "sourceType": "Google Maps",
                        }
                    )
    except Exception:
        pass
    return sources


def _clean_json_text(raw_text: str) -> str:
    text = (raw_text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _build_prompt(request_data: dict, user_plan: str, total_days: int, nights: int) -> str:
    is_pro = user_plan == "Pro"
    hotel_range = "7 to 8" if is_pro else "6 to 7"
    rest_range = "7 to 8" if is_pro else "6 to 7"
    act_range = "8 to 10" if is_pro else "6 to 8"
    trip_type = request_data.get("tripType") or ("round_trip" if request_data.get("endDate") else "one_way")
    end_date = request_data.get("endDate")
    lang_code = request_data.get("language") or "en"
    lang_instruction = ""
    if lang_code == "te":
        lang_instruction = (
            "\n9. Language: Write descriptive text fields (whyRecommended, description, "
            "itinerary morning/afternoon/evening, optimizationTips, alternativeItineraryNote, durationInfo) "
            "in natural Telugu (తెలుగు). Keep actual hotel names, restaurant names, place names, addresses, "
            "priceStatus enum values ('AI ESTIMATE' / 'VERIFIED SOURCE'), and currency codes in English/original script."
        )
    elif lang_code == "hi":
        lang_instruction = (
            "\n9. Language: Write descriptive text fields (whyRecommended, description, "
            "itinerary morning/afternoon/evening, optimizationTips, alternativeItineraryNote, durationInfo) "
            "in natural Hindi (हिन्दी). Keep actual hotel names, restaurant names, place names, addresses, "
            "priceStatus enum values ('AI ESTIMATE' / 'VERIFIED SOURCE'), and currency codes in English/original script."
        )

    if trip_type == "one_way":
        trip_line = (
            f"- Trip Type: ONE-WAY ({request_data['origin']} -> {request_data['destination']})\n"
            f"- Departure Date: {request_data['startDate']}\n"
        )
        transport_rule = (
            f"4. Provide 3 outbound transportOptions from {request_data['origin']} to {request_data['destination']} "
            f"(Flight, Train, and Bus options with estimatedCost and durationInfo; do NOT invent flight/train numbers or operator names). "
            f"Because this is a ONE-WAY trip, leave returnTransportOptions as an empty list [] and do NOT include return transport in Transportation budget.\n"
        )
    else:
        trip_line = (
            f"- Trip Type: ROUND TRIP ({request_data['origin']} -> {request_data['destination']} -> {request_data['origin']})\n"
            f"- Dates: {request_data['startDate']} to {end_date} ({total_days} days, {nights} nights)\n"
        )
        transport_rule = (
            f"4. Provide 3 outbound transportOptions from {request_data['origin']} to {request_data['destination']} AND "
            f"3 returnTransportOptions from {request_data['destination']} to {request_data['origin']} "
            f"(each with Flight, Train, and Bus estimatedCost and durationInfo; do NOT invent flight/train numbers or operator names). "
            f"Include BOTH outbound and return costs in budgetBreakdown.Transportation.\n"
        )

    return (
        f"You are a realistic travel budget planner. Generate a structured travel plan in {request_data['currency']}.\n"
        f"Trip Details:\n"
        f"- Origin: {request_data['origin']}\n"
        f"- Destination: {request_data['destination']}\n"
        + trip_line
        + f"- Travelers: {request_data['travelers']}\n"
        f"- Total Budget: {request_data['totalBudget']} {request_data['currency']}\n"
        f"- Travel Type: {request_data['travelType']}\n"
        f"- Hotel Tier: {request_data['hotelPreference']}\n"
        f"- Subscription Plan: {user_plan}\n\n"
        f"Requirements:\n"
        f"1. Provide {hotel_range} varied hotels in different neighborhoods of {request_data['destination']} matching the '{request_data['hotelPreference']}' tier and budget.\n"
        f"2. Provide {rest_range} varied restaurants in {request_data['destination']} (avoid repeating similar places; do NOT invent ratings, opening hours, or menu prices).\n"
        f"3. Provide 5 to 8 tourist attractions AND {act_range} varied activities covering diverse categories (Beaches, Water sports, Historical places, Nature & waterfalls, Museums, Adventure, Cruises, Family-friendly, Cultural).\n"
        + transport_rule
        + f"5. Provide a {total_days}-day itinerary (Day 1 to Day {total_days}).\n"
        f"6. Calculate budgetBreakdown (Accommodation, Food, Transportation, LocalTransport, Activities, Shopping, EmergencyReserve) "
        f"so the sum is realistic and respects Total Budget ({request_data['totalBudget']} {request_data['currency']}) when possible.\n"
        f"7. IMPORTANT: Use priceStatus='AI ESTIMATE' for approximate costs unless directly verified by a returned grounding source ('VERIFIED SOURCE'). "
        f"Never invent website URLs; leave websiteUrl null if not verified.\n"
        + (
            "8. Pro Plan: Include detailed comparison notes in whyRecommended, budget optimizationTips, and an alternativeItineraryNote."
            if is_pro
            else "8. Basic Plan: Keep recommendations practical and concise."
        )
        + lang_instruction
    )


async def generate_gemini_travel_plan(
    request_data: dict,
    user_plan: str,
    total_days: int,
    nights: int,
    bypass_cache: bool = False,
) -> dict:
    """Call Google Gemini API with Search/Maps grounding, smart retry/backoff, and Pydantic validation."""
    if not is_gemini_configured():
        raise RuntimeError("GEMINI_API_KEY is not configured in backend/.env.")

    trip_type = request_data.get("tripType") or ("round_trip" if request_data.get("endDate") else "one_way")
    cache_key = (
        f"{trip_type}|{request_data['origin'].lower()}|{request_data['destination'].lower()}|"
        f"{request_data['startDate']}|{request_data.get('endDate') or ''}|{request_data['travelers']}|"
        f"{request_data['totalBudget']}|{request_data['currency']}|"
        f"{request_data['travelType']}|{request_data['hotelPreference']}|{user_plan}|"
        f"{request_data.get('language') or 'en'}"
    )
    if not bypass_cache:
        cached = _GEMINI_CACHE.get(cache_key)
        if cached and time.time() < cached[0]:
            logger.debug("Returning cached Gemini travel plan.")
            return cached[1]

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model_name = get_gemini_model()
    prompt = _build_prompt(request_data, user_plan, total_days, nights)

    dest_lat: Optional[float] = None
    dest_lon: Optional[float] = None
    try:
        geo = places_service.geocode_destination(request_data["destination"])
        dest_lat, dest_lon = geo["lat"], geo["lon"]
    except Exception:
        pass

    client = genai.Client(api_key=api_key, http_options={"timeout": 30000})

    search_tool = types.Tool(google_search=types.GoogleSearch())
    maps_tool = types.Tool(google_maps=types.GoogleMaps())
    tool_config = None
    if dest_lat is not None and dest_lon is not None:
        tool_config = types.ToolConfig(
            retrieval_config=types.RetrievalConfig(
                lat_lng=types.LatLng(latitude=dest_lat, longitude=dest_lon)
            )
        )

    tool_attempts = [
        ([search_tool, maps_tool], tool_config, True, True),
        ([search_tool], None, True, False),
        (None, None, False, False),
    ]

    response = None
    search_grounded = False
    maps_grounded = False
    last_error: Optional[Exception] = None

    for tools_cfg, t_cfg, use_search, use_maps in tool_attempts:
        max_retries = 2 if tools_cfg is None else 0
        for attempt in range(max_retries + 1):
            try:
                config = types.GenerateContentConfig(
                    tools=tools_cfg,
                    tool_config=t_cfg,
                    response_mime_type="application/json",
                    response_schema=GeminiTravelPlanOutput,
                    temperature=0.2,
                )
                response = await client.aio.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=config,
                )
                search_grounded = use_search
                maps_grounded = use_maps
                break
            except Exception as exc:
                last_error = exc
                _log_gemini_error(exc, model_name, use_search, use_maps)
                err_str = str(exc).lower()

                if any(k in err_str for k in ["api_key", "api key", "permission_denied", "unauthenticated", "401", "403"]):
                    raise RuntimeError("Invalid Gemini API key. Check GEMINI_API_KEY in backend/.env.") from exc

                if "timeout" in err_str or "timed out" in err_str or "deadline" in err_str:
                    raise RuntimeError("Gemini API request timed out. Please retry.") from exc

                is_rate_or_quota = any(k in err_str for k in ["quota", "resource_exhausted", "429", "rate limit"])
                if is_rate_or_quota:
                    # Grounding tools often have separate quota/billing restrictions; fall back to ungrounded Gemini!
                    if tools_cfg is not None:
                        logger.info("Grounding quota/restriction hit; falling back to ungrounded structured Gemini.")
                        break

                    # Ungrounded call hit 429: do NOT retry if daily quota or billing is exhausted
                    if _is_daily_or_billing_exhausted(err_str):
                        raise RuntimeError(
                            "Gemini API daily quota or billing limit reached. Check your plan and usage at https://ai.dev/rate-limit."
                        ) from exc

                    # Temporary RPM/TPM rate limit -> exponential backoff respecting Retry-After
                    if attempt < max_retries:
                        delay = _extract_retry_seconds(exc) or (2 ** attempt)
                        logger.info("Temporary Gemini rate limit (RPM); retrying in %.1fs...", delay)
                        await asyncio.sleep(delay)
                        continue
                    raise RuntimeError(
                        "Gemini API temporary rate limit exceeded. Please wait a minute and retry."
                    ) from exc

                # Unsupported tool or model error -> try next tool fallback
                break

        if response is not None:
            break

    if response is None:
        raise RuntimeError(f"Gemini API request failed: {last_error}")

    raw_text = _clean_json_text(getattr(response, "text", "") or "")
    if not raw_text:
        raise RuntimeError("Gemini API returned an empty response.")

    try:
        validated = GeminiTravelPlanOutput.model_validate_json(raw_text)
    except Exception as exc:
        logger.warning("Gemini returned invalid structured JSON: %s", exc)
        raise RuntimeError("Gemini returned an invalid response format. Please retry.") from exc

    sources = _extract_grounding_sources(response)
    result = {
        "model": model_name,
        "googleSearchGrounded": search_grounded,
        "googleMapsGrounded": maps_grounded,
        "groundingSources": sources,
        "data": validated.model_dump(),
    }
    _GEMINI_CACHE[cache_key] = (time.time() + GEMINI_CACHE_TTL, result)
    return result
