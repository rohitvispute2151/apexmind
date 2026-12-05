from datetime import datetime
from typing import Any
from pydantic import BaseModel, ConfigDict, Field, field_validator


class _OpenF1BaseModel(BaseModel):
    """Base model for normalized OpenF1 entities."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)


class RaceSession(_OpenF1BaseModel):
    session_key: int
    meeting_key: int | None = None
    session_name: str = "Race"
    session_type: str | None = None
    year: int | None = None
    country_key: int | None = None
    country_code: str | None = None
    country_name: str | None = None
    location: str | None = None
    circuit_key: int | None = None
    circuit_short_name: str | None = None
    gmt_offset: str | None = None
    is_cancelled: bool = False
    date_start: datetime | None = None
    date_end: datetime | None = None

    @field_validator("is_cancelled", mode="before")
    @classmethod
    def _cancelled_default(cls, value: Any) -> bool:
        return bool(value) if value is not None else False


class DriverInfo(_OpenF1BaseModel):
    driver_number: int
    full_name: str = "Unknown"
    name_acronym: str = "UNK"
    team_name: str | None = None
    team_colour: str | None = None
    country_code: str | None = None

    @field_validator("full_name", "name_acronym", mode="before")
    @classmethod
    def _default_if_none(cls, value: Any, info: Any) -> str:
        if value is None or value == "":
            return "Unknown" if info.field_name == "full_name" else "UNK"
        return str(value)


class LapData(_OpenF1BaseModel):
    driver_number: int
    lap_number: int
    lap_duration: float | None = None
    duration_sector_1: float | None = None
    duration_sector_2: float | None = None
    duration_sector_3: float | None = None
    is_pit_out_lap: bool = False
    i1_speed: int | None = None
    i2_speed: int | None = None
    st_speed: int | None = None
    date_start: datetime | None = None

    @field_validator("is_pit_out_lap", mode="before")
    @classmethod
    def _bool_default(cls, value: Any) -> bool:
        return bool(value) if value is not None else False


class TyreStint(_OpenF1BaseModel):
    driver_number: int
    stint_number: int = 1
    compound: str = "UNKNOWN"
    lap_start: int = 1
    lap_end: int = 1
    tyre_age_at_start: int = 0

    @field_validator("compound", mode="before")
    @classmethod
    def _normalize_compound(cls, value: Any) -> str:
        if value is None or value == "":
            return "UNKNOWN"
        return str(value).upper()

    @field_validator("stint_number", "lap_start", "lap_end", mode="before")
    @classmethod
    def _int_at_least_one(cls, value: Any) -> int:
        return int(value) if value is not None else 1

    @field_validator("tyre_age_at_start", mode="before")
    @classmethod
    def _int_zero_default(cls, value: Any) -> int:
        return int(value) if value is not None else 0


class PitStop(_OpenF1BaseModel):
    driver_number: int
    lap_number: int = 0
    pit_duration: float | None = None
    date: datetime | None = None

    @field_validator("lap_number", mode="before")
    @classmethod
    def _lap_default(cls, value: Any) -> int:
        return int(value) if value is not None else 0


class RaceControlMessage(_OpenF1BaseModel):
    date: datetime | None = None
    category: str = "Other"
    flag: str | None = None
    scope: str | None = None
    message: str = ""
    lap_number: int | None = None
    driver_number: int | None = None

    @field_validator("category", mode="before")
    @classmethod
    def _category_default(cls, value: Any) -> str:
        return str(value) if value else "Other"

    @field_validator("message", mode="before")
    @classmethod
    def _message_default(cls, value: Any) -> str:
        return str(value) if value is not None else ""


class WeatherSample(_OpenF1BaseModel):
    date: datetime | None = None
    air_temperature: float | None = None
    track_temperature: float | None = None
    humidity: float | None = None
    pressure: float | None = None
    rainfall: int | None = None
    wind_direction: int | None = None
    wind_speed: float | None = None


class SessionResult(_OpenF1BaseModel):
    session_key: int
    meeting_key: int | None = None
    driver_number: int
    position: int | None = None
    duration: float | list[float | None] | None = None
    gap_to_leader: float | int | str | list[float | int | str | None] | None = None
    number_of_laps: int | None = None
    dnf: bool = False
    dns: bool = False
    dsq: bool = False

    @field_validator("dnf", "dns", "dsq", mode="before")
    @classmethod
    def _status_bool_default(cls, value: Any) -> bool:
        return bool(value) if value is not None else False
