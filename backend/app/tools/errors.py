from typing import ClassVar

RECOVERABLE_TOOL_ERROR_MESSAGE = (
    "The travel data tool could not complete this request. Do not invent missing travel facts."
)
LOCATION_LOOKUP_GUIDANCE = (
    "No matching place was found. Retry with a canonical local or English "
    "place name, or ask the user to confirm the country. Do not guess coordinates."
)
ATTRACTION_LOOKUP_GUIDANCE = (
    "No matching attractions were found. Broaden the interests or confirm "
    "the destination. Do not invent places or opening information."
)


class RecoverableToolError(Exception):
    """Expected tool failure that may become a safe ToolMessage."""

    public_message: ClassVar[str] = RECOVERABLE_TOOL_ERROR_MESSAGE


class WeatherDataUnavailableError(RecoverableToolError):
    """The weather provider returned no usable forecast data."""


class WeatherLocationNotFoundError(WeatherDataUnavailableError):
    """The weather provider could not resolve the requested destination."""

    public_message = LOCATION_LOOKUP_GUIDANCE


class PlaceDataUnavailableError(RecoverableToolError):
    """The places provider returned no usable location candidates."""

    public_message = LOCATION_LOOKUP_GUIDANCE


class AttractionDataUnavailableError(RecoverableToolError):
    """The attractions provider returned no usable candidates."""

    public_message = ATTRACTION_LOOKUP_GUIDANCE
