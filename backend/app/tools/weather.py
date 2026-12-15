import asyncio
from datetime import UTC, date, datetime
from typing import Annotated, Protocol, Self, runtime_checkable

import httpx
from langchain.tools import ToolRuntime
from langchain_core.tools import tool
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

from app.tools.errors import (
    RecoverableToolError,
    WeatherDataUnavailableError,
    WeatherLocationNotFoundError,
)
from app.tools.places import (
    PlaceQuery,
    PlacesProvider,
    PlacesProviderError,
)

MAX_FORECAST_DAYS = 7
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
SOURCE_NAME = "open-meteo"
RETRYABLE_STATUS_CODES = frozenset({408, 429, 500, 502, 503, 504})


class WeatherProviderError(Exception):
    """The provider request or response violated the infrastructure contract."""


class WeatherQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    destination: str = Field(min_length=1, max_length=100)
    country_code: str | None = Field(
        default=None,
        pattern=r"^[A-Z]{2}$",
    )
    start_date: date
    end_date: date

    @field_validator("destination", mode="before")
    @classmethod
    def normalize_destination(cls, value: object) -> object:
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

    @model_validator(mode="after")
    def validate_range(self) -> Self:
        if self.start_date > self.end_date:
            raise ValueError("start_date must not be after end_date")

        inclusive_days = (self.end_date - self.start_date).days + 1
        if inclusive_days > MAX_FORECAST_DAYS:
            raise ValueError(f"weather range cannot exceed {MAX_FORECAST_DAYS} days")

        return self


class WeatherLocation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    country: str | None = Field(default=None, max_length=120)
    timezone: str = Field(min_length=1, max_length=64)


class WeatherDay(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: date
    temperature_min_c: float = Field(ge=-100, le=70)
    temperature_max_c: float = Field(ge=-100, le=70)
    precipitation_probability_max: int | None = Field(
        default=None,
        ge=0,
        le=100,
    )


class WeatherForecast(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location: WeatherLocation
    days: list[WeatherDay] = Field(
        min_length=1,
        max_length=MAX_FORECAST_DAYS,
    )
    source: str = Field(min_length=1, max_length=100)
    observed_at: datetime


@runtime_checkable
class WeatherProvider(Protocol):
    async def get_daily_forecast(
        self,
        query: WeatherQuery,
    ) -> WeatherForecast: ...


@runtime_checkable
class WeatherToolRuntimeContext(Protocol):
    weather_provider: WeatherProvider | None


class _OpenMeteoDaily(BaseModel):
    time: list[date]
    temperature_2m_min: list[float]
    temperature_2m_max: list[float]
    precipitation_probability_max: list[int | None] | None = None


class _OpenMeteoForecast(BaseModel):
    timezone: str
    daily: _OpenMeteoDaily


class OpenMeteoWeatherProvider:
    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        places_provider: PlacesProvider,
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
        self._places_provider = places_provider
        self._request_timeout = request_timeout
        self._max_attempts = max_attempts
        self._retry_base_delay = retry_base_delay
        self._operation_timeout = operation_timeout

    async def get_daily_forecast(
        self,
        query: WeatherQuery,
    ) -> WeatherForecast:
        try:
            async with asyncio.timeout(self._operation_timeout):
                return await self._get_daily_forecast(query)
        except TimeoutError as exc:
            raise WeatherProviderError("Open-Meteo operation timed out") from exc

    async def _get_daily_forecast(
        self,
        query: WeatherQuery,
    ) -> WeatherForecast:
        try:
            places = await self._places_provider.search(
                PlaceQuery(
                    query=query.destination,
                    country_code=query.country_code,
                    limit=1,
                )
            )
        except PlacesProviderError as exc:
            raise WeatherProviderError("Weather location lookup failed") from exc
        if not places:
            raise WeatherLocationNotFoundError()
        location = places[0]

        forecast_payload = await self._get_json(
            FORECAST_URL,
            params={
                "latitude": location.latitude,
                "longitude": location.longitude,
                "daily": ("temperature_2m_max,temperature_2m_min,precipitation_probability_max"),
                "timezone": "auto",
                "start_date": query.start_date.isoformat(),
                "end_date": query.end_date.isoformat(),
            },
        )
        try:
            forecast = _OpenMeteoForecast.model_validate(
                forecast_payload,
            )
        except ValidationError as exc:
            raise WeatherProviderError("Open-Meteo forecast response is invalid") from exc

        daily = forecast.daily
        if not daily.time:
            raise WeatherDataUnavailableError()

        expected_length = len(daily.time)
        precipitation = daily.precipitation_probability_max
        if precipitation is None:
            precipitation = [None] * expected_length
        if not (
            len(daily.temperature_2m_min)
            == len(daily.temperature_2m_max)
            == len(precipitation)
            == expected_length
        ):
            raise WeatherProviderError("Open-Meteo forecast series have inconsistent lengths")

        days = [
            WeatherDay(
                date=day,
                temperature_min_c=minimum,
                temperature_max_c=maximum,
                precipitation_probability_max=rain_probability,
            )
            for day, minimum, maximum, rain_probability in zip(
                daily.time,
                daily.temperature_2m_min,
                daily.temperature_2m_max,
                precipitation,
                strict=True,
            )
        ]

        return WeatherForecast(
            location=WeatherLocation(
                name=location.name,
                country=location.country,
                timezone=forecast.timezone,
            ),
            days=days,
            source=SOURCE_NAME,
            observed_at=datetime.now(UTC),
        )

    async def _get_json(
        self,
        url: str,
        *,
        params: dict[str, str | float],
    ) -> dict[str, object]:
        for attempt in range(1, self._max_attempts + 1):
            try:
                async with asyncio.timeout(self._request_timeout):
                    response = await self._client.get(url, params=params)
                    response.raise_for_status()
                    payload = response.json()

                if not isinstance(payload, dict):
                    raise WeatherProviderError("Open-Meteo response must be a JSON object")
                return payload
            except (TimeoutError, httpx.TimeoutException) as exc:
                if attempt >= self._max_attempts:
                    raise WeatherProviderError("Open-Meteo request timed out") from exc
            except httpx.HTTPStatusError as exc:
                if (
                    exc.response.status_code not in RETRYABLE_STATUS_CODES
                    or attempt >= self._max_attempts
                ):
                    raise WeatherProviderError("Open-Meteo returned a non-retryable error") from exc
            except httpx.RequestError as exc:
                if attempt >= self._max_attempts:
                    raise WeatherProviderError("Open-Meteo request failed") from exc
            except ValueError as exc:
                raise WeatherProviderError("Open-Meteo returned invalid JSON") from exc

            await asyncio.sleep(self._retry_base_delay * (2 ** (attempt - 1)))

        raise AssertionError("Unreachable retry state")


@tool
async def get_weather_forecast(
    destination: Annotated[
        str,
        Field(min_length=1, max_length=100),
    ],
    start_date: date,
    end_date: date,
    runtime: ToolRuntime[WeatherToolRuntimeContext],
    country_code: Annotated[
        str | None,
        Field(pattern=r"^[A-Z]{2}$"),
    ] = None,
) -> str:
    """Get a daily weather forecast for a destination and date range."""
    provider = runtime.context.weather_provider

    if provider is None:
        raise RecoverableToolError("Weather provider is not configured")

    try:
        query = WeatherQuery(
            destination=destination,
            country_code=country_code,
            start_date=start_date,
            end_date=end_date,
        )
    except ValidationError as exc:
        raise RecoverableToolError("Weather query is invalid") from exc

    forecast = await provider.get_daily_forecast(query)
    return forecast.model_dump_json()
