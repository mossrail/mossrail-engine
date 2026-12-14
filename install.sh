#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C

source_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
prefix="${PREFIX:-${HOME}/.local}"
jobs="${JOBS:-2}"
allow_apt=false
global=false
while (( $# )); do
    case "$1" in
        --prefix) prefix="${2:?--prefix expects a path}"; shift ;;
        --apt) allow_apt=true ;;
        --global) global=true ;;
        --help)
            printf '%s\n' 'Usage: ./install.sh [--prefix DIR | --global] [--apt]' \
                'Defaults to PREFIX or ~/.local. APT and installation in /usr/local are explicit options.'
            exit 0 ;;
        *) printf 'Unknown option: %s\n' "$1" >&2; exit 1 ;;
    esac
    shift
done
if "$global"; then prefix=/usr/local; fi
if [[ "$prefix" == /usr || "$prefix" == /usr/local ]] && ! "$global"; then
    printf '%s\n' 'Use --global for /usr/local, or select a writable prefix.' >&2
    exit 1
fi
packages=(build-essential zlib1g-dev)
missing=()
for package in "${packages[@]}"; do
    status="$(dpkg-query -W -f='${Status}' "$package" 2>/dev/null || true)"
    if [[ "$status" != 'install ok installed' ]]; then
        missing+=("$package")
    fi
done

privileged() {
    if (( EUID == 0 )); then
        "$@"
    elif command -v sudo >/dev/null; then
        sudo "$@"
    else
        printf 'Root privileges required for %s.\n' "$1" >&2
        return 1
    fi
}

if (( ${#missing[@]} )); then
    if ! "$allow_apt"; then
        printf 'Missing Debian packages: %s. Use --apt to authorize installation.\n' "${missing[*]}" >&2
        exit 1
    fi
    privileged apt-get update
    privileged apt-get install -y --no-install-recommends "${missing[@]}"
fi

make -C "$source_dir" -j "$jobs" BUILD_DIR=build/release CXXFLAGS='-O2 -DNDEBUG'
candidate="$source_dir/build/release/engine"
headers="$(readelf -l "$candidate")"
if [[ "$headers" == *INTERP* ]]; then
    printf 'Expected a statically linked executable.\n' >&2
    exit 1
fi

smoke="$(mktemp -d)"
trap 'rm -rf -- "$smoke"' EXIT
"$candidate" --new "$smoke/test_game" --template platformer
"$candidate" --validate "$smoke/test_game" --input "$smoke/test_game/input.json"
"$candidate" --project "$smoke/test_game" --frames 120 --input "$smoke/test_game/input.json" \
    --capture 24 --out "$smoke/renders"
"$candidate" review verify --in "$smoke/renders"

destination="$prefix/bin"
if "$global"; then
    privileged install -d -- "$destination"
    privileged install -m 0755 -- "$candidate" "$destination/engine"
else
    install -d -- "$destination"
    install -m 0755 -- "$candidate" "$destination/engine"
fi
"$destination/engine" --version
printf 'Installed %s. Decoded PNG, GIF and WAV match the smoke scene.\n' "$destination/engine"
