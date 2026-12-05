"""Independently runnable MCP server exposing OpenF1 operations as tools."""

import argparse
import logging
import sys
from collections.abc import Callable
from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from app.core.resilience import bound_tool_results
from app.mcp.schemas import (
    DEFAULT_TOOL_RESULT_LIMIT,
    MAX_TOOL_RESPONSE_BYTES,
    MAX_TOOL_RESULT_LIMIT,
)
from app.services.openf1 import OpenF1Service

logger = logging.getLogger(__name__)

# MCP stdio servers must never write logs to stdout (stdout carries JSON-RPC).
logging.basicConfig(
    level=logging.INFO,
    stream=sys.stderr,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)


def create_mcp_server(
    service_factory: Callable[[], OpenF1Service] = OpenF1Service,
    *,
    port: int = 8001,
) -> FastMCP:
    """Create and configure the FastMCP server wrapping OpenF1Service."""
    mcp = FastMCP("Apexmind OpenF1", port=port)

    @mcp.tool(
        name="find_race_session",
        description="Resolve an F1 season year and Grand Prix name to a normalized RaceSession.",
    )
    async def find_race_session(
        year: Annotated[int, Field(ge=2018, le=2030, description="F1 season year")],
        grand_prix: Annotated[
            str,
            Field(min_length=1, max_length=150, description="Grand Prix name or location"),
        ],
    ) -> dict[str, Any]:
        async with service_factory() as service:
            session = await service.find_race_session(year, grand_prix)
            return session.model_dump(mode="json")

    @mcp.tool(
        name="get_session_drivers",
        description="Retrieve normalized driver metadata for an OpenF1 session.",
    )
    async def get_session_drivers(
        session_key: Annotated[int, Field(gt=0, description="OpenF1 session key")],
        limit: Annotated[
            int, Field(default=DEFAULT_TOOL_RESULT_LIMIT, ge=1, le=MAX_TOOL_RESULT_LIMIT)
        ] = DEFAULT_TOOL_RESULT_LIMIT,
        offset: Annotated[int, Field(default=0, ge=0)] = 0,
    ) -> list[dict[str, Any]]:
        async with service_factory() as service:
            drivers = await service.get_session_drivers(session_key)
            rows, truncated = bound_tool_results(
                [d.model_dump(mode="json") for d in drivers],
                limit=limit,
                offset=offset,
                max_bytes=MAX_TOOL_RESPONSE_BYTES,
            )
            if truncated:
                logger.warning("Truncated get_session_drivers response", extra={"path": str(session_key)})
            return rows

    @mcp.tool(
        name="get_driver_laps",
        description="Retrieve normalized lap telemetry for a driver in an OpenF1 session.",
    )
    async def get_driver_laps(
        session_key: Annotated[int, Field(gt=0, description="OpenF1 session key")],
        driver_number: Annotated[int, Field(gt=0, le=99, description="Driver car number")],
        limit: Annotated[
            int, Field(default=DEFAULT_TOOL_RESULT_LIMIT, ge=1, le=MAX_TOOL_RESULT_LIMIT)
        ] = DEFAULT_TOOL_RESULT_LIMIT,
        offset: Annotated[int, Field(default=0, ge=0)] = 0,
    ) -> list[dict[str, Any]]:
        async with service_factory() as service:
            laps = await service.get_driver_laps(session_key, driver_number)
            rows, truncated = bound_tool_results(
                [lap.model_dump(mode="json") for lap in laps],
                limit=limit,
                offset=offset,
                max_bytes=MAX_TOOL_RESPONSE_BYTES,
            )
            if truncated:
                logger.warning("Truncated get_driver_laps response", extra={"path": f"{session_key}:{driver_number}"})
            return rows

    @mcp.tool(
        name="get_stints",
        description="Retrieve normalized tyre stints for a driver in an OpenF1 session.",
    )
    async def get_stints(
        session_key: Annotated[int, Field(gt=0, description="OpenF1 session key")],
        driver_number: Annotated[int, Field(gt=0, le=99, description="Driver car number")],
        limit: Annotated[
            int, Field(default=DEFAULT_TOOL_RESULT_LIMIT, ge=1, le=MAX_TOOL_RESULT_LIMIT)
        ] = DEFAULT_TOOL_RESULT_LIMIT,
        offset: Annotated[int, Field(default=0, ge=0)] = 0,
    ) -> list[dict[str, Any]]:
        async with service_factory() as service:
            stints = await service.get_stints(session_key, driver_number)
            rows, truncated = bound_tool_results(
                [stint.model_dump(mode="json") for stint in stints],
                limit=limit,
                offset=offset,
                max_bytes=MAX_TOOL_RESPONSE_BYTES,
            )
            if truncated:
                logger.warning("Truncated get_stints response", extra={"path": f"{session_key}:{driver_number}"})
            return rows

    @mcp.tool(
        name="get_pit_stops",
        description="Retrieve normalized pit stop events for an OpenF1 session.",
    )
    async def get_pit_stops(
        session_key: Annotated[int, Field(gt=0, description="OpenF1 session key")],
        limit: Annotated[
            int, Field(default=DEFAULT_TOOL_RESULT_LIMIT, ge=1, le=MAX_TOOL_RESULT_LIMIT)
        ] = DEFAULT_TOOL_RESULT_LIMIT,
        offset: Annotated[int, Field(default=0, ge=0)] = 0,
    ) -> list[dict[str, Any]]:
        async with service_factory() as service:
            stops = await service.get_pit_stops(session_key)
            rows, truncated = bound_tool_results(
                [stop.model_dump(mode="json") for stop in stops],
                limit=limit,
                offset=offset,
                max_bytes=MAX_TOOL_RESPONSE_BYTES,
            )
            if truncated:
                logger.warning("Truncated get_pit_stops response", extra={"path": str(session_key)})
            return rows

    @mcp.tool(
        name="get_race_control_messages",
        description="Retrieve normalized race control messages for an OpenF1 session.",
    )
    async def get_race_control_messages(
        session_key: Annotated[int, Field(gt=0, description="OpenF1 session key")],
        limit: Annotated[
            int, Field(default=DEFAULT_TOOL_RESULT_LIMIT, ge=1, le=MAX_TOOL_RESULT_LIMIT)
        ] = DEFAULT_TOOL_RESULT_LIMIT,
        offset: Annotated[int, Field(default=0, ge=0)] = 0,
    ) -> list[dict[str, Any]]:
        async with service_factory() as service:
            messages = await service.get_race_control_messages(session_key)
            rows, truncated = bound_tool_results(
                [msg.model_dump(mode="json") for msg in messages],
                limit=limit,
                offset=offset,
                max_bytes=MAX_TOOL_RESPONSE_BYTES,
            )
            if truncated:
                logger.warning("Truncated get_race_control_messages response", extra={"path": str(session_key)})
            return rows

    @mcp.tool(
        name="get_weather",
        description="Retrieve normalized weather samples for an OpenF1 session.",
    )
    async def get_weather(
        session_key: Annotated[int, Field(gt=0, description="OpenF1 session key")],
        limit: Annotated[
            int, Field(default=DEFAULT_TOOL_RESULT_LIMIT, ge=1, le=MAX_TOOL_RESULT_LIMIT)
        ] = DEFAULT_TOOL_RESULT_LIMIT,
        offset: Annotated[int, Field(default=0, ge=0)] = 0,
    ) -> list[dict[str, Any]]:
        async with service_factory() as service:
            samples = await service.get_weather(session_key)
            rows, truncated = bound_tool_results(
                [sample.model_dump(mode="json") for sample in samples],
                limit=limit,
                offset=offset,
                max_bytes=MAX_TOOL_RESPONSE_BYTES,
            )
            if truncated:
                logger.warning("Truncated get_weather response", extra={"path": str(session_key)})
            return rows

    @mcp.tool(
        name="get_session_results",
        description="Retrieve session standings, finishing positions, durations, gaps to leader, and DNF/DNS/DSQ status for an OpenF1 session.",
    )
    async def get_session_results(
        session_key: Annotated[int, Field(gt=0, description="OpenF1 session key")],
        max_position: Annotated[
            int | None,
            Field(default=None, ge=1, le=30, description="Optional maximum position filter"),
        ] = None,
        limit: Annotated[
            int, Field(default=DEFAULT_TOOL_RESULT_LIMIT, ge=1, le=MAX_TOOL_RESULT_LIMIT)
        ] = DEFAULT_TOOL_RESULT_LIMIT,
        offset: Annotated[int, Field(default=0, ge=0)] = 0,
    ) -> list[dict[str, Any]]:
        async with service_factory() as service:
            results = await service.get_session_results(
                session_key, max_position=max_position
            )
            rows, truncated = bound_tool_results(
                [res.model_dump(mode="json") for res in results],
                limit=limit,
                offset=offset,
                max_bytes=MAX_TOOL_RESPONSE_BYTES,
            )
            if truncated:
                logger.warning("Truncated get_session_results response", extra={"path": str(session_key)})
            return rows

    return mcp


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Apexmind OpenF1 MCP server")
    parser.add_argument(
        "--transport",
        choices=("stdio", "sse", "streamable-http"),
        default="stdio",
        help="MCP transport protocol",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8001,
        help="Port for HTTP/SSE MCP transports (default: 8001)",
    )
    args = parser.parse_args()
    server = create_mcp_server(port=args.port)
    server.run(transport=args.transport)


if __name__ == "__main__":
    main()
