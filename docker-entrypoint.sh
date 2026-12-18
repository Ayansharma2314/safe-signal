#!/bin/sh
set -eu

# The SQLite database lives on a named volume. Ensure the unprivileged app user
# can create the database and WAL files even if the volume was initialised by
# a different Docker version or platform. Then drop root privileges.
if [ "$(id -u)" = "0" ]; then
    mkdir -p /data
    chown -R safesignal:safesignal /data
    exec gosu safesignal "$@"
fi

exec "$@"
