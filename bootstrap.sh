#!/bin/bash
# Quick install script for Grimmbot with progress messages
set -e

REPO_URL="https://github.com/The-w0rst/grimmbot.git"
TARGET_DIR="grimmbot"
BRANCH="${GRIMMBOT_BRANCH:-main}"

TOTAL=3
step=1

echo "Step ${step}/${TOTAL}: Checking prerequisites..."
((step++))
if ! command -v git >/dev/null 2>&1; then
    echo "git is required but not installed." >&2
    exit 1
fi

if command -v python3 >/dev/null 2>&1; then
    PY=python3
elif command -v py >/dev/null 2>&1; then
    PY="py -3"
else
    echo "Python 3.10+ is required." >&2
    exit 1
fi

if ! $PY -m pip --version >/dev/null 2>&1; then
    echo "pip is required but not installed for $PY." >&2
    exit 1
fi

echo "Step ${step}/${TOTAL}: Cloning repository..."
((step++))
if [ ! -d .git ] || [ ! -f install.py ]; then
    if [ ! -d "$TARGET_DIR" ]; then
        git clone --branch "$BRANCH" "$REPO_URL" "$TARGET_DIR"
    fi
    cd "$TARGET_DIR"
fi

echo "Step ${step}/${TOTAL}: Opening the Goon Squad setup wizard..."
exec $PY install.py
