import unittest
from contextlib import asynccontextmanager

import anyio
import httpx
from mcp import ClientSession

from app.mcp.client import (
    MCPConnectionError,
    MCPToolError,
    MCPValidationError,
    OpenF1MCPClient,
)
from app.mcp.server import create_mcp_server
from app.services.openf1 import OpenF1Service
from app.services.openf1_schemas import DriverInfo, RaceSession, TyreStint


def _mock_openf1_factory(*, fail_timeout: bool = False):
    def handler(request: httpx.Request) -> httpx.Response:
        if fail_timeout:
            raise httpx.ReadTimeout("timeout", request=request)
        path = request.url.path
        if path == "/v1/meetings":
            return httpx.Response(
                200,
                json=[
                    {
                        "meeting_key": 1252,
                        "meeting_name": "Abu Dhabi Grand Prix",
                        "location": "Yas Island",
                        "year": 2024,
                    }
                ],
            )
        if path == "/v1/sessions":
            return httpx.Response(
                200,
                json=[
                    {
                        "session_key": 9662,
                        "meeting_key": 1252,
                        "session_name": "Race",
                        "year": 2024,
                    }
                ],
            )
        if path == "/v1/drivers":
            return httpx.Response(
                200,
                json=[
                    {
                        "driver_number": 4,
                        "full_name": "Lando NORRIS",
                        "name_acronym": "NOR",
                        "team_name": "McLaren",
                    }
                ],
            )
        if path == "/v1/stints":
            return httpx.Response(
                200,
                json=[
                    {
                        "driver_number": 4,
                        "stint_number": 1,
                        "compound": "MEDIUM",
                        "lap_start": 1,
                        "lap_end": 26,
                    }
                ],
            )
        if path == "/v1/session_result":
            return httpx.Response(
                200,
                json=[
                    {
                        "session_key": 9662,
                        "meeting_key": 1252,
                        "driver_number": 4,
                        "position": 1,
                        "duration": 5193.291,
                        "gap_to_leader": 0,
                        "number_of_laps": 58,
                        "dnf": False,
                        "dns": False,
                        "dsq": False,
                    },
                    {
                        "session_key": 9662,
                        "meeting_key": 1252,
                        "driver_number": 55,
                        "position": 2,
                        "duration": 5199.12,
                        "gap_to_leader": 5.829,
                        "number_of_laps": 58,
                        "dnf": False,
                        "dns": False,
                        "dsq": False,
                    },
                ],
            )
        return httpx.Response(200, json=[])

    def factory() -> OpenF1Service:
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        return OpenF1Service(client=client, max_retries=0, retry_backoff=0.0)

    return factory


@asynccontextmanager
async def _connected_mcp_client(*, fail_timeout: bool = False):
    mcp_server = create_mcp_server(
        service_factory=_mock_openf1_factory(fail_timeout=fail_timeout)
    )
    server = mcp_server._mcp_server
    c2s_send, c2s_recv = anyio.create_memory_object_stream(10)
    s2c_send, s2c_recv = anyio.create_memory_object_stream(10)

    async with anyio.create_task_group() as tg:
        tg.start_soon(
            server.run,
            c2s_recv,
            s2c_send,
            server.create_initialization_options(),
        )
        async with ClientSession(s2c_recv, c2s_send) as session:
            await session.initialize()
            client = OpenF1MCPClient(session=session)
            yield client
        tg.cancel_scope.cancel()


class TestMCPIntegration(unittest.IsolatedAsyncioTestCase):
    async def test_discover_tools_and_call_with_model_conversion(self) -> None:
        async with _connected_mcp_client() as client:
            tools = await client.discover_tools()
            tool_names = {t.name for t in tools}
            self.assertEqual(
                tool_names,
                {
                    "find_race_session",
                    "get_session_drivers",
                    "get_driver_laps",
                    "get_stints",
                    "get_pit_stops",
                    "get_race_control_messages",
                    "get_weather",
                    "get_session_results",
                },
            )

            session = await client.find_race_session(2024, "Abu Dhabi")
            self.assertIsInstance(session, RaceSession)
            self.assertEqual(session.session_key, 9662)

            drivers = await client.get_session_drivers(9662)
            self.assertEqual(len(drivers), 1)
            self.assertIsInstance(drivers[0], DriverInfo)
            self.assertEqual(drivers[0].name_acronym, "NOR")

            stints = await client.get_stints(9662, 4)
            self.assertEqual(len(stints), 1)
            self.assertIsInstance(stints[0], TyreStint)
            self.assertEqual(stints[0].compound, "MEDIUM")

            results = await client.get_session_results(9662)
            self.assertEqual(len(results), 2)
            self.assertEqual(results[0].position, 1)
            self.assertEqual(results[1].gap_to_leader, 5.829)

            top1 = await client.get_session_results(9662, max_position=1)
            self.assertEqual(len(top1), 1)
            self.assertEqual(top1[0].driver_number, 4)

    async def test_client_rejects_invalid_arguments_and_unknown_tools(self) -> None:
        async with _connected_mcp_client() as client:
            await client.discover_tools()

            with self.assertRaises(MCPValidationError):
                await client.call_tool("arbitrary_shell_exec", {"cmd": "ls"})

            with self.assertRaises(MCPValidationError):
                await client.call_tool("find_race_session", {"year": 1999, "grand_prix": ""})

            with self.assertRaises(MCPValidationError):
                await client.call_tool("get_stints", {"session_key": -5, "driver_number": 4})

            with self.assertRaises(MCPValidationError):
                await client.call_tool("get_session_results", {"session_key": 9662, "max_position": 0})

    async def test_client_handles_tool_errors_and_connection_failures(self) -> None:
        async with _connected_mcp_client(fail_timeout=True) as client:
            await client.discover_tools()
            with self.assertRaises(MCPToolError):
                await client.find_race_session(2024, "Abu Dhabi")

        # Disconnected client raises MCPConnectionError
        disconnected = OpenF1MCPClient(
            server_command="nonexistent_mcp_binary_xyz",
            server_args=[],
        )
        with self.assertRaises(MCPConnectionError):
            await disconnected.discover_tools()
        with self.assertRaises(MCPConnectionError):
            await disconnected.connect()


if __name__ == "__main__":
    unittest.main()
