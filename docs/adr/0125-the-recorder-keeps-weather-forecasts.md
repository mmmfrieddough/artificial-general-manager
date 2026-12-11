# ADR 0125: The recorder keeps weather forecasts for open-air games, from Open-Meteo

**Status:** Accepted; amends ADR 0011, ADR 0025 and ADR 0114  
**Date:** December 11, 2026

## Context

Wind, rain, snow and cold move fantasy scoring at open-air games, kickers and passing most, and close to kickoff a change in the forecast is news. ESPN's projections take in little of it: its staff edit a few games a season by hand, and those edits track the forecast chance of rain, never wind alone (`docs/research/espn-projection-model.md` §4). Measuring how much weather moves scoring beyond ESPN's line, and how well a forecast foresaw a game's conditions, needs each forecast as it stood before the game. ADR 0011 listed weather among the feeds not planned, and ADR 0025 chose the runtime's sources without it.

## Decision

The recorder reads Open-Meteo, which needs no key, for every regular-season game with a kickoff in the next seven days at a site whose field is open: one ESPN does not call indoor, other than SoFi Stadium, whose fixed roof covers the field, and Frankfurt Stadium, whose roof retracts like those ESPN does call indoor. A retractable roof counts as indoor, since clubs open one in fair weather: in the 50 games played under an open roof from 2018 to 2026, the nearest airport reported no rain, snow or thunder, and no kickoff below 53°F (`docs/research/weather-forecast-sources.md` §4).

US sites take NOAA's National Blend of Models, which corrects its models toward what stations measure, runs every hour on a 2.5 km grid, and gives a calibrated chance of rain. Sites abroad take ECMWF's 9 km global model, run every six hours. A read covers the kickoff's hour and the four after it, hour by hour: temperature, chance and amount of precipitation, snowfall, and wind speed, gusts and direction, as Open-Meteo gives them. Each game's forecast is kept with its site where it changes, a game under a roof is kept with none, and each attempt names the runs it read.

A game's forecast is read again once its model has run since, from ten minutes after Open-Meteo reports the run available, or once its kickoff or site has moved. Checking for a run costs nothing against Open-Meteo's limits, so the five-minute poll takes in a new run within minutes, at one read a game for each run. Each site's coordinates come from a table kept with the code, keyed by ESPN's venue id, since no source gives coordinates and roofs together; an open-air site missing from it is named in the attempt rather than read. With no game ahead, the attempt is kept as not due.

A failure reading one part of a source, such as one game's forecast, one model's runs, or one week's scoreboard, no longer costs the other parts theirs: the attempt keeps what they gave and is still kept as failed, so the health collector alarms on the source as before. This amends ADR 0114's rule that an attempt is kept as read or failed, and holds for every source that reads more than one thing, the injury report's weeks included.

## Consequences

- Each installation's own address makes the reads, about one an hour for each open-air game ahead, well under Open-Meteo's free allowance of 10,000 a day per address, which is for non-commercial use.
- Open-Meteo's licence asks for credit wherever its data is shown, so the change that first shows an owner a forecast carries it.
- Each new open-air stadium and each season's sites abroad need an entry in the venue table, and so does a site ESPN gives a new id, as it has when a stadium abroad was renamed.
- Nothing reads the record yet. Open-Meteo also serves past forecasts at fixed leads, so a model can be scored against the conditions games were played in without having been recorded.

## Alternatives rejected

- ESPN's own weather, from AccuWeather: its terms forbid keeping its data, hourly forecasts start at a paid tier, and ESPN's feed shows only a condition and a kickoff temperature, gone once the game is final.
- The National Weather Service: US sites only, precipitation amounts only as six-hour totals, and no archive to check against.
- MET Norway: no gusts or chance of precipitation outside the Nordic region.
- Services that need a key: every owner would register for one, the free tiers allow a read every 7 to 23 minutes a game at best, and WeatherAPI's and Tomorrow.io's terms forbid keeping their data.
- One global model everywhere: it gives up the Blend's hourly runs, its correction toward stations, its finer grid and its calibrated chance of rain, for about nine games a season abroad.
- Open-Meteo's automatic choice of model: it mixes models with no single run, so a kept forecast could not say which run it came from.
- Reading every game on every poll: no model runs more often than hourly, so eleven reads in twelve would fetch a forecast that could not have changed.
