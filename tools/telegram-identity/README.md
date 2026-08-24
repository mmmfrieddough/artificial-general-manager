# Telegram identity

Reports whether the bot's Telegram profile matches the copy tracked here, and
applies it when asked.

```bash
python3 apply.py
python3 apply.py --apply
```

`TELEGRAM_BOT_TOKEN` supplies the bot, which is the variable the rest of the
deployment already carries it in and keeps it out of this process's `argv`.

Python standard library only, and it anchors its own path, so it runs from any
directory. Without `--apply` it writes nothing and exits 1 when anything
differs, which is what makes it usable as a check:

```console
$ python3 apply.py
name: live 'stale bot' does not match name.txt
short_description: live '' does not match short-description.txt
description: live '' does not match description.txt

$ python3 apply.py --apply
name: live 'stale bot' does not match name.txt
name: applied
short_description: live '' does not match short-description.txt
short_description: applied
description: live '' does not match description.txt
description: applied
```

## What the three files are

| File | Cap | Where Telegram shows it |
| --- | ---: | --- |
| `name.txt` | 64 | the chat header and the profile |
| `short-description.txt` | 120 | the profile page, and beside the link when the bot is shared |
| `description.txt` | 512 | inside the chat itself, for as long as that chat is empty |
| `photo.jpg` | | the chat list, the chat header, the profile, and mobile notifications |

`description.txt` is the one that carries the most weight. Telegram shows it
only while the conversation has no messages in it, which makes it the whole of
what a new installation presents before it will answer anyone, and it has to
read correctly both for a stranger who will get no reply and for the owner
whose id is not in the allowlist yet.

A cap is checked here before the request goes out, so an overlong rewrite is
named against its file rather than coming back as a rejected field.

## The photo

`photo.svg` is the drawing and `photo.jpg` is what gets uploaded, because
`setMyProfilePhoto` takes a static `.JPG` and nothing else. Redraw by editing
the SVG and rendering it again:

```bash
nix run nixpkgs#librsvg -- photo.svg -w 512 -h 512 -o photo.png
sips -s format jpeg -s formatOptions 90 photo.png --out photo.jpg
```

It is a chalked football on a slate ground, drawn for the size it is actually
seen at. Telegram crops it to a circle in a list of other circles, so the mark
sits well inside the square, carries one shape rather than a scene, and uses
three laces rather than four because four smear into a single block once the
avatar is small enough to sit in a notification.

`--photo <path>` is what sends it. Telegram has no read for a profile photo and
refuses to reuse one it already holds, so unlike the three strings it cannot be
compared: it uploads in full every time the flag is given, and is left entirely
alone when it is not. BotFather's `/setuserpic` does the same job by hand.

## Who runs it

`.github/workflows/deploy.yml` runs `--apply --photo photo.jpg` as its last step, after
everything touching the host, so the identity converges with each deployment
and a refusal here leaves a converged host with a stale profile rather than a
broken one. Run it by hand against the same token when a rewrite should reach
the bot sooner than the next deploy.

## Why this is a tool rather than a checklist

None of it is configuration. The name, the descriptions, and the photo live in
Telegram's account record, so nothing the host deploys reaches them and nothing
notices a rewrite here that was never pushed. A run of this against a live token
is the only thing that can tell the difference, which is why the drift report is
the default and applying is the flag.
