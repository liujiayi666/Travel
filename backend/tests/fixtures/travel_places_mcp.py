from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from pydantic import BaseModel, Field

type PlaceCategory = Literal["museum", "gallery", "bookstore", "market"]


class Place(BaseModel):
    name: str
    category: PlaceCategory
    indoor: bool
    summary: str


class PlaceSearchOutput(BaseModel):
    destination: str
    interests: list[str]
    places: list[Place]


PLACES = (
    Place(
        name="浙江省博物馆",
        category="museum",
        indoor=True,
        summary="适合雨天参观，包含浙江历史文化展览。",
    ),
    Place(
        name="中国丝绸博物馆",
        category="museum",
        indoor=True,
        summary="室内展馆，适合对服饰和纺织品感兴趣的人。",
    ),
)

server = MCPServer(
    name="travel-places-test",
    title="Travel Places Test Fixture",
)


@server.tool(title="Search Places", structured_output=True)
def search_places(
    destination: Annotated[str, Field(min_length=1, max_length=199)],
    interests: Annotated[list[str] | None, Field(max_length=8)] = None,
) -> PlaceSearchOutput:
    """搜索指定目的地中符合兴趣的测试地点。"""

    normalized_interests = [
        interest.strip().casefold() for interest in interests or [] if interest.strip()
    ]
    candidates = PLACES if destination == "杭州" else ()
    matches = [
        place
        for place in candidates
        if not normalized_interests
        or place.category in normalized_interests
        or ("indoor" in normalized_interests and place.indoor)
    ]
    return PlaceSearchOutput(
        destination=destination,
        interests=normalized_interests,
        places=list(matches),
    )


if __name__ == "__main__":
    server.run(transport="stdio")
