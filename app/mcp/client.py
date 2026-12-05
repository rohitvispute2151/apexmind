"""MCP client integration for discovering and calling OpenF1 MCP tools."""

import asyncio
import json
import sys
from collections.abc import Iterable
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Any, TypeVar

import anyio
from mcp import ClientSession, McpError, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import CallToolResult, TextContent, Tool
from pydantic import BaseModel

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.core.resilience import bound_tool_results
from app.mcp.schemas import (
    ToolArgumentValidationError,
    ToolAuthorizationError,
    ToolPermissionPolicy,
)
from app.services.openf1_schemas import (
    DriverInfo,
    LapData,
    PitStop,
    RaceControlMessage,
    RaceSession,
    SessionResult,
    TyreStint,
    WeatherSample,
)

logger = get_logger(__name__)

ModelT = TypeVar("ModelT", bound=BaseModel)


class MCPClientError(Exception):
    """Base error for MCP client operations."""


class MCPConnectionError(MCPClientError):
    """Raised when connecting to or communicating with the MCP server fails."""


class MCPTimeoutError(MCPConnectionError):
    """Raised when an MCP connection, discovery, or tool call exceeds timeout."""


class MCPValidationError(MCPClientError):
    """Raised when a tool name or input arguments fail validation."""


class MCPPermissionError(MCPValidationError):
    """Raised when a tool call violates the configured ToolPermissionPolicy."""


class MCPToolError(MCPClientError):
    """Raised when the MCP server returns a tool execution error."""


class OpenF1MCPClient:
    """Async MCP client that connects to the OpenF1 MCP server, validates inputs, and normalizes outputs."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        server_command: str = sys.executable,
        server_args: list[str] | None = None,
        cwd: str | Path | None = None,
        session: ClientSession | None = None,
        connect_timeout: float | None = None,
        call_timeout: float | None = None,
        permission_policy: ToolPermissionPolicy | None = None,
    ) -> None:
        cfg = settings or get_settings()
        self._server_params = StdioServerParameters(
            command=server_command,
            args=server_args or ["-m", "app.mcp.server"],
            cwd=str(cwd) if cwd is not None else None,
        )
        self._external_session = session
        self._session: ClientSession | None = session
        self._exit_stack: AsyncExitStack | None = None
        self._discovered_tools: dict[str, Tool] = {}
        self._connect_timeout = (
            connect_timeout
            if connect_timeout is not None
            else cfg.mcp_connect_timeout_seconds
        )
        self._call_timeout = (
            call_timeout if call_timeout is not None else cfg.mcp_call_timeout_seconds
        )
        self._permission_policy = permission_policy or ToolPermissionPolicy(
            max_result_items=cfg.tool_default_limit,
            max_response_bytes=cfg.tool_max_response_bytes,
        )

    def set_allowed_tools(self, allowed_tools: Iterable[str]) -> None:
        """Restrict tool calls on this client instance to the given allowlist."""
        self._permission_policy = ToolPermissionPolicy(
            allowed_tools=frozenset(allowed_tools),
            read_only=self._permission_policy.read_only,
            max_result_items=self._permission_policy.max_result_items,
            max_response_bytes=self._permission_policy.max_response_bytes,
        )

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
            async def _open_and_init() -> ClientSession:
                assert self._exit_stack is not None
                read_stream, write_stream = await self._exit_stack.enter_async_context(
                    stdio_client(self._server_params)
                )
                session = await self._exit_stack.enter_async_context(
                    ClientSession(read_stream, write_stream)
                )
                await session.initialize()
                return session

            self._session = await asyncio.wait_for(
                _open_and_init(), timeout=self._connect_timeout
            )
        except (TimeoutError, asyncio.TimeoutError) as exc:
            await self.close()
            raise MCPTimeoutError(
                f"Timed out connecting to OpenF1 MCP server after {self._connect_timeout:.1f}s"
            ) from exc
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
            result = await asyncio.wait_for(
                session.list_tools(), timeout=self._connect_timeout
            )
        except (TimeoutError, asyncio.TimeoutError) as exc:
            raise MCPTimeoutError(
                f"Timed out discovering MCP tools after {self._connect_timeout:.1f}s"
            ) from exc
        except (McpError, OSError, anyio.ClosedResourceError) as exc:
            raise MCPConnectionError(f"Failed to list MCP tools: {exc}") from exc

        self._discovered_tools = {tool.name: tool for tool in result.tools}
        logger.info("Discovered MCP tools", extra={"path": ",".join(self._discovered_tools)})
        return result.tools

    def validate_tool_arguments(
        self, tool_name: str, arguments: dict[str, Any]
    ) -> dict[str, Any]:
        """Authorize tool execution and validate arguments against Pydantic schemas."""
        try:
            return self._permission_policy.validate_and_authorize(tool_name, arguments)
        except ToolAuthorizationError as exc:
            raise MCPPermissionError(str(exc)) from exc
        except ToolArgumentValidationError as exc:
            raise MCPValidationError(str(exc)) from exc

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
            result = await asyncio.wait_for(
                session.call_tool(tool_name, validated_args),
                timeout=self._call_timeout,
            )
        except MCPClientError:
            raise
        except (TimeoutError, asyncio.TimeoutError) as exc:
            raise MCPTimeoutError(
                f"MCP tool '{tool_name}' timed out after {self._call_timeout:.1f}s"
            ) from exc
        except (McpError, OSError, anyio.ClosedResourceError) as exc:
            raise MCPConnectionError(
                f"MCP connection error calling '{tool_name}': {exc}"
            ) from exc

        payload = self._extract_payload(result)
        if isinstance(payload, list):
            bounded, truncated = bound_tool_results(
                payload,
                limit=self._permission_policy.max_result_items,
                offset=0,
                max_bytes=self._permission_policy.max_response_bytes,
            )
            if truncated:
                logger.warning(
                    "Client capped oversized MCP tool response",
                    extra={"path": tool_name},
                )
            return bounded
        return payload

    async def find_race_session(self, year: int, grand_prix: str) -> RaceSession:
        payload = await self.call_tool(
            "find_race_session", {"year": year, "grand_prix": grand_prix}
        )
        return RaceSession.model_validate(payload)

    async def get_session_drivers(
        self, session_key: int, *, limit: int | None = None, offset: int = 0
    ) -> list[DriverInfo]:
        args: dict[str, Any] = {"session_key": session_key, "offset": offset}
        if limit is not None:
            args["limit"] = limit
        payload = await self.call_tool("get_session_drivers", args)
        return [DriverInfo.model_validate(row) for row in payload]

    async def get_driver_laps(
        self,
        session_key: int,
        driver_number: int,
        *,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[LapData]:
        args: dict[str, Any] = {
            "session_key": session_key,
            "driver_number": driver_number,
            "offset": offset,
        }
        if limit is not None:
            args["limit"] = limit
        payload = await self.call_tool("get_driver_laps", args)
        return [LapData.model_validate(row) for row in payload]

    async def get_stints(
        self,
        session_key: int,
        driver_number: int,
        *,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[TyreStint]:
        args: dict[str, Any] = {
            "session_key": session_key,
            "driver_number": driver_number,
            "offset": offset,
        }
        if limit is not None:
            args["limit"] = limit
        payload = await self.call_tool("get_stints", args)
        return [TyreStint.model_validate(row) for row in payload]

    async def get_pit_stops(
        self, session_key: int, *, limit: int | None = None, offset: int = 0
    ) -> list[PitStop]:
        args: dict[str, Any] = {"session_key": session_key, "offset": offset}
        if limit is not None:
            args["limit"] = limit
        payload = await self.call_tool("get_pit_stops", args)
        return [PitStop.model_validate(row) for row in payload]

    async def get_race_control_messages(
        self, session_key: int, *, limit: int | None = None, offset: int = 0
    ) -> list[RaceControlMessage]:
        args: dict[str, Any] = {"session_key": session_key, "offset": offset}
        if limit is not None:
            args["limit"] = limit
        payload = await self.call_tool("get_race_control_messages", args)
        return [RaceControlMessage.model_validate(row) for row in payload]

    async def get_weather(
        self, session_key: int, *, limit: int | None = None, offset: int = 0
    ) -> list[WeatherSample]:
        args: dict[str, Any] = {"session_key": session_key, "offset": offset}
        if limit is not None:
            args["limit"] = limit
        payload = await self.call_tool("get_weather", args)
        return [WeatherSample.model_validate(row) for row in payload]

    async def get_session_results(
        self,
        session_key: int,
        *,
        max_position: int | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[SessionResult]:
        args: dict[str, Any] = {"session_key": session_key, "offset": offset}
        if max_position is not None:
            args["max_position"] = max_position
        if limit is not None:
            args["limit"] = limit
        payload = await self.call_tool("get_session_results", args)
        return [SessionResult.model_validate(row) for row in payload]
