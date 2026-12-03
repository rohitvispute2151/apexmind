from pydantic import BaseModel, Field


class FindRaceSessionInput(BaseModel):
    year: int = Field(..., ge=2018, le=2030, description="F1 championship season year")
    grand_prix: str = Field(
        ...,
        min_length=1,
        max_length=150,
        description="Grand Prix name, location, or country (e.g. 'Abu Dhabi')",
    )


class SessionKeyInput(BaseModel):
    session_key: int = Field(..., gt=0, description="OpenF1 session identifier")


class DriverSessionInput(BaseModel):
    session_key: int = Field(..., gt=0, description="OpenF1 session identifier")
    driver_number: int = Field(..., gt=0, le=99, description="F1 driver car number")


TOOL_INPUT_MODELS: dict[str, type[BaseModel]] = {
    "find_race_session": FindRaceSessionInput,
    "get_session_drivers": SessionKeyInput,
    "get_driver_laps": DriverSessionInput,
    "get_stints": DriverSessionInput,
    "get_pit_stops": SessionKeyInput,
    "get_race_control_messages": SessionKeyInput,
    "get_weather": SessionKeyInput,
}
