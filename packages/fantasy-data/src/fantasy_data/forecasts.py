"""Weather forecasts for a game's site, from Open-Meteo, which needs no key.

A model's latest run is read from Open-Meteo's metadata, which costs nothing
against its limits, so a site's forecast need only be read again once its
model has run since.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode

from .transport import PageClient, SourceUnreadableError

API = "https://api.open-meteo.com"

FORECASTS = "open-meteo"
"""The cache dataset these documents are held under."""

BLEND = "ncep_nbm_conus"
"""NOAA's National Blend of Models over the contiguous US: corrected toward
what stations measure, on a 2.5 km grid, run every hour."""

GLOBAL = "ecmwf_ifs"
"""ECMWF's 9 km global model, run every six hours, for sites abroad."""

HOURLY = (
    "temperature_2m",
    "precipitation_probability",
    "precipitation",
    "snowfall",
    "wind_speed_10m",
    "wind_gusts_10m",
    "wind_direction_10m",
)
"""Each a value per hour, precipitation and gusts over the hour before it."""

SETTLED = 600.0
"""Seconds after a run is reported available before it is read, which
Open-Meteo advises since its servers do not all serve a run at once."""

GAME_HOURS = 4
"""Hours of forecast read after the kickoff's own, which covers a game that
goes to overtime."""


@dataclass(frozen=True, slots=True)
class Venue:
    name: str
    latitude: float
    longitude: float
    model: str


VENUES: Mapping[int, Venue] = {
    venue_id: Venue(name, latitude, longitude, model)
    for venue_id, name, latitude, longitude, model in (
        (3752, "Acrisure Stadium", 40.44667, -80.01583, BLEND),
        (3622, "Arrowhead Stadium", 39.04889, -94.48389, BLEND),
        (3628, "Bank of America Stadium", 35.22583, -80.85278, BLEND),
        (3937, "Empower Field at Mile High", 39.74389, -105.02, BLEND),
        (3712, "EverBank Stadium", 30.32389, -81.6375, BLEND),
        (3738, "Gillette Stadium", 42.091, -71.264, BLEND),
        (3948, "Hard Rock Stadium", 25.95806, -80.23889, BLEND),
        (11938, "Highmark Stadium", 42.77306, -78.79222, BLEND),
        (3679, "Huntington Bank Field", 41.50611, -81.69944, BLEND),
        (3798, "Lambeau Field", 44.50139, -88.06222, BLEND),
        (4738, "Levi's Stadium", 37.403, -121.97, BLEND),
        (3806, "Lincoln Financial Field", 39.90083, -75.1675, BLEND),
        (3673, "Lumen Field", 47.5952, -122.3316, BLEND),
        (3814, "M&T Bank Stadium", 39.27806, -76.62278, BLEND),
        (3839, "MetLife Stadium", 40.81361, -74.07444, BLEND),
        (3810, "Nissan Stadium", 36.16639, -86.77139, BLEND),
        (3719, "Northwest Stadium", 38.90778, -76.86444, BLEND),
        (3874, "Paycor Stadium", 39.095, -84.516, BLEND),
        (3886, "Raymond James Stadium", 27.97583, -82.50333, BLEND),
        (3933, "Soldier Field", 41.8623, -87.6167, BLEND),
        (8748, "Corinthians Arena", -23.54528, -46.47417, GLOBAL),
        (4737, "Croke Park", 53.3608, -6.2511, GLOBAL),
        (8219, "Estadio Banorte", 19.303, -99.1505, GLOBAL),
        (11930, "FC Bayern Munich Stadium", 48.21878, 11.62475, GLOBAL),
        (11931, "Maracanã Stadium", -22.9122, -43.2303, GLOBAL),
        (9119, "Melbourne Cricket Ground", -37.82, 144.98333, GLOBAL),
        (7696, "Olympic Stadium Berlin", 52.51472, 13.23944, GLOBAL),
        (1781, "Stade de France", 48.9244, 2.36, GLOBAL),
        (5534, "Tottenham Hotspur Stadium", 51.6044, -0.0664, GLOBAL),
        (2455, "Wembley Stadium", 51.5556, -0.2794, GLOBAL),
    )
}
"""Each open-air site by ESPN's venue id, at its Wikipedia article's
coordinates, with the model that covers it. A value to maintain: a new
stadium takes a new id, ESPN has given a site abroad a new one when it was
renamed, and each season's games abroad bring sites of their own."""

COVERED = frozenset({7065, 1875})
"""Sites ESPN does not call indoor whose field is under a roof: SoFi
Stadium's fixed one, and Frankfurt Stadium's, which retracts like those ESPN
does call indoor."""


@dataclass(frozen=True, slots=True)
class ModelRun:
    initialised_at: float
    available_at: float


async def read_run(client: PageClient, model: str) -> ModelRun:
    """The model's latest run."""
    page = await client.get_page(
        operation="read_run",
        dataset=FORECASTS,
        url=f"{API}/data/{model}/static/meta.json",
        max_age=0.0,
    )
    try:
        meta = json.loads(page.text)
        return ModelRun(
            float(meta["last_run_initialisation_time"]),
            float(meta["last_run_availability_time"]),
        )
    except (KeyError, TypeError, ValueError):
        raise SourceUnreadableError("read_run", "no run in the answer") from None


async def read_forecast(
    client: PageClient, venue: Venue, kickoff: datetime
) -> dict[str, Any]:
    """The site's forecast for each hour from the kickoff's through
    `GAME_HOURS` after it, as Open-Meteo gives it, in its own units."""
    start = kickoff.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    query = urlencode(
        {
            "latitude": venue.latitude,
            "longitude": venue.longitude,
            "models": venue.model,
            "hourly": ",".join(HOURLY),
            "start_hour": start.strftime("%Y-%m-%dT%H:%M"),
            "end_hour": (start + timedelta(hours=GAME_HOURS)).strftime(
                "%Y-%m-%dT%H:%M"
            ),
        }
    )
    page = await client.get_page(
        operation="read_forecast",
        dataset=FORECASTS,
        url=f"{API}/v1/forecast?{query}",
        max_age=0.0,
    )
    try:
        answer = json.loads(page.text)
        return {"hourly": answer["hourly"], "hourly_units": answer["hourly_units"]}
    except (KeyError, TypeError, ValueError):
        raise SourceUnreadableError(
            "read_forecast", "no forecast in the answer"
        ) from None
