#!/bin/bash
# Use the unified setup wizard, not a second installer with different defaults.
set -e
cd "$(dirname "$0")"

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

# Older versions accepted a bot name here and bypassed the wizard on launch.
# Keep the convenience entrypoint, but require an explicit launch selection.
case "${1:-}" in
    grimm|bloom|curse|goon)
        echo "Select the requested bot in the setup wizard's profile and launch menus."
        shift
        ;;
esac
exec "${PY[@]}" install.py "$@"
