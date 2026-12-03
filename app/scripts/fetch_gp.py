"""Retrieve and print normalized OpenF1 data for a historical Grand Prix."""

import argparse
import asyncio
import json
from app.services.openf1 import OpenF1Service


async def fetch_grand_prix(
    year: int, grand_prix: str, driver_number: int | None
) -> None:
    async with OpenF1Service() as openf1:
        session = await openf1.find_race_session(year, grand_prix)
        drivers = await openf1.get_session_drivers(session.session_key)
        pit_stops = await openf1.get_pit_stops(session.session_key)
        race_control = await openf1.get_race_control_messages(session.session_key)
        weather = await openf1.get_weather(session.session_key)

        target_driver = driver_number or (drivers[0].driver_number if drivers else 1)
        laps = await openf1.get_driver_laps(session.session_key, target_driver)
        stints = await openf1.get_stints(session.session_key, target_driver)

        summary = {
            "session": session.model_dump(mode="json"),
            "driver_count": len(drivers),
            "sample_driver": target_driver,
            "lap_count": len(laps),
            "stints": [s.model_dump(mode="json") for s in stints],
            "pit_stop_count": len(pit_stops),
            "race_control_count": len(race_control),
            "weather_samples": len(weather),
        }
        print(json.dumps(summary, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Fetch historical F1 race data from OpenF1"
    )
    parser.add_argument("--year", type=int, default=2024)
    parser.add_argument("--gp", type=str, default="Abu Dhabi")
    parser.add_argument("--driver", type=int, default=None)
    args = parser.parse_args()

    asyncio.run(fetch_grand_prix(args.year, args.gp, args.driver))


if __name__ == "__main__":
    main()
