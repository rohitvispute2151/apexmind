"""Pydantic validation schemas and permission policy for OpenF1 MCP tools."""

from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

DEFAULT_TOOL_RESULT_LIMIT = 200
MAX_TOOL_RESULT_LIMIT = 500
MAX_TOOL_RESPONSE_BYTES = 512_000


class FindRaceSessionInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    year: int = Field(..., ge=2018, le=2030, description="F1 championship season year")
    grand_prix: str = Field(
        ...,
        min_length=1,
        max_length=150,
        description="Grand Prix name, location, or country (e.g. 'Abu Dhabi')",
    )

    @field_validator("grand_prix")
    @classmethod
    def _reject_blank_gp(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("grand_prix must not be empty or whitespace")
        return cleaned


class SessionKeyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_key: int = Field(..., gt=0, description="OpenF1 session identifier")
    limit: int = Field(
        default=DEFAULT_TOOL_RESULT_LIMIT,
        ge=1,
        le=MAX_TOOL_RESULT_LIMIT,
        description="Maximum number of records to return",
    )
    offset: int = Field(
        default=0,
        ge=0,
        description="Number of records to skip before collecting results",
    )


class SessionResultInput(SessionKeyInput):
    model_config = ConfigDict(extra="forbid")

    max_position: int | None = Field(
        default=None,
        ge=1,
        le=30,
        description="Optional maximum finishing position filter (e.g. 3 for podium)",
    )


class DriverSessionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_key: int = Field(..., gt=0, description="OpenF1 session identifier")
    driver_number: int = Field(..., gt=0, le=99, description="F1 driver car number")
    limit: int = Field(
        default=DEFAULT_TOOL_RESULT_LIMIT,
        ge=1,
        le=MAX_TOOL_RESULT_LIMIT,
        description="Maximum number of records to return",
    )
    offset: int = Field(
        default=0,
        ge=0,
        description="Number of records to skip before collecting results",
    )


TOOL_INPUT_MODELS: dict[str, type[BaseModel]] = {
    "find_race_session": FindRaceSessionInput,
    "get_session_drivers": SessionKeyInput,
    "get_driver_laps": DriverSessionInput,
    "get_stints": DriverSessionInput,
    "get_pit_stops": SessionKeyInput,
    "get_race_control_messages": SessionKeyInput,
    "get_weather": SessionKeyInput,
    "get_session_results": SessionResultInput,
}

READ_ONLY_TOOLS: frozenset[str] = frozenset(TOOL_INPUT_MODELS.keys())


class ToolAuthorizationError(Exception):
    """Raised when an agent attempts to invoke a disallowed or unpermitted tool."""


class ToolArgumentValidationError(Exception):
    """Raised when tool arguments fail strict Pydantic validation."""


@dataclass(frozen=True)
class ToolPermissionPolicy:
    """Enforces tool allowlisting, read-only boundaries, Pydantic validation, and size limits."""

    allowed_tools: frozenset[str] = field(default_factory=lambda: READ_ONLY_TOOLS)
    read_only: bool = True
    max_result_items: int = DEFAULT_TOOL_RESULT_LIMIT
    max_response_bytes: int = MAX_TOOL_RESPONSE_BYTES

    def authorize_tool(self, tool_name: str) -> None:
        if tool_name not in TOOL_INPUT_MODELS:
            raise ToolAuthorizationError(f"Unknown or disallowed MCP tool: '{tool_name}'")
        if self.read_only and tool_name not in READ_ONLY_TOOLS:
            raise ToolAuthorizationError(f"Tool '{tool_name}' violates read-only policy")
        if tool_name not in self.allowed_tools:
            raise ToolAuthorizationError(
                f"Tool '{tool_name}' is not permitted by the current execution policy"
            )

    def validate_and_authorize(
        self, tool_name: str, arguments: dict[str, Any]
    ) -> dict[str, Any]:
        """Authorize tool execution and validate arguments against strict Pydantic schemas."""
        self.authorize_tool(tool_name)
        schema_cls = TOOL_INPUT_MODELS[tool_name]
        try:
            validated = schema_cls.model_validate(arguments)
        except ValidationError as exc:
            raise ToolArgumentValidationError(
                f"Invalid arguments for tool '{tool_name}': {exc}"
            ) from exc
        dumped = validated.model_dump()
        if "limit" in dumped and self.max_result_items > 0:
            dumped["limit"] = min(int(dumped["limit"]), self.max_result_items)
        return dumped
