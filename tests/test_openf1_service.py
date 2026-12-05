import unittest

import httpx

from app.services.openf1 import (
    OpenF1NotFoundError,
    OpenF1RateLimitError,
    OpenF1Service,
    OpenF1TimeoutError,
)
from app.services.openf1_schemas import (
    DriverInfo,
    LapData,
    PitStop,
    RaceControlMessage,
    RaceSession,
    TyreStint,
    WeatherSample,
)


def _make_service(
    handler,
    *,
    max_retries: int = 1,
    retry_backoff: float = 0.0,
) -> OpenF1Service:
    transport = httpx.MockTransport(handler)
    client = httpx.AsyncClient(transport=transport)
    return OpenF1Service(
        client=client,
        max_retries=max_retries,
        retry_backoff=retry_backoff,
    )


class TestOpenF1Service(unittest.IsolatedAsyncioTestCase):
    async def test_successful_responses_and_normalization(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            path = request.url.path
            if path == "/v1/meetings":
                return httpx.Response(
                    200,
                    json=[
                        {
                            "meeting_key": 1252,
                            "meeting_name": "Abu Dhabi Grand Prix",
                            "location": "Yas Island",
                            "country_name": "United Arab Emirates",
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
                            "session_type": "Race",
                            "year": 2024,
                            "country_name": "United Arab Emirates",
                            "location": "Yas Island",
                            "circuit_short_name": "Yas Marina Circuit",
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
                            "team_colour": "FF8000",
                            "country_code": "GBR",
                        }
                    ],
                )
            if path == "/v1/laps":
                return httpx.Response(
                    200,
                    json=[
                        {
                            "driver_number": 4,
                            "lap_number": 1,
                            "lap_duration": 91.42,
                            "duration_sector_1": 18.1,
                            "duration_sector_2": 38.2,
                            "duration_sector_3": 35.12,
                            "is_pit_out_lap": False,
                            "st_speed": 318,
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
                            "compound": "medium",
                            "lap_start": 1,
                            "lap_end": 26,
                            "tyre_age_at_start": 0,
                        }
                    ],
                )
            if path == "/v1/pit":
                return httpx.Response(
                    200,
                    json=[
                        {
                            "driver_number": 4,
                            "lap_number": 26,
                            "pit_duration": 21.8,
                        }
                    ],
                )
            if path == "/v1/race_control":
                return httpx.Response(
                    200,
                    json=[
                        {
                            "category": "Flag",
                            "flag": "GREEN",
                            "scope": "Track",
                            "message": "GREEN LIGHT - PIT EXIT OPEN",
                        }
                    ],
                )
            if path == "/v1/weather":
                return httpx.Response(
                    200,
                    json=[
                        {
                            "air_temperature": 26.5,
                            "track_temperature": 31.2,
                            "humidity": 58.0,
                            "rainfall": 0,
                            "wind_speed": 2.4,
                        }
                    ],
                )
            return httpx.Response(404, json=[])

        service = _make_service(handler)
        try:
            session = await service.find_race_session(2024, "Abu Dhabi")
            self.assertIsInstance(session, RaceSession)
            self.assertEqual(session.session_key, 9662)

            drivers = await service.get_session_drivers(9662)
            self.assertEqual(len(drivers), 1)
            self.assertIsInstance(drivers[0], DriverInfo)
            self.assertEqual(drivers[0].name_acronym, "NOR")

            laps = await service.get_driver_laps(9662, 4)
            self.assertEqual(len(laps), 1)
            self.assertIsInstance(laps[0], LapData)
            self.assertEqual(laps[0].lap_duration, 91.42)

            stints = await service.get_stints(9662, 4)
            self.assertEqual(len(stints), 1)
            self.assertIsInstance(stints[0], TyreStint)
            self.assertEqual(stints[0].compound, "MEDIUM")

            pits = await service.get_pit_stops(9662)
            self.assertEqual(len(pits), 1)
            self.assertIsInstance(pits[0], PitStop)
            self.assertEqual(pits[0].pit_duration, 21.8)

            rc = await service.get_race_control_messages(9662)
            self.assertEqual(len(rc), 1)
            self.assertIsInstance(rc[0], RaceControlMessage)
            self.assertEqual(rc[0].flag, "GREEN")

            weather = await service.get_weather(9662)
            self.assertEqual(len(weather), 1)
            self.assertIsInstance(weather[0], WeatherSample)
            self.assertEqual(weather[0].air_temperature, 26.5)
        finally:
            await service._client.aclose()

    async def test_empty_session_result(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json=[])

        service = _make_service(handler)
        try:
            with self.assertRaises(OpenF1NotFoundError):
                await service.find_race_session(2024, "Atlantis")
            self.assertEqual(await service.get_session_drivers(9999), [])
            self.assertEqual(await service.get_pit_stops(9999), [])
        finally:
            await service._client.aclose()

    async def test_http_timeout(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("timed out", request=request)

        service = _make_service(handler)
        try:
            with self.assertRaises(OpenF1TimeoutError):
                await service.get_weather(9662)
        finally:
            await service._client.aclose()

    async def test_http_429_retries_and_raises_rate_limit(self) -> None:
        attempts = {"count": 0}

        def retry_then_ok(request: httpx.Request) -> httpx.Response:
            attempts["count"] += 1
            if attempts["count"] == 1:
                return httpx.Response(429, headers={"Retry-After": "0"})
            return httpx.Response(200, json=[{"driver_number": 16, "lap_number": 5}])

        service = _make_service(retry_then_ok, max_retries=1, retry_backoff=0.0)
        try:
            pits = await service.get_pit_stops(9662)
            self.assertEqual(len(pits), 1)
            self.assertEqual(attempts["count"], 2)
        finally:
            await service._client.aclose()

        def always_429(request: httpx.Request) -> httpx.Response:
            return httpx.Response(429, headers={"Retry-After": "0"})

        service_fail = _make_service(always_429, max_retries=1, retry_backoff=0.0)
        try:
            with self.assertRaises(OpenF1RateLimitError):
                await service_fail.get_pit_stops(9662)
        finally:
            await service_fail._client.aclose()

    async def test_missing_fields_do_not_crash_normalizer(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            path = request.url.path
            if path == "/v1/drivers":
                return httpx.Response(
                    200,
                    json=[{"driver_number": 44, "full_name": None, "name_acronym": None}],
                )
            if path == "/v1/stints":
                return httpx.Response(
                    200,
                    json=[
                        {
                            "driver_number": 44,
                            "stint_number": None,
                            "compound": None,
                            "lap_start": None,
                            "lap_end": None,
                        }
                    ],
                )
            if path == "/v1/laps":
                return httpx.Response(
                    200,
                    json=[{"driver_number": 44, "lap_number": 12, "is_pit_out_lap": None}],
                )
            if path == "/v1/race_control":
                return httpx.Response(
                    200,
                    json=[{"category": None, "message": None}],
                )
            return httpx.Response(200, json=[{}])

        service = _make_service(handler)
        try:
            drivers = await service.get_session_drivers(9662)
            self.assertEqual(drivers[0].full_name, "Unknown")
            self.assertEqual(drivers[0].name_acronym, "UNK")

            stints = await service.get_stints(9662, 44)
            self.assertEqual(stints[0].compound, "UNKNOWN")
            self.assertEqual(stints[0].stint_number, 1)

            laps = await service.get_driver_laps(9662, 44)
            self.assertFalse(laps[0].is_pit_out_lap)
            self.assertIsNone(laps[0].lap_duration)

            rc = await service.get_race_control_messages(9662)
            self.assertEqual(rc[0].category, "Other")
            self.assertEqual(rc[0].message, "")
        finally:
            await service._client.aclose()

    async def test_get_session_results_race_and_qualifying_shapes(self) -> None:
        from app.services.openf1_schemas import SessionResult

        captured_urls: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            captured_urls.append(str(request.url))
            if request.url.path == "/v1/session_result":
                return httpx.Response(
                    200,
                    json=[
                        {
                            "session_key": 7782,
                            "meeting_key": 1141,
                            "driver_number": 1,
                            "position": 1,
                            "duration": 5432.123,
                            "gap_to_leader": 0,
                            "number_of_laps": 57,
                            "dnf": False,
                            "dns": False,
                            "dsq": False,
                        },
                        {
                            "session_key": 7782,
                            "meeting_key": 1141,
                            "driver_number": 20,
                            "position": 18,
                            "duration": [91.2, None, None],
                            "gap_to_leader": "+1 LAP",
                            "number_of_laps": 56,
                            "dnf": True,
                            "dns": False,
                            "dsq": False,
                        },
                    ],
                )
            return httpx.Response(404, json=[])

        service = _make_service(handler)
        try:
            all_results = await service.get_session_results(7782)
            self.assertEqual(len(all_results), 2)
            self.assertIsInstance(all_results[0], SessionResult)
            self.assertEqual(all_results[0].position, 1)
            self.assertEqual(all_results[0].duration, 5432.123)
            self.assertEqual(all_results[1].gap_to_leader, "+1 LAP")
            self.assertEqual(all_results[1].duration, [91.2, None, None])
            self.assertTrue(all_results[1].dnf)
            self.assertIn("session_key=7782", captured_urls[0])

            top3 = await service.get_session_results(7782, max_position=3)
            self.assertEqual(len(top3), 1)
            self.assertEqual(top3[0].position, 1)
        finally:
            await service._client.aclose()


if __name__ == "__main__":
    unittest.main()
