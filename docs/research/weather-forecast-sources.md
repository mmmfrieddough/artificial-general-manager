# Weather forecast sources for open-air games

**Research date:** December 11, 2026

**Scope:** which free source can give every installation an hour-by-hour forecast for each open-air NFL game, with no key, and what it costs; what the evidence says about accuracy; and how often a retractable roof is open, and in what weather. ESPN's own game weather is in `football-status-source-experiment.md` §3.2.

**Decisions this supplies evidence for:** [ADR 0125](../adr/0125-the-recorder-keeps-weather-forecasts.md).

## 1. Open-Meteo

**Observed**, December 11, 2026, with no key. A forecast for Lambeau Field across the MIA at GB window, nine days ahead:

```text
GET https://api.open-meteo.com/v1/forecast?latitude=44.5013&longitude=-88.0622
    &hourly=temperature_2m,precipitation_probability,precipitation,snowfall,wind_speed_10m,wind_gusts_10m,wind_direction_10m
    &models=ncep_nbm_conus&wind_speed_unit=mph&temperature_unit=fahrenheit&precipitation_unit=inch
    &timezone=America/Chicago&start_hour=2026-12-20T11:00&end_hour=2026-12-20T15:00

2026-12-20T11:00 {'temperature_2m': 37.5, 'precipitation_probability': 11, 'precipitation': 0.0, 'snowfall': 0.0, 'wind_speed_10m': 6.9, 'wind_gusts_10m': 15.7, 'wind_direction_10m': 195}
2026-12-20T12:00 {'temperature_2m': 38.4, 'precipitation_probability': 11, 'precipitation': 0.0, 'snowfall': 0.0, 'wind_speed_10m': 7.2, 'wind_gusts_10m': 16.1, 'wind_direction_10m': 190}
(three more hours)

X-RateLimit-Cost: 1.0
X-RateLimit-Limit: 600.0
X-RateLimit-Window: 60
```

`end_hour` is inclusive, so the window is five hours. A model's latest run, which costs nothing against the limits:

```text
GET https://api.open-meteo.com/data/ncep_nbm_conus/static/meta.json
last_run_initialisation_time 1796965200   (05:00 UTC)
last_run_availability_time   1796968638   (05:57:18 UTC)
update_interval_seconds      3600
```

On December 13, 2026, a model's `meta.json` carried an `ETag` and a `Last-Modified`, and a second read sent with both came back `304`.

At Tottenham Hotspur Stadium, `ecmwf_ifs`, `ecmwf_ifs025` and `ukmo_global_deterministic_10km` gave every variable above and have run metadata at the same path, each running every six hours; `gfs_seamless` and `icon_global` gave the variables and have none.

**From Open-Meteo's documentation:**
- **Terms and limits** ([terms](https://open-meteo.com/en/terms), [rate limiting](https://github.com/open-meteo/open-meteo/blob/main/docs/api-rate-limiting.md)):
  - free for non-commercial use, under 10,000 calls a day, 5,000 an hour and 600 a minute per address;
  - a call is weighted by its variables times models over ten, and its days over fourteen, so seven variables from one model count once.
- **Licence:** CC BY 4.0, asking for credit wherever the data is shown ([licence](https://open-meteo.com/en/licence)).
- **Fetch timing:** wait ten minutes after a run's availability time before fetching it ([model updates](https://open-meteo.com/en/docs/model-updates)).
- **Past forecasts:** served by the [Previous Runs API](https://open-meteo.com/en/docs/previous-runs-api), at fixed leads of one to seven days, mostly from January 2024, and the [Historical Forecast API](https://open-meteo.com/en/docs/historical-forecast-api). An earlier analysis found the 2024 Blend archive's temperature wrong in games from November 17 to 29, 2024: near 72°F everywhere, or a flat 32°F.

## 2. The other candidates

**Observed** where marked, otherwise from each source's documentation, December 11, 2026.

| Source | Key | What rules it out |
|---|---|---|
| [NWS API](https://www.weather.gov/documentation/services-web-api) | none | US only (London and Mexico City answer 404, observed); precipitation and snow amounts only as six-hour totals ([NDFD directive](https://www.weather.gov/media/directives/010_pdfs/pd01002001curr.pdf)); no archive through the API |
| [MET Norway](https://api.met.no/weatherapi/locationforecast/2.0/documentation) | none, identifying User-Agent required | outside the Nordic region, no gusts or chance of precipitation (observed at London, Berlin, Melbourne, São Paulo and Buffalo); asks for no repeat request within three hours there |
| [DWD MOSMIX](https://www.dwd.de/EN/ourservices/met_application_mosmix/met_application_mosmix.html) | none | airport stations rather than stadiums, in bulky files |
| [Visual Crossing](https://www.visualcrossing.com/weather-data-editions/) | yes | 1,000 records a day free, about one read every 23 minutes a game |
| [Pirate Weather](https://pirateweather.net/) | yes | 10,000 calls a month |
| [OpenWeatherMap One Call](https://openweathermap.org/price) | yes, with a card | 1,000 calls a day |
| [WeatherAPI.com](https://www.weatherapi.com/terms.aspx) | yes | 100,000 calls a month, but data may not be kept beyond the subscription |
| [Tomorrow.io](https://www.tomorrow.io/legal/terms-of-service/) | yes | 500 calls a day, and the data feed may not be stored |
| [AccuWeather](https://developer.accuweather.com/documentation/terms-of-use) | yes | hourly 72-hour forecasts from $250 a month, and no right to store data |

## 3. Accuracy

No independent comparison of these free sources for hour-by-hour wind and gusts at US points was found.
- **NOAA's verification:** finds the National Blend of Models better than its predecessor for nearly every element at every projection ([Craven et al. 2020](https://www.readkong.com/page/national-blend-of-models-a-statistically-post-processed-2496992)). It also finds the Blend's winds and gusts low at high speeds ([Manikin 2024](https://www.wpc.ncep.noaa.gov/hmt/hmt_webpages/seminars/wwe/2024/20240215_Manikin_NBMv4.2_updates.pdf)).
- **ForecastWatch's provider rankings** are commissioned by a provider, score daily means rather than gusts, and say who won a metric rather than by how much ([2021 to 2024 overview](https://forecastwatch.com/wp-content/uploads/ForecastWatch_Global_and_Regional_Weather_Forecast_Accuracy_Overview_2021-2024.pdf)).

**Inferred:** a calibrated blend beats any single model's raw output on average, and every option underestimates the strong winds that matter most. Open-Meteo's past forecasts allow a measured comparison against the conditions games were played in.

## 4. Retractable roofs

- **Derived** from nflverse's schedule ([games.csv](https://github.com/nflverse/nfldata/blob/master/data/games.csv)), 2015 to 2026: a retractable roof was open in 62 of 484 games.

  | Stadium | Open | Closed |
  |---|---|---|
  | Mercedes-Benz Stadium | 20 | 60 |
  | Lucas Oil Stadium | 19 | 78 |
  | State Farm Stadium | 11 | 65 |
  | University of Phoenix Stadium | 2 | 23 |
  | NRG Stadium | 5 | 93 |
  | Reliant Stadium | 1 | 5 |
  | AT&T Stadium | 3 | 97 |

  The rest are one game each at the Maracanã and the Bernabéu.
- **Derived** from the routine reports of the airport nearest each site (the Iowa Environmental Mesonet's ASOS archive), over the 50 open-roof games of 2018 to 2026:
  - no rain, snow or thunder in any game;
  - kickoff temperatures from 53 to 95°F, median 70;
  - game-average wind up to 19.3 mph;
  - gusts reported in 20 games, up to 34.5 mph.

  The nearest airport is about 14 km from Atlanta's stadium, and wind inside an open bowl is unmeasured.
- Frankfurt Stadium's roof retracts too, though ESPN calls the site outdoor. CBS Boston reported it closed for the Chiefs and Dolphins on November 5, 2023, and open for the Colts and Patriots on November 12 ([report](https://cbsnews.com/boston/news/watch-unique-retractable-roof-frankfurt-colts-patriots-deutsche-bank-park)). nflverse codes both games `outdoors`, its label for an open-air site, so its roof values say nothing about the roof there.
