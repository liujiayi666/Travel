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
    dataset_version: Literal["v1"] = "v1"
    places: list[Place]


PLACES: tuple[Place, ...] = (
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
    Place(
        name="晓风书屋",
        category="bookstore",
        indoor=True,
        summary="适合安静休息和阅读的本地书店。",
    ),
)

server = MCPServer(
    name="travel-places", title="Travel Places", description="提供确定性的旅行地点检索数据。"
)


@server.tool(title="Search Places", structured_output=True)
def search_places(
    destination: Annotated[str, Field(min_length=1, max_length=199)],
    interests: Annotated[list[str] | None, Field(max_length=8)] = None,
) -> PlaceSearchOutput:
    """搜索指定目的地中符合兴趣的旅行地点。"""

    normalized_destination = " ".join(destination.split())

    if not normalized_destination:
        raise ValueError("destination must not be blank")

    normalized_interests = [
        interest.strip().casefold() for interest in interests or [] if interest.strip()
    ]

    if normalized_destination == "杭州":
        candidates = PLACES
    else:
        candidates = ()

    if not normalized_interests:
        matches = candidates
    else:
        matches = [
            place
            for place in candidates
            if place.category in normalized_interests
            or ("indoor" in normalized_interests and place.indoor)
        ]
    return PlaceSearchOutput(
        destination=normalized_destination,
        interests=normalized_interests,
        places=list(matches),
    )


if __name__ == "__main__":
    server.run(transport="stdio")
