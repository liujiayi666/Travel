import asyncio
import json
import logging
import math
import re
from collections.abc import Sequence
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.agents.planner.models import TravelPlan, ValidationIssue
from app.tools.places import PlaceQuery, PlacesProvider, PlacesProviderError

PREVIEW_SCHEMA_VERSION = 1
MAX_RESOLVED_STOPS = 24
PLACE_RESOLUTION_TIMEOUT_SECONDS = 8.0
PLACE_RESOLUTION_CONCURRENCY = 4
logger = logging.getLogger(__name__)


class ItineraryCoordinate(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class ItineraryStopPreview(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    order: int = Field(ge=1)
    time_of_day: str
    title: str
    description: str
    location_label: str | None = None
    coordinate: ItineraryCoordinate | None = None


class ItineraryDayPreview(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    day_number: int = Field(ge=1)
    itinerary_date: str | None = None
    title: str
    stops: tuple[ItineraryStopPreview, ...]


class ItineraryPreviewArtifact(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    type: Literal["itinerary_preview"] = "itinerary_preview"
    schema_version: Literal[1] = PREVIEW_SCHEMA_VERSION
    coordinate_system: Literal["gcj02"] = "gcj02"
    map_status: Literal["ready", "partial", "unavailable"]
    title: str
    destination: str
    currency: str
    travelers: int | None = None
    budget: Decimal | None = None
    estimated_total: Decimal
    warnings: tuple[ValidationIssue, ...] = ()
    days: tuple[ItineraryDayPreview, ...]


def _geocoding_queries(
    *,
    title: str,
    location: str | None,
) -> tuple[str, ...]:
    parts = re.split(r"[、,，/|]", location) if location is not None else []
    candidates = [part.strip() for part in (*parts, location or "", title) if part.strip()]
    return tuple(dict.fromkeys(candidate[:100] for candidate in candidates))[:3]


def _tool_result_text(result: Any) -> str:
    content = getattr(result, "content", result)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            str(item.get("text", "")) if isinstance(item, dict) else str(item) for item in content
        )
    return json.dumps(content, ensure_ascii=False, default=str)


def _wgs84_to_gcj02(longitude: float, latitude: float) -> tuple[float, float]:
    """Convert WGS-84 coordinates to GCJ-02 for the Amap raster basemap."""
    if not (72.004 <= longitude <= 137.8347 and 0.8293 <= latitude <= 55.8271):
        return longitude, latitude

    a = 6378245.0
    eccentricity = 0.00669342162296594323

    def transform_latitude(x: float, y: float) -> float:
        result = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * math.sqrt(abs(x))
        result += (
            (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
        )
        result += (20.0 * math.sin(y * math.pi) + 40.0 * math.sin(y / 3.0 * math.pi)) * 2.0 / 3.0
        result += (
            (160.0 * math.sin(y / 12.0 * math.pi) + 320.0 * math.sin(y * math.pi / 30.0))
            * 2.0
            / 3.0
        )
        return result

    def transform_longitude(x: float, y: float) -> float:
        result = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * math.sqrt(abs(x))
        result += (
            (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
        )
        result += (20.0 * math.sin(x * math.pi) + 40.0 * math.sin(x / 3.0 * math.pi)) * 2.0 / 3.0
        result += (
            (150.0 * math.sin(x / 12.0 * math.pi) + 300.0 * math.sin(x / 30.0 * math.pi))
            * 2.0
            / 3.0
        )
        return result

    delta_latitude = transform_latitude(longitude - 105.0, latitude - 35.0)
    delta_longitude = transform_longitude(longitude - 105.0, latitude - 35.0)
    magic = math.sin(latitude / 180.0 * math.pi)
    magic = 1.0 - eccentricity * magic * magic
    sqrt_magic = math.sqrt(magic)
    delta_latitude = (
        delta_latitude * 180.0 / ((a * (1.0 - eccentricity)) / (magic * sqrt_magic) * math.pi)
    )
    delta_longitude = (
        delta_longitude * 180.0 / (a / sqrt_magic * math.cos(latitude / 180.0 * math.pi) * math.pi)
    )
    return longitude + delta_longitude, latitude + delta_latitude


async def _resolve_with_amap(
    *,
    tools: Sequence[Any],
    queries: tuple[str, ...],
    destination: str,
) -> ItineraryCoordinate | None:
    geo_tool = next(
        (tool for tool in tools if getattr(tool, "name", "").endswith("maps_geo")),
        None,
    )
    if geo_tool is None:
        return None

    for query in queries:
        try:
            result = await geo_tool.ainvoke(
                {
                    "address": query,
                    "city": destination,
                }
            )
            payload = json.loads(_tool_result_text(result))
        except Exception as exc:  # noqa: BLE001 - MCP transports raise provider-specific errors.
            logger.debug(
                "itinerary_preview.geocode_failed",
                extra={"error_type": type(exc).__name__},
            )
            continue
        items = payload.get("return", []) if isinstance(payload, dict) else []
        if not items:
            continue
        location = items[0].get("location")
        if not isinstance(location, str) or "," not in location:
            continue
        try:
            raw_longitude, raw_latitude = (float(value) for value in location.split(",", 1))
        except ValueError:
            continue
        return ItineraryCoordinate(
            latitude=raw_latitude,
            longitude=raw_longitude,
        )
    return None


async def build_itinerary_preview(
    *,
    plan: TravelPlan,
    destination: str,
    travelers: int | None,
    budget: Decimal | None,
    warnings: tuple[ValidationIssue, ...],
    places_provider: PlacesProvider | None,
    geocoding_tools: Sequence[Any] = (),
) -> ItineraryPreviewArtifact:
    stops = [
        (day.day_number, order, activity)
        for day in plan.days
        for order, activity in enumerate(day.activities, start=1)
    ]
    coordinates: dict[str, ItineraryCoordinate | None] = {
        f"{day_number}-{order}": None for day_number, order, _activity in stops
    }

    if places_provider is not None or geocoding_tools:
        semaphore = asyncio.Semaphore(PLACE_RESOLUTION_CONCURRENCY)

        async def resolve(
            stop_id: str,
            title: str,
            location: str | None,
        ) -> tuple[str, ItineraryCoordinate | None]:
            queries = _geocoding_queries(title=title, location=location)
            if not queries:
                return stop_id, None

            async with semaphore:
                coordinate = await _resolve_with_amap(
                    tools=geocoding_tools,
                    queries=queries,
                    destination=destination,
                )
                if coordinate is not None:
                    return stop_id, coordinate
                if places_provider is None:
                    return stop_id, None
                try:
                    candidates = await places_provider.search(
                        PlaceQuery(
                            query=f"{queries[0]}, {destination}"[:100],
                            limit=1,
                        ),
                    )
                except (PlacesProviderError, TimeoutError):
                    return stop_id, None
                if not candidates:
                    return stop_id, None
                candidate = candidates[0]
                longitude, latitude = (
                    _wgs84_to_gcj02(
                        candidate.longitude,
                        candidate.latitude,
                    )
                    if candidate.country_code == "CN"
                    else (candidate.longitude, candidate.latitude)
                )
                return stop_id, ItineraryCoordinate(
                    latitude=latitude,
                    longitude=longitude,
                )

        resolvable_stops = [
            (
                f"{day_number}-{order}",
                activity.title,
                activity.location,
            )
            for day_number, order, activity in stops[:MAX_RESOLVED_STOPS]
        ]
        try:
            resolved = await asyncio.wait_for(
                asyncio.gather(
                    *(
                        resolve(stop_id, title, location)
                        for stop_id, title, location in resolvable_stops
                    ),
                ),
                timeout=PLACE_RESOLUTION_TIMEOUT_SECONDS,
            )
        except TimeoutError:
            resolved = []

        for stop_id, coordinate in resolved:
            coordinates[stop_id] = coordinate

    resolved_count = sum(coordinate is not None for coordinate in coordinates.values())
    map_status: Literal["ready", "partial", "unavailable"]
    if resolved_count == 0:
        map_status = "unavailable"
    elif resolved_count == len(coordinates):
        map_status = "ready"
    else:
        map_status = "partial"

    return ItineraryPreviewArtifact(
        map_status=map_status,
        title=plan.title,
        destination=destination,
        currency=plan.currency,
        travelers=travelers,
        budget=budget,
        estimated_total=plan.estimated_total,
        warnings=warnings,
        days=tuple(
            ItineraryDayPreview(
                day_number=day.day_number,
                itinerary_date=(
                    day.itinerary_date.isoformat() if day.itinerary_date is not None else None
                ),
                title=day.title,
                stops=tuple(
                    ItineraryStopPreview(
                        id=f"{day.day_number}-{order}",
                        order=order,
                        time_of_day=activity.time_of_day,
                        title=activity.title,
                        description=activity.description,
                        location_label=activity.location,
                        coordinate=coordinates[f"{day.day_number}-{order}"],
                    )
                    for order, activity in enumerate(day.activities, start=1)
                ),
            )
            for day in plan.days
        ),
    )
