from dataclasses import dataclass

import httpx
from langchain_core.tools import BaseTool

from app.core.config import Settings, settings
from app.infrastructure.mcp.client import load_concierge_mcp_tools
from app.tools.places import OpenMeteoPlacesProvider
from app.tools.weather import OpenMeteoWeatherProvider


@dataclass(frozen=True)
class TravelToolRuntime:
    http_client: httpx.AsyncClient
    places_provider: OpenMeteoPlacesProvider
    weather_provider: OpenMeteoWeatherProvider
    mcp_tools: tuple[BaseTool, ...]


async def create_travel_tool_runtime(
    config: Settings | None = None,
) -> TravelToolRuntime:
    current_config = config or settings
    http_client = httpx.AsyncClient(
        timeout=current_config.tool_request_timeout,
    )
    places_provider = OpenMeteoPlacesProvider(
        client=http_client,
        request_timeout=current_config.tool_request_timeout,
        max_attempts=current_config.tool_max_attempts,
        retry_base_delay=current_config.tool_retry_base_delay,
        operation_timeout=current_config.tool_timeout,
    )

    weather_provider = OpenMeteoWeatherProvider(
        client=http_client,
        places_provider=places_provider,
        request_timeout=current_config.tool_request_timeout,
        max_attempts=current_config.tool_max_attempts,
        retry_base_delay=current_config.tool_retry_base_delay,
        operation_timeout=current_config.tool_timeout,
    )

    try:
        mcp_tools = await load_concierge_mcp_tools(current_config)
    except BaseException:
        await http_client.aclose()
        raise

    return TravelToolRuntime(
        http_client=http_client,
        places_provider=places_provider,
        weather_provider=weather_provider,
        mcp_tools=mcp_tools,
    )
