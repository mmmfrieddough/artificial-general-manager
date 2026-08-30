#!/usr/bin/env python3
"""Fail when the credential scan's rules stop matching this project's secrets.

A scan whose rules match nothing looks exactly like a scan of a clean
repository, so a broken pattern stays silent until a credential is already in
a published history.
"""

import base64
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parent.parent.parent
CONFIG = REPOSITORY / ".gitleaks.toml"


def main() -> int:
    if shutil.which("gitleaks") is None:
        print("gitleaks is not on PATH. `just secret-rules` supplies it.")
        return 2

    # The default rules discard values with too few distinct characters, so a
    # run of one letter would go unreported even by a rule that works.
    session = base64.b64encode(bytes(range(160))).decode()
    expected = {
        "cookie.txt": ("espn-s2-session-cookie", "Cookie: espn_s2=" + session),
        "storage-state.json": (
            "espn-s2-session-cookie",
            '{"cookies":[{"name":"espn_s2","value":"' + session + '"}]}',
        ),
        # Concatenated: a complete SWID in one literal would make this file a
        # finding.
        "account.json": (
            "espn-swid-account-identifier",
            '{"swid": "{' + "1A2B3C4D-5E6F-4A7B-8C9D-0E1F2A3B4C5D" + '}"}',
        ),
        # A bundled rule, so that losing `useDefault` fails here rather than
        # silently dropping every vendor pattern.
        "bot.env": (
            "telegram-bot-api-token",
            "TELEGRAM_BOT_TOKEN=1234567890:A" + "b" * 34,
        ),
    }
    # Stays quiet because of the entropy floor on the SWID rule.
    placeholder = '{"swid": "{AAAABBBB-CCCC-DDDD-EEEE-FFFFFFFFFFFF}"}'

    with tempfile.TemporaryDirectory() as scratch:
        samples = Path(scratch) / "samples"
        samples.mkdir()
        for name, (_, value) in expected.items():
            (samples / name).write_text(value + "\n")
        (samples / "placeholder.json").write_text(placeholder + "\n")

        report = Path(scratch) / "report.json"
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
        if not report.exists():
            print(f"gitleaks wrote no report.\n\n{result.stderr}")
            return 1

        findings = json.loads(report.read_text())

    found = {(Path(finding["File"]).name, finding["RuleID"]) for finding in findings}
    missed = {(name, rule) for name, (rule, _) in expected.items()} - found
    noisy = any(name == "placeholder.json" for name, _ in found)

    if not missed and not noisy:
        return 0

    for name, rule in sorted(missed):
        print(f"  {rule} no longer matches {name}")
    if noisy:
        print(
            "  placeholder.json is reported, and the entropy floor should keep it quiet"
        )
    return 1


if __name__ == "__main__":
    sys.exit(main())
