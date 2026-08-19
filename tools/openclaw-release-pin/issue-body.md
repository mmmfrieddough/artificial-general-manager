<!-- openclaw-release-pin __RELEASE__ -->

nix-openclaw published __RELEASE__. `flake.nix` pins __PIN__.

This arrives as an issue rather than as a pull request because Renovate produces
no update for a flake input pinned to a tag, and because moving this pin is not
a routine bump. `tools/openclaw-release-pin/README.md` carries both reasons and
the evidence behind them.

Revalidate before moving it. The dated observations under `docs/research/` were
taken against the pinned build, and each document that moves with the pin says
so in its own revalidation section. `docs/research/openclaw-release-pin.md`
records what this pin is and what it clears. The security floor is a lower
bound, so a newer release clears it by construction and the open question is
whether a newer advisory has raised it.

The change itself is `flake.nix` and then `nix flake update nix-openclaw`, in
that order, so that the lock follows the declaration.

https://github.com/openclaw/nix-openclaw/releases/tag/__RELEASE__

This issue carries labels but no milestone and no tracker, so it is intake until
a human places it. Renaming, relabeling, and placing it are all safe: the
workflow that filed it looks for the marker in this body, so nothing further
arrives for __RELEASE__, and closing it without moving the pin is how a release
gets declined.
