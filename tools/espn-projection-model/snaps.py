"""Run the packaged play model against the suite's regulation-only targets."""

from fantasy_engine.play_by_play import Forecast


def predict(snapshot, runs, seed):
    season, week, away, home = snapshot.key.split("_")
    forecast = Forecast(
        snapshot, season=int(season), week=int(week), clubs=(home, away), overtime=False
    )
    return forecast.outcomes(range(runs), seed)
