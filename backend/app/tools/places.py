import asyncio
import json
from datetime import UTC, datetime
from typing import Annotated, Protocol, runtime_checkable

import httpx
from langchain.tools import ToolRuntime
from langchain_core.tools import tool
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
)

from app.tools.errors import (
    PlaceDataUnavailableError,
    RecoverableToolError,
)

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
RETRYABLE_STATUS_CODES = frozenset({408, 429, 500, 502, 503, 504})
SOURCE_NAME = "open-meteo"


class PlacesProviderError(Exception):
    """The places provider request or response violated the infrastructure contract."""


class PlaceQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=100)
    country_code: str | None = Field(
        default=None,
        pattern=r"^[A-Z]{2}$",
    )
    limit: int = Field(default=5, ge=1, le=10)

    @field_validator("query", mode="before")
    @classmethod
    def normalize_query(cls, value: object) -> object:
        if isinstance(value, str):
            return " ".join(value.split())
        return value

    @field_validator("country_code", mode="before")
    @classmethod
    def normalize_country_code(cls, value: object) -> object:
        if isinstance(value, str):
            normalized = value.strip().upper()
            return normalized or None
        return value


class PlaceCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    country_code: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    country: str | None = Field(default=None, max_length=120)
    admin1: str | None = Field(default=None, max_length=120)
    admin2: str | None = Field(default=None, max_length=120)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    timezone: str = Field(min_length=1, max_length=64)
    source: str = Field(min_length=1, max_length=100)
    observed_at: datetime


@runtime_checkable
class PlacesProvider(Protocol):
    async def search(self, query: PlaceQuery) -> tuple[PlaceCandidate, ...]: ...


@runtime_checkable
class PlacesToolRuntimeContext(Protocol):
    places_provider: PlacesProvider | None


class _GeocodingResult(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    country: str | None = Field(default=None, max_length=120)
    country_code: str | None = Field(default=None, max_length=2)
    admin1: str | None = Field(default=None, max_length=120)
    admin2: str | None = Field(default=None, max_length=120)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    timezone: str | None = Field(default=None, max_length=64)


class _GeocodingResponse(BaseModel):
    results: list[_GeocodingResult] = Field(default_factory=list)


class OpenMeteoPlacesProvider:
    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        request_timeout: float,
        max_attempts: int = 3,
        retry_base_delay: float = 0.2,
        operation_timeout: float = 25.0,
    ) -> None:
        if request_timeout <= 0:
            raise ValueError("request_timeout must be greater than 0")
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        if retry_base_delay < 0:
            raise ValueError("retry_base_delay must not be negative")
        if operation_timeout <= 0:
            raise ValueError("operation_timeout must be greater than 0")

        self._client = client
        self._request_timeout = request_timeout
        self._max_attempts = max_attempts
        self._retry_base_delay = retry_base_delay
        self._operation_timeout = operation_timeout

    async def search(self, query: PlaceQuery) -> tuple[PlaceCandidate, ...]:
        try:
            async with asyncio.timeout(self._operation_timeout):
                payload = await self._get_json(
                    GEOCODING_URL,
                    params={
                        "name": query.query,
                        "count": 10 if query.country_code else query.limit,
                        "language": "zh",
                        "format": "json",
                    },
                )
        except TimeoutError as exc:
            raise PlacesProviderError("Open-Meteo geocoding timed out") from exc

        try:
            response = _GeocodingResponse.model_validate(payload)
        except ValidationError as exc:
            raise PlacesProviderError("Open-Meteo geocoding response is invalid") from exc

        observed_at = datetime.now(UTC)
        candidates = tuple(
            PlaceCandidate(
                name=result.name,
                country=result.country,
                country_code=result.country_code,
                admin1=result.admin1,
                admin2=result.admin2,
                latitude=result.latitude,
                longitude=result.longitude,
                timezone=result.timezone or "UTC",
                source=SOURCE_NAME,
                observed_at=observed_at,
            )
            for result in response.results
        )

        if query.country_code is not None:
            candidates = tuple(
                candidate
                for candidate in candidates
                if candidate.country_code == query.country_code
            )

        return candidates[: query.limit]

    async def _get_json(
        self,
        url: str,
        *,
        params: dict[str, str | int],
    ) -> dict[str, object]:
        for attempt in range(1, self._max_attempts + 1):
            try:
                async with asyncio.timeout(self._request_timeout):
                    response = await self._client.get(url, params=params)
                    response.raise_for_status()
                    payload = response.json()

                if not isinstance(payload, dict):
                    raise PlacesProviderError("Open-Meteo geocoding response must be a JSON object")
                return payload
            except (TimeoutError, httpx.TimeoutException) as exc:
                if attempt >= self._max_attempts:
                    raise PlacesProviderError("Open-Meteo geocoding request timed out") from exc
            except httpx.HTTPStatusError as exc:
                if (
                    exc.response.status_code not in RETRYABLE_STATUS_CODES
                    or attempt >= self._max_attempts
                ):
                    raise PlacesProviderError(
                        "Open-Meteo geocoding returned a non-retryable error"
                    ) from exc
            except httpx.RequestError as exc:
                if attempt >= self._max_attempts:
                    raise PlacesProviderError("Open-Meteo geocoding request failed") from exc
            except ValueError as exc:
                raise PlacesProviderError("Open-Meteo geocoding returned invalid JSON") from exc

            await asyncio.sleep(self._retry_base_delay * (2 ** (attempt - 1)))

        raise AssertionError("Unreachable retry state")


@tool
async def search_places(
    query: Annotated[
        str,
        Field(min_length=1, max_length=100),
    ],
    runtime: ToolRuntime[PlacesToolRuntimeContext],
    country_code: Annotated[
        str | None,
        Field(pattern=r"^[A-Z]{2}$"),
    ] = None,
) -> str:
    """Find canonical location candidates by city or place name."""
    provider = runtime.context.places_provider

    if provider is None:
        raise RecoverableToolError("Places provider is not configured")

    candidates = await provider.search(
        PlaceQuery(
            query=query,
            country_code=country_code,
        )
    )
    if not candidates:
        raise PlaceDataUnavailableError()

    return json.dumps(
        [candidate.model_dump(mode="json") for candidate in candidates],
        ensure_ascii=False,
        separators=(",", ":"),
    )
