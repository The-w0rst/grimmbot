#!/bin/bash
# Use the same safe updater as the interactive installer.
set -e

if [ ! -f install.py ]; then
    echo "Run this script from the repository root." >&2
    exit 1
fi

if [ -x .venv/bin/python ]; then
    PY=(.venv/bin/python)
elif [ -x .venv/Scripts/python.exe ]; then
    PY=(.venv/Scripts/python.exe)
elif command -v python3 >/dev/null 2>&1; then
    PY=(python3)
elif command -v py >/dev/null 2>&1; then
    PY=(py -3)
else
    PY=(python)
fi

# install.py refuses dirty checkouts, fast-forwards only and repairs dependencies.
# It does not reconfigure bot tokens, alter Discord or restart processes.
exec "${PY[@]}" install.py --update "$@"
