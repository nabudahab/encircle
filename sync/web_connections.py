"""A temporary hosted queue of authorizations, transferred to the private importer."""

import os
import sys

import psycopg
from psycopg.types.json import Jsonb

from strava_sync import SyncError, client_credentials, locked_state, valid_tokens, write_state


def connect():
    return psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=10)


def initialize():
    with connect() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS strava_connections (
            athlete_id text PRIMARY KEY, tokens jsonb NOT NULL,
            connected_at timestamptz NOT NULL DEFAULT now()
        )""")


def save(tokens):
    try:
        with connect() as db:
            db.execute("""INSERT INTO strava_connections (athlete_id, tokens) VALUES (%s, %s)
                ON CONFLICT (athlete_id) DO UPDATE SET tokens = EXCLUDED.tokens, connected_at = now()""",
                (str(tokens["athlete_id"]), Jsonb(tokens)))
    except psycopg.Error:
        raise SyncError("Unable to save the account connection.") from None


def pull():
    # The queue row is removed only after its private local file has been written durably.
    with locked_state() as directory:
        client_id, _ = client_credentials(directory)
        with connect() as db:
            rows = db.execute("SELECT athlete_id, tokens FROM strava_connections FOR UPDATE").fetchall()
            for athlete_id, tokens in rows:
                if (not valid_tokens(tokens) or str(tokens["athlete_id"]) != athlete_id
                        or tokens.get("client_id") != client_id):
                    raise SyncError("The hosted connection queue contains an invalid account.")
                write_state(directory / f"tokens-{athlete_id}.json", tokens)
                db.execute("DELETE FROM strava_connections WHERE athlete_id = %s", (athlete_id,))
        print(f"Transferred {len(rows)} new or renewed account connections.")


if __name__ == "__main__":
    try:
        pull()
    except (SyncError, psycopg.Error, OSError, KeyError):
        print("Unable to transfer hosted connections. Check DATABASE_URL and local credentials.", file=sys.stderr)
        sys.exit(1)
