#!/bin/sh
# Container entrypoint for the backend.
#
# Platforms such as Railway mount the data volume owned by root, but the app runs as the
# unprivileged "appuser". When started as root, this script gives appuser write access to the
# data and documents folders, then drops privileges before running the real command.
set -eu

DATA_DIR="${DATA_DIR:-/app/data}"
APP_UID="${APP_UID:-10001}"
DOCUMENTS_ROOT="${DOCUMENTS_ROOT:-/app/documents}"

mkdir -p "$DATA_DIR/uploads/profile_pictures" 2>/dev/null || true

if [ "$(id -u)" = "0" ]; then
    if ! chown -R "$APP_UID:$APP_UID" "$DATA_DIR" "$DOCUMENTS_ROOT" 2>/dev/null; then
        echo "warning: could not change ownership of $DATA_DIR or $DOCUMENTS_ROOT" >&2
    fi
    exec setpriv --reuid="$APP_UID" --regid="$APP_UID" --clear-groups "$@"
fi

exec "$@"
