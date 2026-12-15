from datetime import date

import httpx
import pytest
from pydantic import ValidationError

from app.tools.places import OpenMeteoPlacesProvider
from app.tools.weather import (
    OpenMeteoWeatherProvider,
    WeatherDataUnavailableError,
    WeatherProviderError,
    WeatherQuery,
)


def make_query() -> WeatherQuery:
    return WeatherQuery(
        destination="福冈",
        start_date=date(2026, 12, 20),
        end_date=date(2026, 12, 20),
    )


def make_weather_provider(
    client: httpx.AsyncClient,
    *,
    request_timeout: float = 2.0,
    max_attempts: int = 3,
    retry_base_delay: float = 0.2,
) -> OpenMeteoWeatherProvider:
    places_provider = OpenMeteoPlacesProvider(
        client=client,
        request_timeout=request_timeout,
        max_attempts=max_attempts,
        retry_base_delay=retry_base_delay,
    )
    return OpenMeteoWeatherProvider(
        client=client,
        places_provider=places_provider,
        request_timeout=request_timeout,
        max_attempts=max_attempts,
        retry_base_delay=retry_base_delay,
    )


def test_weather_query_normalizes_destination_and_rejects_long_range() -> None:
    query = WeatherQuery(
        destination="  福冈   博多  ",
        start_date=date(2026, 12, 20),
        end_date=date(2026, 12, 26),
    )

    assert query.destination == "福冈 博多"

    with pytest.raises(ValidationError):
        WeatherQuery(
            destination="福冈",
            start_date=date(2026, 12, 20),
            end_date=date(2026, 12, 27),
        )


@pytest.mark.anyio
async def test_open_meteo_provider_maps_domain_models() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)

        if request.url.host == "geocoding-api.open-meteo.com":
            assert request.url.params["name"] == "福冈"
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "name": "福冈",
                            "country": "日本",
                            "latitude": 33.59,
                            "longitude": 130.4,
                            "timezone": "Asia/Tokyo",
                        }
                    ]
                },
            )

        assert request.url.host == "api.open-meteo.com"
        assert request.url.params["latitude"] == "33.59"
        assert request.url.params["longitude"] == "130.4"
        assert request.url.params["start_date"] == "2026-12-20"
        assert request.url.params["end_date"] == "2026-12-20"
        return httpx.Response(
            200,
            json={
                "timezone": "Asia/Tokyo",
                "daily": {
                    "time": ["2026-12-20"],
                    "temperature_2m_min": [6.0],
                    "temperature_2m_max": [13.0],
                    "precipitation_probability_max": [20],
                },
            },
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as client:
        provider = make_weather_provider(client)
        forecast = await provider.get_daily_forecast(make_query())

    assert len(requests) == 2
    assert forecast.location.name == "福冈"
    assert forecast.location.country == "日本"
    assert forecast.location.timezone == "Asia/Tokyo"
    assert forecast.days[0].date == date(2026, 12, 20)
    assert forecast.days[0].temperature_min_c == 6.0
    assert forecast.days[0].temperature_max_c == 13.0
    assert forecast.days[0].precipitation_probability_max == 20
    assert forecast.source == "open-meteo"


@pytest.mark.anyio
async def test_open_meteo_provider_filters_location_by_country_before_forecast() -> None:
    forecasts: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "geocoding-api.open-meteo.com":
            assert request.url.params["count"] == "10"
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "name": "Paris",
                            "country": "United States",
                            "country_code": "US",
                            "latitude": 38.21,
                            "longitude": -84.25,
                            "timezone": "America/New_York",
                        },
                        {
                            "name": "巴黎",
                            "country": "法国",
                            "country_code": "FR",
                            "latitude": 48.85,
                            "longitude": 2.35,
                            "timezone": "Europe/Paris",
                        },
                    ]
                },
            )

        forecasts.append(request)
        return httpx.Response(
            200,
            json={
                "timezone": "Europe/Paris",
                "daily": {
                    "time": ["2026-12-20"],
                    "temperature_2m_min": [4.0],
                    "temperature_2m_max": [9.0],
                    "precipitation_probability_max": [30],
                },
            },
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as client:
        provider = make_weather_provider(client)
        forecast = await provider.get_daily_forecast(
            WeatherQuery(
                destination="Paris",
                country_code="FR",
                start_date=date(2026, 12, 20),
                end_date=date(2026, 12, 20),
            )
        )

    assert forecast.location.name == "巴黎"
    assert forecast.location.country == "法国"
    assert forecasts[0].url.params["latitude"] == "48.85"
    assert forecasts[0].url.params["longitude"] == "2.35"


@pytest.mark.anyio
async def test_open_meteo_provider_maps_missing_location_to_domain_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(200, json={"results": []})

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as client:
        provider = make_weather_provider(client)

        with pytest.raises(WeatherDataUnavailableError):
            await provider.get_daily_forecast(make_query())


@pytest.mark.anyio
async def test_open_meteo_provider_rejects_malformed_response() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "name": "福冈",
                        "latitude": "not-a-number",
                    }
                ]
            },
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as client:
        provider = make_weather_provider(client)

        with pytest.raises(WeatherProviderError):
            await provider.get_daily_forecast(make_query())


@pytest.mark.anyio
async def test_open_meteo_provider_retries_transient_geocoding_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sleeps: list[float] = []
    geocoding_calls = 0
    forecast_calls = 0

    async def fake_sleep(delay: float) -> None:
        sleeps.append(delay)

    monkeypatch.setattr(
        "app.tools.places.asyncio.sleep",
        fake_sleep,
    )

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal geocoding_calls, forecast_calls
        if request.url.host == "geocoding-api.open-meteo.com":
            geocoding_calls += 1
            if geocoding_calls == 1:
                return httpx.Response(503)
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "name": "福冈",
                            "country": "日本",
                            "latitude": 33.59,
                            "longitude": 130.4,
                            "timezone": "Asia/Tokyo",
                        }
                    ]
                },
            )

        forecast_calls += 1
        return httpx.Response(
            200,
            json={
                "timezone": "Asia/Tokyo",
                "daily": {
                    "time": ["2026-12-20"],
                    "temperature_2m_min": [6.0],
                    "temperature_2m_max": [13.0],
                    "precipitation_probability_max": [20],
                },
            },
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as client:
        provider = make_weather_provider(
            client,
            retry_base_delay=0.2,
        )
        forecast = await provider.get_daily_forecast(make_query())

    assert forecast.location.name == "福冈"
    assert geocoding_calls == 2
    assert forecast_calls == 1
    assert sleeps == [0.2]


@pytest.mark.anyio
async def test_open_meteo_provider_retries_forecast_without_repeating_geocoding(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sleeps: list[float] = []
    geocoding_calls = 0
    forecast_calls = 0

    async def fake_sleep(delay: float) -> None:
        sleeps.append(delay)

    monkeypatch.setattr(
        "app.tools.weather.asyncio.sleep",
        fake_sleep,
    )

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal geocoding_calls, forecast_calls
        if request.url.host == "geocoding-api.open-meteo.com":
            geocoding_calls += 1
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "name": "福冈",
                            "country": "日本",
                            "latitude": 33.59,
                            "longitude": 130.4,
                        }
                    ]
                },
            )

        forecast_calls += 1
        if forecast_calls == 1:
            return httpx.Response(429)
        return httpx.Response(
            200,
            json={
                "timezone": "Asia/Tokyo",
                "daily": {
                    "time": ["2026-12-20"],
                    "temperature_2m_min": [6.0],
                    "temperature_2m_max": [13.0],
                    "precipitation_probability_max": [20],
                },
            },
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as client:
        provider = make_weather_provider(
            client,
            retry_base_delay=0.2,
        )
        await provider.get_daily_forecast(make_query())

    assert geocoding_calls == 1
    assert forecast_calls == 2
    assert sleeps == [0.2]


@pytest.mark.anyio
async def test_open_meteo_provider_does_not_retry_non_retryable_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sleeps: list[float] = []
    calls = 0

    async def fake_sleep(delay: float) -> None:
        sleeps.append(delay)

    monkeypatch.setattr(
        "app.tools.places.asyncio.sleep",
        fake_sleep,
    )

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        del request
        calls += 1
        return httpx.Response(400)

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as client:
        provider = make_weather_provider(client)

        with pytest.raises(WeatherProviderError):
            await provider.get_daily_forecast(make_query())

    assert calls == 1
    assert sleeps == []
