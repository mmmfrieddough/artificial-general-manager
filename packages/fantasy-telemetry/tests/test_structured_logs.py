"""What a service silently stops recording when its logging is wrong."""

import json
import logging
from collections.abc import Iterator
from pathlib import Path

import pytest
from fantasy_telemetry import REDACTED, configure, log_file


@pytest.fixture(autouse=True)
def restore_root_logger() -> Iterator[None]:
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    yield
    for handler in list(root.handlers):
        root.removeHandler(handler)
        if handler not in handlers:
            handler.close()
    for handler in handlers:
        root.addHandler(handler)
    root.setLevel(level)


def read_records(destination: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in destination.read_text().splitlines()]


def test_an_informational_record_reaches_the_destination(tmp_path: Path) -> None:
    destination = tmp_path / "service.jsonl"
    configure(service="espn-fantasy-mcp", destination=destination)

    logging.getLogger("espn_fantasy.transport").info(
        "espn transport", extra={"operation": "roster_get", "status_code": 200}
    )

    (record,) = read_records(destination)
    assert record["service"] == "espn-fantasy-mcp"
    assert record["operation"] == "roster_get"
    assert record["status_code"] == 200
    assert str(record["timestamp"]).endswith("+00:00")


def test_a_credential_is_redacted_wherever_it_is_named(tmp_path: Path) -> None:
    destination = tmp_path / "service.jsonl"
    configure(service="espn-fantasy-mcp", destination=destination)

    logging.getLogger("espn_fantasy.credentials").info(
        "refreshed",
        extra={"espn_s2": "AEB...", "request": {"headers": {"Cookie": "SWID={x}"}}},
    )

    (record,) = read_records(destination)
    assert record["espn_s2"] == REDACTED
    assert record["request"] == {"headers": {"Cookie": REDACTED}}


def test_a_dependency_narrating_itself_is_not_the_record(tmp_path: Path) -> None:
    destination = tmp_path / "service.jsonl"
    configure(service="espn-fantasy-mcp", destination=destination)

    logging.getLogger("httpx").info('HTTP Request: GET https://host/x?filter=y "200"')
    logging.getLogger("httpx").warning("connection pool exhausted")

    (record,) = read_records(destination)
    assert record["message"] == "connection pool exhausted"


def test_the_default_destination_is_reachable_from_a_bare_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))

    assert log_file("espn-fantasy-mcp").is_relative_to(tmp_path)
