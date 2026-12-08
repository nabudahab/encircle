"""Process durable public enrollment jobs using Encircle's existing local PostgreSQL scorer."""
import gzip
import json
import sys
import time
import uuid
from urllib.request import Request

import strava_sync as sync


def worker(key, path, body=None):
    headers = {"Authorization": f"Bearer {key}", "User-Agent": "Encircle/1.0 (season importer)"}
    if body is not None:
        headers["Content-Type"] = "application/octet-stream"
    return sync.request_json("Encircle Worker", Request(sync.SHARED_WORKER + path, headers=headers, data=body))


def totals(athlete, ids):
    query = json.dumps({"athlete": athlete, "ids": ids}).encode()
    return sync.request_json("Encircle API", Request(sync.ENCIRCLE_RIDES.replace("/rides", "/season/territory"),
                                 headers={"Content-Type": "application/json"}, data=query))


def process(job, key, directory):
    athlete = job["athlete"]
    generation = str(uuid.UUID(job["generation"]))
    rider = str(uuid.UUID(job["rider"]))
    if not isinstance(athlete, str) or not athlete.isascii() or not athlete.isdecimal():
        raise sync.SyncError("Invalid season enrollment.")
    strava = sync.SharedStrava(athlete, key, public=True)
    listed = sync.list_rides(strava, sync.SEASON_START, sync.SEASON_END)
    checkpoint = directory / f"public-{rider}.json"
    cached = sync.read_state(checkpoint) or {}
    # Never reuse organizer-only checkpoints. Refresh GPS scores periodically and
    # always restrict publication to the *current* list of public season rides.
    entries = cached.get("rides", {})
    valid = {}
    print(f"Checking {len(listed)} eligible rides for one rider.", flush=True)
    for started, activity in listed:
        activity = str(activity)
        saved = entries.get(activity)
        if not saved or saved["start"] != started.isoformat() or saved["checked"] < time.time() - 5 * 86400:
            scored = []
            sync.import_ride(strava, started, activity, season=True, scored_ids=scored)
            saved = {"start": started.isoformat(), "checked": int(time.time()), "ids": scored}
            entries[activity] = saved
            sync.write_state(checkpoint, {"generation": generation, "rides": entries})
        valid[activity] = saved
    ids = sorted({score for entry in valid.values() for score in entry["ids"]})
    territory = totals(athlete, ids)
    if territory.pop("matched") != len(ids):
        checkpoint.unlink(missing_ok=True)
        raise sync.SyncError("Local scores changed. The next import will rebuild this rider.")
    body = gzip.compress(json.dumps(territory, separators=(",", ":")).encode(), mtime=0)
    worker(key, "/imports/" + generation, body)
    sync.write_state(checkpoint, {"generation": generation, "rides": valid})
    print(f"Published {len(listed)} eligible rides, {len(territory['squares'])} scored squares.", flush=True)


def rate_limit_reset(now=None):
    current = int(time.time() if now is None else now)
    return (current // 900 + 1) * 900 + 5


def run(directory):
    key = (sync.read_state(directory / "shared-worker.json") or {}).get("import_key")
    if not key:
        raise sync.SyncError("Shared worker credential missing.")
    retry_file = directory / "public-retries.json"
    retries = sync.read_state(retry_file) or {}
    if retries.get("_rate_limit_until", 0) > time.time():
        return
    jobs = worker(key, "/imports")
    due = {j["generation"] for j in jobs}
    retries = {g: after for g, after in retries.items() if g in due}
    for job in jobs:
        generation = job["generation"]
        if retries.get(generation, 0) > time.time():
            continue
        try:
            process(job, key, directory)
            retries.pop(generation, None)
        except sync.SyncError as e:
            if isinstance(e, sync.StatusError) and e.status == 429:
                retry_at = rate_limit_reset()
                retries["_rate_limit_until"] = retry_at
                sync.write_state(retry_file, retries)
                delay = max(0, retry_at - int(time.time()))
                print(f"Import paused for {delay}s until next Strava window: {e}", file=sys.stderr, flush=True)
                break
            delay = 120
            retries[generation] = int(time.time()) + delay
            print(f"Import paused for {delay}s: {e}", file=sys.stderr, flush=True)
        sync.write_state(retry_file, retries)


if __name__ == "__main__":
    try:
        with sync.locked_state() as directory:
            run(directory)
    except (sync.SyncError, OSError) as error:
        sys.exit(str(error))
