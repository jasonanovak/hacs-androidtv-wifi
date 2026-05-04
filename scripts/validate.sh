#!/usr/bin/env bash
# Run hassfest against the androidtv_wifi integration locally.
#
# First time: creates /tmp/hassfest-venv with `homeassistant` + `ruff` + `tqdm`
# (~5 min download). Subsequent runs reuse the venv.
#
# Requires a Home Assistant Core checkout adjacent to this repo
# (../core, on the branch you want hassfest to run from).

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CORE_DIR="${HA_CORE_DIR:-${REPO_ROOT}/../core}"
VENV_DIR="${HASSFEST_VENV:-/tmp/hassfest-venv}"
INTEGRATION_PATH="${REPO_ROOT}/custom_components/androidtv_wifi"

if [[ ! -d "$CORE_DIR/script/hassfest" ]]; then
    echo "ERROR: HA Core checkout not found at $CORE_DIR" >&2
    echo "Set HA_CORE_DIR to a path containing script/hassfest/." >&2
    exit 1
fi

if [[ ! -d "$VENV_DIR" ]]; then
    echo "Creating venv at $VENV_DIR (one-time setup)..."
    python3 -m venv "$VENV_DIR"
    "$VENV_DIR/bin/pip" install --upgrade pip
    "$VENV_DIR/bin/pip" install homeassistant ruff tqdm
    # hassfest needs a slightly newer PyJWT than HA pins — installed last so it wins.
    "$VENV_DIR/bin/pip" install --upgrade pyjwt
fi

cd "$CORE_DIR"
PATH="$VENV_DIR/bin:$PATH" \
    "$VENV_DIR/bin/python" -m script.hassfest \
    --action validate \
    --integration-path "$INTEGRATION_PATH"
