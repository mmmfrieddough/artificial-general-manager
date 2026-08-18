"""A scan whose rules match nothing looks exactly like a scan of a clean
repository, so a broken pattern stays silent until a credential is already in
a published history.
"""

import base64
import json
import shutil
import subprocess
from pathlib import Path

CONFIG = Path(__file__).resolve().parent.parent / ".gitleaks.toml"


def test_the_rules_match_the_credentials_this_project_holds(tmp_path: Path) -> None:
    assert shutil.which("gitleaks"), "run the suite inside the development shell"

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

    samples = tmp_path / "samples"
    samples.mkdir()
    for name, (_, value) in expected.items():
        (samples / name).write_text(value + "\n")
    (samples / "placeholder.json").write_text(placeholder + "\n")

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
    found = {(Path(f["File"]).name, f["RuleID"]) for f in findings}
    assert found >= {(name, rule) for name, (rule, _) in expected.items()}
    assert "placeholder.json" not in {name for name, _ in found}
