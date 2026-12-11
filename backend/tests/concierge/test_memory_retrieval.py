from app.concierge.memory import (
    TravelFacts,
    TravelHistory,
    TravelPreferences,
    TravelProfile,
    build_memory_candidates,
    filter_travel_profile,
)


def test_empty_profile_has_no_memory_candidates() -> None:
    assert build_memory_candidates(TravelProfile()) == ()


def test_memory_candidates_expose_stable_field_ids() -> None:
    profile = TravelProfile(
        preferences=TravelPreferences(
            pace="relaxed",
            interests=("nature", "food"),
        ),
        facts=TravelFacts(
            travelers=2,
            home_city="Shanghai",
        ),
        history=TravelHistory(
            visited_destinations=("Hokkaido",),
        ),
    )

    candidates = build_memory_candidates(profile)

    assert [candidate.id for candidate in candidates] == [
        "fact:home_city",
        "fact:travelers",
        "history:visited_destinations",
        "preference:interests",
        "preference:pace",
    ]


def test_filter_travel_profile_returns_only_selected_fields() -> None:
    profile = TravelProfile(
        preferences=TravelPreferences(
            pace="relaxed",
            interests=("nature",),
        ),
        facts=TravelFacts(
            travelers=2,
        ),
        history=TravelHistory(
            visited_destinations=("Hokkaido",),
        ),
    )

    selected = filter_travel_profile(
        profile,
        selected_ids=(
            "preference:interests",
            "history:visited_destinations",
        ),
    )

    assert selected == {
        "preferences": {
            "interests": ["nature"],
        },
        "facts": {},
        "history": {
            "visited_destinations": ["Hokkaido"],
        },
    }


def test_filter_travel_profile_returns_empty_sections_without_selection() -> None:
    profile = TravelProfile(
        preferences=TravelPreferences(pace="relaxed"),
    )

    assert filter_travel_profile(profile, selected_ids=()) == {
        "preferences": {},
        "facts": {},
        "history": {},
    }
