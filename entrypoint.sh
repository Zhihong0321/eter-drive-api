#!/bin/sh
# Materialize rclone config from a Railway variable, then serve S3 over Google Drive.
#
# Why materialize instead of storing the file on the volume alone:
# a Railway Volume is not a backup. The variable store is the source of truth
# and survives volume loss. The volume is just a cache / working copy.
set -eu

CONF_PATH="${RCLONE_CONFIG:-/data/rclone.conf}"
PORT_TO_BIND="${PORT:-9000}"

# --- 1. Materialize OAuth config -------------------------------------------
if [ -n "${RCLONE_CONF_B64:-}" ]; then
    echo "[entrypoint] writing rclone config from RCLONE_CONF_B64"
    printf '%s' "$RCLONE_CONF_B64" | base64 -d > "$CONF_PATH"
    chmod 600 "$CONF_PATH"
elif [ -f "$CONF_PATH" ]; then
    echo "[entrypoint] using existing config at $CONF_PATH"
else
    echo "[entrypoint] FATAL: no RCLONE_CONF_B64 and no config at $CONF_PATH" >&2
    echo "[entrypoint] Set RCLONE_CONF_B64 to the base64 of your rclone.conf" >&2
    exit 1
fi

# --- 2. Fail fast on required secrets --------------------------------------
if [ -z "${S3_AUTH_KEY:-}" ]; then
    echo "[entrypoint] FATAL: S3_AUTH_KEY is not set (expected 'KEYID,SECRET')" >&2
    exit 1
fi

# --- 3. Serve ---------------------------------------------------------------
# Bind 0.0.0.0 so Railway can route to it. Reachability is controlled by
# private networking, NOT by the bind address.
echo "[entrypoint] starting rclone serve s3 on 0.0.0.0:${PORT_TO_BIND}"

exec rclone serve s3 \
    --config "$CONF_PATH" \
    --addr "0.0.0.0:${PORT_TO_BIND}" \
    --auth-key "$S3_AUTH_KEY" \
    --vfs-cache-mode off \
    "${RCLONE_REMOTE:-gcrypt:}"
