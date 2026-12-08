"""Score delayed enrollments on a hosted runner. Save only derived squares between runs."""
import gzip
import hashlib
import json
import os
import sys
from collections import Counter

import public_season as season
import strava_sync as sync


def packed(value):
    return gzip.compress(json.dumps(value, separators=(",", ":")).encode(), mtime=0)


def process(job, key):
    athlete = job["athlete"]
    account = sync.SharedStrava(athlete, key, public=True)
    listed = sync.list_rides(account, sync.SEASON_START, sync.SEASON_END)
    # A changed ride set invalidates an incomplete sum, including a ride made private.
    signature = hashlib.sha256(json.dumps([(s.isoformat(), i) for s, i in listed]).encode()).hexdigest()
    endpoint = "/imports/" + job["generation"]
    progress = season.worker(key, endpoint + "/progress") or {}
    if progress.get("list") != signature or progress.get("job") != job["generation"]:
        progress = {}
    cursor = progress.get("cursor", 0)
    squares = Counter({(x,y):points for x,y,points in progress.get("squares", [])})
    enclosed = progress.get("enclosed", 0)
    ids = []

    def checkpoint(done, final):
        nonlocal enclosed
        if ids:
            delta = season.totals(athlete, list(set(ids)))
            if delta["matched"] != len(set(ids)):
                raise sync.SyncError("Incomplete scoring batch.")
            squares.update({(x,y):p for x,y,p in delta["squares"]})
            enclosed = max(enclosed, delta["enclosed"])
            ids.clear()
        data = {"squares":[[x,y,p] for (x,y),p in squares.items()], "enclosed":enclosed}
        if not final:
            data.update({"cursor":done, "list":signature, "job":job["generation"]})
        season.worker(key, endpoint if final else endpoint + "/progress", packed(data))

    for index in range(cursor, len(listed)):
        started, activity = listed[index]
        try:
            sync.import_ride(account, started, activity, season=True, scored_ids=ids)
        except sync.SyncError:
            if index > cursor:
                checkpoint(index, False)
            raise
        if (index + 1) % 25 == 0:
            checkpoint(index + 1, False)
            cursor = index + 1
    checkpoint(len(listed), True)


def main():
    key = os.environ["ENCIRCLE_STANDBY_KEY"]
    jobs = season.worker(key, "/imports")
    if sys.argv[1:] == ["--check"]:
        print("true" if jobs else "false")
        return
    incomplete = False
    for job in jobs:
        try:
            process(job, key)
        except sync.StatusError as error:
            if error.status == 409:  # The primary completed this enrollment.
                continue
            if error.status == 429:
                print("Strava rate limit reached. Progress saved for the next run.")
                return
            incomplete = True
            print(f"An enrollment could not finish (HTTP {error.status}).", file=sys.stderr)
        except sync.SyncError as error:
            incomplete = True
            print(f"An enrollment could not finish: {error}", file=sys.stderr)
    if incomplete:
        sys.exit("Remaining enrollments will be retried.")


if __name__ == "__main__":
    main()
