from collections.abc import Iterable, Mapping
from types import MappingProxyType

from langchain_core.tools import BaseTool


# input
# tools = [
#     SearchTool(name="search"),
#     WeatherTool(name="weather"),
# ]
# output:
# {
#     "search": SearchTool(...),
#     "weather": WeatherTool(...),
# }
def index_tools(tools: Iterable[BaseTool]) -> Mapping[str, BaseTool]:
    indexed: dict[str, BaseTool] = {}

    for tool in tools:
        if tool.name in indexed:
            raise ValueError(f"duplicate tool: {tool.name}")
        indexed[tool.name] = tool

    return MappingProxyType(indexed)
