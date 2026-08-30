#!/usr/bin/env bash
set -euo pipefail

# usage: assemble-workspace.sh <shipped> <seed> <workspace> [<owner> <group>]
#
# Installs the repository-controlled workspace files and seeds the agent's own
# files the first time only.
#
# An owner and a group ask for the enforcement only root can apply: the shipped
# half installed root-owned and immutable, and whatever an earlier run installed
# and this one does not ship retired. Given neither, there is no attribute to
# carry that record, so the shipped half is reinstalled outright and everything
# else in the workspace is left where it is.

shipped=$1
seed=$2
workspace=$3
owner=${4:-}
group=${5:-}

if [ -n "$owner" ]; then
    own_agent() { install -o "$owner" -g "$group" "$@"; }
    # The workspace root stays writable so the agent can write its memory
    # files, and a read-only mode on a file does not help either: the agent's
    # tools replace a file rather than open it for writing. Only the immutable
    # attribute refuses that, and it refuses root too, so every path below
    # clears it first.
    hold_down() { chattr +i "$1"; }
    release() { chattr -i "$1" 2>/dev/null || true; } # absent on a first run
    # The attribute is also what marks a file as this script's: nothing the
    # agent writes carries one.
    retire_unshipped() {
        relative_files "$workspace" | while IFS= read -r relative; do
            if grep -Fxq "$relative" "$shipped_paths"; then
                continue
            fi
            target=$workspace/$relative
            case "$(lsattr -d "$target" | cut -d' ' -f1)" in
            *i*)
                chattr -i "$target"
                rm -f "$target"
                ;;
            esac
        done
    }
else
    own_agent() { install "$@"; }
    hold_down() { :; }
    release() { :; }
    retire_unshipped() { :; }
fi

# `find -printf` is GNU-only, and the local run is not always on a GNU host.
relative_files() {
    local root=$1
    shift
    (cd "$root" && find . "$@" -type f) | sed 's|^\./||'
}

# Beside the workspace rather than inside it: a run that dies partway leaves
# whatever it was staging, and the agent reads everything in its own directory.
staging=$workspace.staging

own_agent -d -m 0750 "$workspace"
rm -rf "$staging"
install -d -m 0700 "$staging"
trap 'rm -rf "$staging"' EXIT

install_shipped() {
    local origin=$1
    local target=$2

    mkdir -p "$(dirname "$target")"
    # Staged and renamed rather than written in place: a converge lands while
    # the agent is answering, and a half-written operating contract reads as a
    # whole one.
    install -m 0444 "$origin" "$staging/staged"
    release "$target"
    mv -f "$staging/staged" "$target"
    hold_down "$target"
}

shipped_paths=$staging/shipped
relative_files "$shipped" >"$shipped_paths"

while IFS= read -r relative; do
    install_shipped "$shipped/$relative" "$workspace/$relative"
done <"$shipped_paths"

retire_unshipped

# A memory file the agent has emptied is repaired by hand: re-seeding it here
# would let a deploy overwrite what the agent wrote.
relative_files "$seed" -maxdepth 1 | while IFS= read -r name; do
    if [ ! -e "$workspace/$name" ]; then
        own_agent -m 0640 "$seed/$name" "$workspace/$name"
    fi
done
