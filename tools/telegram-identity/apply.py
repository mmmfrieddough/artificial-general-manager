#!/usr/bin/env python3
"""Report or apply the bot's Telegram name, descriptions, and profile photo.

These are account properties held by Telegram rather than configuration read
at startup, so nothing the host deploys reaches them and nothing detects a
rewrite here that was never pushed.
"""

import argparse
import json
import mimetypes
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Each key is both the getter's result key and the setter's parameter name,
# which is Telegram's arrangement rather than this file's. The caps are its own
# too, and are repeated so an overlong rewrite is named against the file that
# carries it rather than coming back as a refused request.
FIELDS = {
    "name": ("name.txt", "setMyName", "getMyName", 64),
    "short_description": (
        "short-description.txt",
        "setMyShortDescription",
        "getMyShortDescription",
        120,
    ),
    "description": ("description.txt", "setMyDescription", "getMyDescription", 512),
}


def _read(api_root: str, token: str, method: str, field: str) -> str:
    answered = _call(api_root, token, method, {})
    value = answered.get(field) if isinstance(answered, dict) else None
    if not isinstance(value, str):
        raise TypeError(f"{method} answered with no string {field}")
    return value


def _call(api_root: str, token: str, method: str, fields: dict[str, str]) -> object:
    request = urllib.request.Request(
        f"{api_root}/bot{token}/{method}",
        data=urllib.parse.urlencode(fields).encode(),
    )
    return _send(request, method)


def _send(request: urllib.request.Request, method: str) -> object:
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            answered = json.load(response)
    except urllib.error.HTTPError as error:
        # Telegram states its refusal in the body of a 4xx, and HTTPError reads
        # as the response it came from.
        answered = json.load(error)
    if not answered.get("ok"):
        raise LookupError(f"{method}: {answered.get('description', answered)}")
    return answered["result"]


def _upload_photo(api_root: str, token: str, photo: Path) -> None:
    """`setMyProfilePhoto` takes the bytes, not a `file_id`."""
    boundary = uuid.uuid4().hex
    content_type = mimetypes.guess_type(photo.name)[0] or "application/octet-stream"
    body = b"".join(
        [
            f'--{boundary}\r\nContent-Disposition: form-data; name="photo"\r\n\r\n'.encode(),
            json.dumps({"type": "static", "photo": "attach://file"}).encode(),
            f'\r\n--{boundary}\r\nContent-Disposition: form-data; name="file";'
            f' filename="{photo.name}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n".encode(),
            photo.read_bytes(),
            f"\r\n--{boundary}--\r\n".encode(),
        ]
    )
    request = urllib.request.Request(
        f"{api_root}/bot{token}/setMyProfilePhoto",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    _send(request, "setMyProfilePhoto")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="send the fields that differ; without it nothing is written",
    )
    parser.add_argument(
        "--photo",
        type=Path,
        help="a .JPG to set as the profile photo, which is never read back and"
        " so is sent whenever this is given",
    )
    parser.add_argument("--api-root", default="https://api.telegram.org")
    arguments = parser.parse_args()

    # The variable the rest of the deployment already carries the token in,
    # rather than an argument, which would put it in this process's `argv`.
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        raise LookupError("TELEGRAM_BOT_TOKEN is missing or empty")

    # Every cap is checked before any request, so an overlong file cannot leave
    # the profile half rewritten.
    wanted = {}
    for field, (filename, _, _, cap) in FIELDS.items():
        value = (HERE / filename).read_text(encoding="utf-8").rstrip("\n")
        if len(value) > cap:
            raise ValueError(
                f"{filename} is {len(value)} characters, over Telegram's {cap}"
            )
        wanted[field] = value

    drifted = False
    for field, (filename, setter, getter, _) in FIELDS.items():
        live = _read(arguments.api_root, token, getter, field)
        if live == wanted[field]:
            print(f"{field}: matches")
            continue

        drifted = True
        print(f"{field}: live {live!r} does not match {filename}")
        if arguments.apply:
            _call(arguments.api_root, token, setter, {field: wanted[field]})
            print(f"{field}: applied")

    if arguments.photo:
        drifted = True
        print(f"photo: {arguments.photo} is not read back, so it cannot be compared")
        if arguments.apply:
            _upload_photo(arguments.api_root, token, arguments.photo)
            print("photo: applied")

    return 1 if drifted and not arguments.apply else 0


if __name__ == "__main__":
    sys.exit(main())
