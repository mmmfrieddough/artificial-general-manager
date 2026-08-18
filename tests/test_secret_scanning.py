"""The scanner's rules are the one check nothing else would catch failing.

A scan of a clean repository and a scan whose rules match nothing produce the
same output, so a broken pattern is invisible until the credential it was
supposed to catch is already in a published history.
"""

import base64
import json
import shutil
import subprocess
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parent.parent
CONFIG = REPOSITORY / ".gitleaks.toml"


def _samples() -> dict[str, str]:
    """Credential-shaped values, assembled so that this file is not a match."""

    # The default rules discard values with too few distinct characters, so a
    # run of one letter would pass a working rule.
    session = base64.b64encode(bytes(range(160))).decode()
    return {
        "cookie.txt": "Cookie: " + "espn_s2=" + session,
        # A browser capture writes the name and the value as separate fields.
        "storage-state.json": '{"cookies":[{"name":"espn_s2","value":"'
        + session
        + '"}]}',
        "account.json": '{"swid": "' + "{" + "1A2B3C4D-5E6F-4A7B-8C9D-0E1F2A3B4C5D" + '}"}',
        "bot.env": "TELEGRAM_BOT_TOKEN=" + "1234567890" + ":A" + "b" * 34,
    }


# What a fixture is supposed to carry instead. The entropy floor on the SWID
# rule is what keeps this quiet, and it is the one tuned number here.
PLACEHOLDER = "placeholder.json"


def test_the_rules_match_the_credentials_this_project_holds(tmp_path):
    assert shutil.which("gitleaks"), "run the suite inside the development shell"

    samples = tmp_path / "samples"
    samples.mkdir()
    for name, value in _samples().items():
        (samples / name).write_text(value + "\n")
    (samples / PLACEHOLDER).write_text(
        '{"swid": "' + "{" + "AAAABBBB-CCCC-DDDD-EEEE-FFFFFFFFFFFF" + '}"}\n'
    )

    report = tmp_path / "report.json"
    result = subprocess.run(
        [
            "gitleaks",
            "dir",
            "--config",
            str(CONFIG),
            "--no-banner",
            "--redact",
            "--report-format",
            "json",
            "--report-path",
            str(report),
            str(samples),
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert report.exists(), result.stderr

    findings = json.loads(report.read_text())
    flagged = {Path(finding["File"]).name for finding in findings}
    assert PLACEHOLDER not in flagged

    matched = {finding["RuleID"] for finding in findings}
    assert matched >= {
        "espn-s2-session-cookie",
        "espn-swid-account-identifier",
        # A rule from the bundled set, so that dropping the extension shows up
        # here rather than as a quiet loss of every vendor pattern.
        "telegram-bot-api-token",
    }
