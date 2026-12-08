#!/bin/sh
set -eu
state="${XDG_STATE_HOME:-$HOME/.local/state}/encircle"
control="$state/postgres/usr/lib/postgresql/16/bin/pg_ctl"
if ! "$control" status -D "$state/pgdata" >/dev/null; then
  "$control" start -w -D "$state/pgdata" -l "$state/postgres.log" -o "-c listen_addresses= -c unix_socket_directories=$state/socket"
fi
