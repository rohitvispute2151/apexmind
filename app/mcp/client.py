"""MCP client integration for discovering and calling OpenF1 MCP tools."""

import json
import sys
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Any, TypeVar

import anyio
from mcp import ClientSession, McpError, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import CallToolResult, TextContent, Tool
from pydantic import BaseModel, ValidationError

from app.core.logging import get_logger
from app.mcp.schemas import TOOL_INPUT_MODELS
from app.services.openf1_schemas import (
    DriverInfo,
    LapData,
    PitStop,
    RaceControlMessage,
    RaceSession,
    TyreStint,
    WeatherSample,
)

logger = get_logger(__name__)

ModelT = TypeVar("ModelT", bound=BaseModel)


class MCPClientError(Exception):
    """Base error for MCP client operations."""


class MCPConnectionError(MCPClientError):
    """Raised when connecting to or communicating with the MCP server fails."""


class MCPValidationError(MCPClientError):
    """Raised when a tool name or input arguments fail validation."""


class MCPToolError(MCPClientError):
    """Raised when the MCP server returns a tool execution error."""


class OpenF1MCPClient:
    """Async MCP client that connects to the OpenF1 MCP server, validates inputs, and normalizes outputs."""

    def __init__(
        self,
        *,
        server_command: str = sys.executable,
        server_args: list[str] | None = None,
        cwd: str | Path | None = None,
        session: ClientSession | None = None,
    ) -> None:
        self._server_params = StdioServerParameters(
            command=server_command,
            args=server_args or ["-m", "app.mcp.server"],
            cwd=str(cwd) if cwd is not None else None,
        )
        self._external_session = session
        self._session: ClientSession | None = session
        self._exit_stack: AsyncExitStack | None = None
        self._discovered_tools: dict[str, Tool] = {}

    async def __aenter__(self) -> "OpenF1MCPClient":
        await self.connect()
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.close()

    async def connect(self) -> None:
        if self._external_session is not None:
            self._session = self._external_session
            return

        self._exit_stack = AsyncExitStack()
        try:
            read_stream, write_stream = await self._exit_stack.enter_async_context(
                stdio_client(self._server_params)
            )
            session = await self._exit_stack.enter_async_context(
                ClientSession(read_stream, write_stream)
            )
            await session.initialize()
            self._session = session
        except Exception as exc:
            await self.close()
            raise MCPConnectionError(
                f"Failed to connect to OpenF1 MCP server: {exc}"
            ) from exc

    async def close(self) -> None:
        if self._exit_stack is not None:
            await self._exit_stack.aclose()
            self._exit_stack = None
        if self._external_session is None:
            self._session = None

    def _require_session(self) -> ClientSession:
        if self._session is None:
            raise MCPConnectionError("MCP client is not connected")
        return self._session

    async def discover_tools(self) -> list[Tool]:
        """Query the MCP server for available tools and cache their schemas."""
        session = self._require_session()
        try:
            result = await session.list_tools()
        except (McpError, OSError, anyio.ClosedResourceError) as exc:
            raise MCPConnectionError(f"Failed to list MCP tools: {exc}") from exc

        self._discovered_tools = {tool.name: tool for tool in result.tools}
        logger.info("Discovered MCP tools", extra={"path": ",".join(self._discovered_tools)})
        return result.tools

    @staticmethod
    def validate_tool_arguments(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Validate tool name and arguments against registered Pydantic input schemas."""
        schema_cls = TOOL_INPUT_MODELS.get(tool_name)
        if schema_cls is None:
            raise MCPValidationError(f"Unknown or disallowed MCP tool: '{tool_name}'")
        try:
            validated = schema_cls.model_validate(arguments)
        except ValidationError as exc:
            raise MCPValidationError(
                f"Invalid arguments for tool '{tool_name}': {exc}"
            ) from exc
        return validated.model_dump()

    @staticmethod
    def _extract_payload(result: CallToolResult) -> Any:
        if result.isError:
            messages = [
                block.text for block in result.content if isinstance(block, TextContent)
            ]
            raise MCPToolError("; ".join(messages) or "MCP tool returned an error")

        if result.structuredContent is not None:
            structured = result.structuredContent
            if isinstance(structured, dict) and set(structured.keys()) == {"result"}:
                return structured["result"]
            return structured

        text_blocks = [
            block.text for block in result.content if isinstance(block, TextContent)
        ]
        if not text_blocks:
            return []
        if len(text_blocks) == 1:
            return json.loads(text_blocks[0])
        return [json.loads(text) for text in text_blocks]

    async def call_tool(
        self, tool_name: str, arguments: dict[str, Any]
    ) -> Any:
        """Validate arguments, invoke the MCP tool, and return parsed payload."""
        session = self._require_session()
        if self._discovered_tools and tool_name not in self._discovered_tools:
            raise MCPValidationError(
                f"Tool '{tool_name}' was not discovered on the connected MCP server"
            )

        validated_args = self.validate_tool_arguments(tool_name, arguments)
        try:
            result = await session.call_tool(tool_name, validated_args)
        except MCPClientError:
            raise
        except (McpError, OSError, anyio.ClosedResourceError, TimeoutError) as exc:
            raise MCPConnectionError(
                f"MCP connection error calling '{tool_name}': {exc}"
            ) from exc

        return self._extract_payload(result)

    async def find_race_session(self, year: int, grand_prix: str) -> RaceSession:
        payload = await self.call_tool(
            "find_race_session", {"year": year, "grand_prix": grand_prix}
        )
        return RaceSession.model_validate(payload)

    async def get_session_drivers(self, session_key: int) -> list[DriverInfo]:
        payload = await self.call_tool(
            "get_session_drivers", {"session_key": session_key}
        )
        return [DriverInfo.model_validate(row) for row in payload]

    async def get_driver_laps(
        self, session_key: int, driver_number: int
    ) -> list[LapData]:
        payload = await self.call_tool(
            "get_driver_laps",
            {"session_key": session_key, "driver_number": driver_number},
        )
        return [LapData.model_validate(row) for row in payload]

    async def get_stints(
        self, session_key: int, driver_number: int
    ) -> list[TyreStint]:
        payload = await self.call_tool(
            "get_stints",
            {"session_key": session_key, "driver_number": driver_number},
        )
        return [TyreStint.model_validate(row) for row in payload]

    async def get_pit_stops(self, session_key: int) -> list[PitStop]:
        payload = await self.call_tool("get_pit_stops", {"session_key": session_key})
        return [PitStop.model_validate(row) for row in payload]

    async def get_race_control_messages(
        self, session_key: int
    ) -> list[RaceControlMessage]:
        payload = await self.call_tool(
            "get_race_control_messages", {"session_key": session_key}
        )
        return [RaceControlMessage.model_validate(row) for row in payload]

    async def get_weather(self, session_key: int) -> list[WeatherSample]:
        payload = await self.call_tool("get_weather", {"session_key": session_key})
        return [WeatherSample.model_validate(row) for row in payload]
