from app.memory.schemas import (
    MemoryCandidate,
    MemoryContext,
    MemoryFieldId,
    TravelProfile,
)


def empty_memory_context() -> MemoryContext:
    return {
        "preferences": {},
        "facts": {},
        "history": {},
    }


def memory_context_has_content(context: MemoryContext) -> bool:
    return any(section for section in context.values())


def build_memory_candidates(
    profile: TravelProfile,
) -> tuple[MemoryCandidate, ...]:
    preferences = profile.preferences
    facts = profile.facts
    history = profile.history
    candidates: list[MemoryCandidate] = []

    if preferences.pace is not None:
        candidates.append(
            MemoryCandidate(
                id="preference:pace",
                section="preferences",
                field="pace",
                value=preferences.pace,
            )
        )

    if preferences.interests:
        candidates.append(
            MemoryCandidate(
                id="preference:interests",
                section="preferences",
                field="interests",
                value=preferences.interests,
            )
        )

    if preferences.transportation:
        candidates.append(
            MemoryCandidate(
                id="preference:transportation",
                section="preferences",
                field="transportation",
                value=preferences.transportation,
            )
        )

    if preferences.accommodation:
        candidates.append(
            MemoryCandidate(
                id="preference:accommodation",
                section="preferences",
                field="accommodation",
                value=preferences.accommodation,
            )
        )

    if facts.travelers is not None:
        candidates.append(
            MemoryCandidate(
                id="fact:travelers",
                section="facts",
                field="travelers",
                value=facts.travelers,
            )
        )

    if facts.home_city is not None:
        candidates.append(
            MemoryCandidate(
                id="fact:home_city",
                section="facts",
                field="home_city",
                value=facts.home_city,
            )
        )

    if facts.dietary_restrictions:
        candidates.append(
            MemoryCandidate(
                id="fact:dietary_restrictions",
                section="facts",
                field="dietary_restrictions",
                value=facts.dietary_restrictions,
            )
        )

    if history.visited_destinations:
        candidates.append(
            MemoryCandidate(
                id="history:visited_destinations",
                section="history",
                field="visited_destinations",
                value=history.visited_destinations,
            )
        )

    return tuple(sorted(candidates, key=lambda candidate: candidate.id))


def filter_travel_profile(
    profile: TravelProfile,
    *,
    selected_ids: tuple[MemoryFieldId, ...],
) -> MemoryContext:
    selected = set(selected_ids)
    result = empty_memory_context()

    for candidate in build_memory_candidates(profile):
        if candidate.id not in selected:
            continue

        value: str | int | list[str]
        if isinstance(candidate.value, tuple):
            value = list(candidate.value)
        else:
            value = candidate.value

        result[candidate.section][candidate.field] = value

    return result
