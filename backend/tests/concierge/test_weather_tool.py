import json
from datetime import UTC, date, datetime

import pytest
from langchain_core.messages import HumanMessage, ToolMessage
from langgraph.runtime import Runtime
from langgraph.store.memory import InMemoryStore
from pydantic import BaseModel

from app.agents.concierge.context import ConciergeContext
from app.agents.concierge.state import ConciergeState
from app.tools.errors import RECOVERABLE_TOOL_ERROR_MESSAGE
from app.tools.weather import (
    WeatherDataUnavailableError,
    WeatherDay,
    WeatherForecast,
    WeatherLocation,
    WeatherQuery,
    get_weather_forecast,
)
from tests.concierge.support import invoke_respond_agent as respond
from tests.concierge.test_function_calling import ScriptedToolCallingChatModel
from tests.concierge.test_graph import DEFAULT_USER_ID


class FakeWeatherProvider:
    def __init__(self, forecast: WeatherForecast) -> None:
        self.forecast = forecast
        self.queries: list[WeatherQuery] = []

    async def get_daily_forecast(
        self,
        query: WeatherQuery,
    ) -> WeatherForecast:
        self.queries.append(query)
        return self.forecast


class UnavailableWeatherProvider:
    async def get_daily_forecast(
        self,
        query: WeatherQuery,
    ) -> WeatherForecast:
        del query
        raise WeatherDataUnavailableError("upstream returned no location")


def make_forecast() -> WeatherForecast:
    return WeatherForecast(
        location=WeatherLocation(
            name="福冈",
            country="日本",
            timezone="Asia/Tokyo",
        ),
        days=[
            WeatherDay(
                date=date(2026, 12, 20),
                temperature_min_c=6.0,
                temperature_max_c=13.0,
                precipitation_probability_max=20,
            ),
        ],
        source="fake-weather",
        observed_at=datetime(2026, 12, 14, 8, 0, tzinfo=UTC),
    )


def test_weather_tool_schema_excludes_runtime_dependencies() -> None:
    schema_type = get_weather_forecast.tool_call_schema
    assert isinstance(schema_type, type)
    assert issubclass(schema_type, BaseModel)

    schema = schema_type.model_json_schema()
    assert set(schema["properties"]) == {
        "destination",
        "country_code",
        "start_date",
        "end_date",
    }
    assert "runtime" not in schema["properties"]
    assert "weather_provider" not in schema["properties"]


@pytest.mark.anyio
async def test_weather_tool_uses_server_injected_provider() -> None:
    provider = FakeWeatherProvider(make_forecast())
    model = ScriptedToolCallingChatModel(
        tool_name="get_weather_forecast",
        tool_args={
            "destination": "福冈",
            "country_code": "JP",
            "start_date": "2026-12-20",
            "end_date": "2026-12-20",
        },
        final_text="福冈 12 月 20 日约 6 到 13°C，降水概率 20%。",
    )
    context = ConciergeContext(
        chat_model=model,
        user_id=DEFAULT_USER_ID,
        memory_extraction_enabled=False,
        memory_retrieval_enabled=False,
        context_compression_enabled=False,
        weather_provider=provider,
    )
    state: ConciergeState = {
        "messages": [
            HumanMessage(id="user-1", content="福冈 12 月 20 日天气怎么样？"),
        ]
    }

    update = await respond(
        state,
        Runtime(context=context, store=InMemoryStore()),
        tools=(get_weather_forecast,),
    )

    tool_messages = [message for message in update["messages"] if isinstance(message, ToolMessage)]
    assert len(tool_messages) == 1
    assert tool_messages[0].status == "success"
    assert len(provider.queries) == 1
    assert provider.queries[0].model_dump() == {
        "destination": "福冈",
        "country_code": "JP",
        "start_date": date(2026, 12, 20),
        "end_date": date(2026, 12, 20),
    }

    payload = json.loads(str(tool_messages[0].content))
    assert payload["location"]["name"] == "福冈"
    assert payload["days"][0]["temperature_min_c"] == 6.0
    assert payload["source"] == "fake-weather"
    assert update["messages"][-1].content == ("福冈 12 月 20 日约 6 到 13°C，降水概率 20%。")


@pytest.mark.anyio
async def test_weather_tool_without_provider_is_recoverable() -> None:
    model = ScriptedToolCallingChatModel(
        tool_name="get_weather_forecast",
        tool_args={
            "destination": "福冈",
            "start_date": "2026-12-20",
            "end_date": "2026-12-20",
        },
        final_text="天气资料暂时不可用，请稍后再试。",
    )
    context = ConciergeContext(
        chat_model=model,
        user_id=DEFAULT_USER_ID,
        memory_extraction_enabled=False,
        memory_retrieval_enabled=False,
        context_compression_enabled=False,
    )
    state: ConciergeState = {
        "messages": [
            HumanMessage(id="user-1", content="福冈 12 月 20 日天气怎么样？"),
        ]
    }

    update = await respond(
        state,
        Runtime(context=context, store=InMemoryStore()),
        tools=(get_weather_forecast,),
    )

    tool_messages = [message for message in update["messages"] if isinstance(message, ToolMessage)]
    assert len(tool_messages) == 1
    assert tool_messages[0].status == "error"
    assert tool_messages[0].content == RECOVERABLE_TOOL_ERROR_MESSAGE
    assert update["messages"][-1].content == "天气资料暂时不可用，请稍后再试。"


@pytest.mark.anyio
async def test_weather_tool_maps_provider_unavailability_to_safe_error() -> None:
    model = ScriptedToolCallingChatModel(
        tool_name="get_weather_forecast",
        tool_args={
            "destination": "福冈",
            "start_date": "2026-12-20",
            "end_date": "2026-12-20",
        },
        final_text="没有查到福冈的天气预报。",
    )
    context = ConciergeContext(
        chat_model=model,
        user_id=DEFAULT_USER_ID,
        memory_extraction_enabled=False,
        memory_retrieval_enabled=False,
        context_compression_enabled=False,
        weather_provider=UnavailableWeatherProvider(),
    )
    state: ConciergeState = {
        "messages": [
            HumanMessage(id="user-1", content="福冈 12 月 20 日天气怎么样？"),
        ]
    }

    update = await respond(
        state,
        Runtime(context=context, store=InMemoryStore()),
        tools=(get_weather_forecast,),
    )

    tool_messages = [message for message in update["messages"] if isinstance(message, ToolMessage)]
    assert len(tool_messages) == 1
    assert tool_messages[0].status == "error"
    assert tool_messages[0].content == RECOVERABLE_TOOL_ERROR_MESSAGE
    assert "upstream returned no location" not in str(tool_messages[0].content)
    assert update["messages"][-1].content == "没有查到福冈的天气预报。"
