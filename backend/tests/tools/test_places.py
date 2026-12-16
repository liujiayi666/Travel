import json
from datetime import UTC, datetime

import httpx
import pytest
from langchain_core.messages import HumanMessage, ToolMessage
from langgraph.runtime import Runtime
from langgraph.store.memory import InMemoryStore
from pydantic import BaseModel

from app.agents.concierge.context import ConciergeContext
from app.agents.concierge.state import ConciergeState
from app.tools.errors import PlaceDataUnavailableError
from app.tools.places import (
    OpenMeteoPlacesProvider,
    PlaceCandidate,
    PlaceQuery,
    PlacesProviderError,
    search_places,
)
from tests.concierge.support import invoke_respond_agent as respond
from tests.concierge.test_function_calling import ScriptedToolCallingChatModel
from tests.concierge.test_graph import DEFAULT_USER_ID


class FakePlacesProvider:
    def __init__(self, candidates: tuple[PlaceCandidate, ...]) -> None:
        self.candidates = candidates
        self.queries: list[PlaceQuery] = []

    async def search(self, query: PlaceQuery) -> tuple[PlaceCandidate, ...]:
        self.queries.append(query)
        return self.candidates


def make_candidate() -> PlaceCandidate:
    return PlaceCandidate(
        name="福冈市",
        country="日本",
        country_code="JP",
        admin1="福冈县",
        latitude=33.59,
        longitude=130.4,
        timezone="Asia/Tokyo",
        source="fake-places",
        observed_at=datetime(
            2026,
            12,
            14,
            tzinfo=UTC,
        ),
    )


@pytest.mark.anyio
async def test_open_meteo_places_provider_maps_candidates() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "name": "Fukuoka",
                        "country": "Japan",
                        "admin1": "Fukuoka",
                        "latitude": 33.59,
                        "longitude": 130.4,
                        "timezone": "Asia/Tokyo",
                    }
                ]
            },
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as client:
        provider = OpenMeteoPlacesProvider(
            client=client,
            request_timeout=2.0,
        )
        candidates = await provider.search(
            PlaceQuery(query="  Fukuoka  ", limit=3),
        )

    assert len(requests) == 1
    assert requests[0].url.params["name"] == "Fukuoka"
    assert requests[0].url.params["count"] == "3"
    assert candidates[0].name == "Fukuoka"
    assert candidates[0].timezone == "Asia/Tokyo"
    assert candidates[0].source == "open-meteo"


@pytest.mark.anyio
async def test_open_meteo_places_provider_rejects_malformed_response() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "name": "Fukuoka",
                        "latitude": "invalid",
                        "longitude": 130.4,
                    }
                ]
            },
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as client:
        provider = OpenMeteoPlacesProvider(
            client=client,
            request_timeout=2.0,
        )

        with pytest.raises(PlacesProviderError):
            await provider.search(PlaceQuery(query="Fukuoka"))


@pytest.mark.anyio
async def test_open_meteo_places_provider_filters_by_country_code() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "name": "巴黎",
                        "country": "法国",
                        "country_code": "FR",
                        "admin1": "法兰西岛",
                        "latitude": 48.85,
                        "longitude": 2.35,
                        "timezone": "Europe/Paris",
                    },
                    {
                        "name": "Paris",
                        "country": "United States",
                        "country_code": "US",
                        "admin1": "Kentucky",
                        "latitude": 38.21,
                        "longitude": -84.25,
                        "timezone": "America/New_York",
                    },
                ]
            },
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as client:
        provider = OpenMeteoPlacesProvider(
            client=client,
            request_timeout=2.0,
        )
        candidates = await provider.search(
            PlaceQuery(
                query="Paris",
                country_code="FR",
            )
        )

    assert [candidate.name for candidate in candidates] == ["巴黎"]
    assert candidates[0].country_code == "FR"


def test_search_places_schema_excludes_runtime_dependencies() -> None:
    schema_type = search_places.tool_call_schema
    assert isinstance(schema_type, type)
    assert issubclass(schema_type, BaseModel)

    schema = schema_type.model_json_schema()
    assert set(schema["properties"]) == {
        "query",
        "country_code",
    }
    assert "runtime" not in schema["properties"]
    assert "places_provider" not in schema["properties"]


@pytest.mark.anyio
async def test_search_places_tool_uses_injected_provider() -> None:
    provider = FakePlacesProvider((make_candidate(),))
    model = ScriptedToolCallingChatModel(
        tool_name="search_places",
        tool_args={
            "query": "Fukuoka",
            "country_code": "JP",
        },
        final_text="我找到了日本福冈市。",
    )
    context = ConciergeContext(
        chat_model=model,
        user_id=DEFAULT_USER_ID,
        memory_extraction_enabled=False,
        memory_retrieval_enabled=False,
        context_compression_enabled=False,
        places_provider=provider,
    )
    state: ConciergeState = {
        "messages": [HumanMessage(content="帮我确认福冈在哪里。")],
    }

    update = await respond(
        state,
        Runtime(context=context, store=InMemoryStore()),
        tools=(search_places,),
    )

    tool_messages = [message for message in update["messages"] if isinstance(message, ToolMessage)]
    assert len(tool_messages) == 1
    assert tool_messages[0].status == "success"
    assert provider.queries == [
        PlaceQuery(
            query="Fukuoka",
            country_code="JP",
        )
    ]

    payload = json.loads(str(tool_messages[0].content))
    assert payload[0]["name"] == "福冈市"
    assert payload[0]["latitude"] == 33.59


@pytest.mark.anyio
async def test_search_places_tool_maps_empty_result_to_recoverable_error() -> None:
    provider = FakePlacesProvider(())
    model = ScriptedToolCallingChatModel(
        tool_name="search_places",
        tool_args={"query": "不存在"},
        final_text="没有找到匹配的地点。",
    )
    context = ConciergeContext(
        chat_model=model,
        user_id=DEFAULT_USER_ID,
        memory_extraction_enabled=False,
        memory_retrieval_enabled=False,
        context_compression_enabled=False,
        places_provider=provider,
    )
    state: ConciergeState = {
        "messages": [HumanMessage(content="查一下不存在。")],
    }

    update = await respond(
        state,
        Runtime(context=context, store=InMemoryStore()),
        tools=(search_places,),
    )

    tool_message = next(
        message for message in update["messages"] if isinstance(message, ToolMessage)
    )
    assert tool_message.status == "error"
    assert tool_message.content == PlaceDataUnavailableError.public_message
    assert "canonical" in str(tool_message.content)
    assert update["messages"][-1].content == "没有找到匹配的地点。"
