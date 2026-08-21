# usage: agm-assemble-workspace <shipped> <seed> <workspace> <owner> <group>
#
# Installs the repository-controlled workspace files immutable, retires the
# ones an earlier run installed and this one does not ship, and seeds the
# agent's own files the first time only.
#
# The text of a `writeShellApplication`, which supplies the shebang and
# `set -euo pipefail`.

shipped=$1
seed=$2
workspace=$3
owner=$4
group=$5

# Beside the workspace rather than inside it: a run that dies partway leaves
# whatever it was staging, and the agent reads everything in its own directory.
staging=$workspace.staging

install -d -m 0750 -o "$owner" -g "$group" "$workspace"
rm -rf "$staging"
install -d -m 0700 -o root -g root "$staging"
trap 'rm -rf "$staging"' EXIT

# The workspace root stays writable so the agent can write its memory files,
# and a read-only mode on a file does not help either: the agent's tools
# replace a file rather than open it for writing. Only the immutable attribute
# refuses that, and it refuses root too, so every path below clears it first.
install_immutable() {
    local origin=$1
    local target=$2

    mkdir -p "$(dirname "$target")"
    # Staged and renamed rather than written in place: a converge lands while
    # the agent is answering, and a half-written operating contract reads as a
    # whole one.
    install -m 0444 -o root -g root "$origin" "$staging/staged"
    chattr -i "$target" 2>/dev/null || true # absent on a first run
    mv -f "$staging/staged" "$target"
    chattr +i "$target"
}

is_immutable() {
    case "$(lsattr -d "$1" | cut -d' ' -f1)" in
    *i*) return 0 ;;
    *) return 1 ;;
    esac
}

shipped_paths=$staging/shipped
find "$shipped" -type f -printf '%P\n' >"$shipped_paths"

while IFS= read -r relative; do
    install_immutable "$shipped/$relative" "$workspace/$relative"
done <"$shipped_paths"

# The immutable attribute is what marks a file as this script's: nothing the
# agent writes carries one.
find "$workspace" -type f -printf '%P\n' | while IFS= read -r relative; do
    if grep -Fxq "$relative" "$shipped_paths"; then
        continue
    fi
    target=$workspace/$relative
    if is_immutable "$target"; then
        chattr -i "$target"
        rm -f "$target"
    fi
done

# A memory file the agent has emptied is repaired by hand: re-seeding it here
# would let a deploy overwrite what the agent wrote.
find "$seed" -maxdepth 1 -type f -printf '%P\n' | while IFS= read -r name; do
    if [ ! -e "$workspace/$name" ]; then
        install -m 0640 -o "$owner" -g "$group" "$seed/$name" "$workspace/$name"
    fi
done
