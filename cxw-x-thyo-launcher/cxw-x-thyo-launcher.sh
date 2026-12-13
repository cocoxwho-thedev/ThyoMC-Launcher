#!/bin/sh
# ThyoMC Launcher — portable entry point (Linux amd64/arm64).
# Run this from the extracted portable tarball: ./cxw-x-thyo-launcher.sh
set -eu

DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)

if ! command -v python3 >/dev/null 2>&1; then
    echo "python3 tidak ditemukan." >&2
    echo "Install: sudo apt install python3 python3-tk python3-pil" >&2
    exit 1
fi

# Tk is a separate package on Debian/Ubuntu; fail with the fix, not a traceback.
if ! python3 -c 'import tkinter' >/dev/null 2>&1; then
    echo "Modul tkinter (GUI) tidak terinstall." >&2
    echo "Install: sudo apt install python3-tk python3-pil" >&2
    exit 1
fi

# Optional but recommended on Debian/Ubuntu: python3-pil gives crisp banner
# scaling. Without it the launcher still runs with its built-in fallback.

exec python3 "$DIR/launcher.py" "$@"
