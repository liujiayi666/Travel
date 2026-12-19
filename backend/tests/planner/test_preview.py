import json
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.agents.planner.models import (
    ItineraryActivity,
    ItineraryDay,
    TravelPlan,
)
from app.agents.planner.preview import build_itinerary_preview
from app.tools.places import PlaceCandidate, PlaceQuery


class FakePlacesProvider:
    def __init__(self, *, fail_on: str | None = None) -> None:
        self.fail_on = fail_on

    async def search(self, query: PlaceQuery) -> tuple[PlaceCandidate, ...]:
        if self.fail_on and self.fail_on in query.query:
            return ()
        return (
            PlaceCandidate(
                name=query.query,
                country_code="JP",
                country="Japan",
                latitude=35.0,
                longitude=135.0,
                timezone="Asia/Tokyo",
                source="fake",
                observed_at=datetime.now(UTC),
            ),
        )


class FakeAmapGeoTool:
    name = "amap_maps_geo"

    def __init__(self) -> None:
        self.inputs: list[dict[str, str]] = []

    async def ainvoke(self, value: dict[str, str]) -> str:
        self.inputs.append(value)
        return json.dumps(
            {
                "return": [
                    {
                        "location": "120.1551,30.2741",
                    }
                ]
            }
        )


def make_plan() -> TravelPlan:
    return TravelPlan(
        title="京都三日",
        summary="以寺庙和老街为主。",
        currency="CNY",
        days=(
            ItineraryDay(
                day_number=1,
                title="东山漫步",
                activities=(
                    ItineraryActivity(
                        title="清水寺",
                        description="从清水舞台俯瞰京都。",
                        location="清水寺",
                        time_of_day="morning",
                    ),
                    ItineraryActivity(
                        title="三年坂",
                        description="沿老街步行前往八坂神社。",
                        location="三年坂",
                        time_of_day="afternoon",
                    ),
                ),
            ),
        ),
        cost_items=(),
        estimated_total=Decimal(3200),
    )


@pytest.mark.anyio
async def test_build_itinerary_preview_resolves_stop_coordinates() -> None:
    artifact = await build_itinerary_preview(
        plan=make_plan(),
        destination="京都",
        travelers=2,
        budget=Decimal(5000),
        warnings=(),
        places_provider=FakePlacesProvider(),
    )

    assert artifact.map_status == "ready"
    assert artifact.destination == "京都"
    assert [stop.id for stop in artifact.days[0].stops] == ["1-1", "1-2"]
    assert artifact.days[0].stops[0].coordinate is not None
    assert artifact.days[0].stops[0].coordinate.latitude == 35.0


@pytest.mark.anyio
async def test_build_itinerary_preview_degrades_when_place_resolution_fails() -> None:
    artifact = await build_itinerary_preview(
        plan=make_plan(),
        destination="京都",
        travelers=2,
        budget=None,
        warnings=(),
        places_provider=FakePlacesProvider(fail_on="三年坂"),
    )

    assert artifact.map_status == "partial"
    assert artifact.days[0].stops[0].coordinate is not None
    assert artifact.days[0].stops[1].coordinate is None


@pytest.mark.anyio
async def test_build_itinerary_preview_prefers_amap_mcp_geocoding() -> None:
    geo_tool = FakeAmapGeoTool()
    artifact = await build_itinerary_preview(
        plan=make_plan(),
        destination="杭州",
        travelers=2,
        budget=None,
        warnings=(),
        places_provider=None,
        geocoding_tools=(geo_tool,),
    )

    assert artifact.map_status == "ready"
    assert geo_tool.inputs[0] == {
        "address": "清水寺",
        "city": "杭州",
    }
    coordinate = artifact.days[0].stops[0].coordinate
    assert coordinate is not None
    assert coordinate.longitude == 120.1551
    assert coordinate.latitude == 30.2741
    assert artifact.coordinate_system == "gcj02"
