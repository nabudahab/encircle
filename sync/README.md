# Local Strava import

This Python 3.10+ script imports authorized outdoor cycling activities into Encircle. It runs once per command on Linux or macOS and uses only the Python standard library. Run it against your laptop's private Encircle instance at `http://127.0.0.1:3001`. Encircle handles scoring, database writes, and duplicate detection.

## Connect your Strava account

1. Create or open your personal API app and set its **Authorization Callback Domain** to `127.0.0.1`. [Strava API settings](https://www.strava.com/settings/api)
2. From the Encircle project directory, run the following in Bash. Enter the client ID and client secret from your Strava app settings at the prompts. The secret prompt hides what you type.

   ```bash
   read -rp 'Strava client ID: ' STRAVA_CLIENT_ID
   read -rsp 'Strava client secret: ' STRAVA_CLIENT_SECRET
   printf '\n'
   export STRAVA_CLIENT_ID STRAVA_CLIENT_SECRET
   python3 sync/strava_sync.py authorize
   ```

3. Open the printed authorization URL in your laptop browser, sign in to your own Strava account, and grant `activity:read`. Strava redirects the browser to a temporary listener on `127.0.0.1` and the script saves the tokens. This scope covers activities visible to Everyone and Followers, with Strava privacy-zone data excluded. [Strava OAuth documentation](https://developers.strava.com/docs/authentication/)

Use the same environment variables in later shells. For persistent client credentials, put the following JSON in `~/.local/state/encircle-strava/client.json` instead. Create the directory with `mkdir -p -m 700 ~/.local/state/encircle-strava` if needed, open the file in a local editor with `umask 077`, and set file permissions with `chmod 600 ~/.local/state/encircle-strava/client.json`. If your laptop sets `XDG_STATE_HOME`, use its `encircle-strava` subdirectory. The environment variables take precedence when set.

```json
{
  "client_id": "YOUR_CLIENT_ID",
  "client_secret": "YOUR_CLIENT_SECRET"
}
```

## Import the 2026 season

Repeat `authorize` for each consenting athlete (switch Strava accounts in the browser between runs). Each account's tokens and checkpoint are kept separately; existing single-account tokens migrate automatically. Check your [Strava API settings](https://www.strava.com/settings/api) for athlete capacity. Keep the dashboard private and obtain approval for shared display as described in the [project README](../README.md).

Start the local API, then run:

```bash
python3 sync/strava_sync.py import-season --local-only
```

This imports the outdoor GPS rides of all connected accounts from August 1 through December 5, 2026 inclusive, using Indianapolis local time. Rerun to resume interrupted imports or find late uploads. Reload the dashboard to see each athlete's scored Indiana territory. An account with no scored rides does not appear on the map.

## Legacy year-test import

Start the local Encircle API on port `3001` and choose an inclusive start date for the first import. A date means midnight UTC. You can also pass a timestamp with an explicit timezone, such as `2026-11-01T08:00:00-05:00`. [Local API setup](../server/README.md)

```bash
python3 sync/strava_sync.py import --local-only --since 2026-11-01
```

For subsequent imports, or to resume an interrupted import, run the same command without `--since`.

```bash
python3 sync/strava_sync.py import --local-only
```

The importer paginates through Strava activities in 30-day windows, processes rides oldest first, and checkpoints each completed ride. Routine imports also check the seven days preceding the last completed cutoff for late uploads. Once an import finishes, pass `--since` to replay rides from that date, including history before your original start date. Encircle identifies repeats by track and start time and replaces the saved awards if the scoring rules have changed. Ride edits, removals, and visibility changes require separate reconciliation.

The importer includes outdoor road, mountain bike, gravel, e-bike, e-mountain bike, handcycle, and velomobile rides. It skips indoor trainer rides, virtual rides, manual entries, and rides without usable GPS. It sends longitude and latitude in that order, splitting at invalid samples, backwards time, gaps over 60 seconds, or jumps over 500 meters. Missing time streams still allow splitting by distance. Segments need at least two distinct consecutive points. [Strava API reference](https://developers.strava.com/docs/reference/)

Tokens and checkpoint metadata are stored in `~/.local/state/encircle-strava` or `$XDG_STATE_HOME/encircle-strava`. The directory is private and generated files are owner-only. The importer saves rotated tokens as Strava refreshes them. GPS samples are held in memory for the import and sent only to the local Encircle API. Each run prints activity IDs and outcomes, followed by totals. Rides that earn zero Indiana awards are reported as `no score`.

Strava activity requests and Encircle posts get up to three attempts on network failures and temporary server failures. A rate limit with a `Retry-After` of at most 10 seconds gets retried, while a longer or unspecified wait exits so you can resume later. For an expired or revoked OAuth grant that Strava cannot refresh, run `authorize` again and then resume. [Strava rate limits](https://developers.strava.com/docs/rate-limits/)

## Offline tests

```bash
python3 -B -m unittest discover -s sync -v
```

The tests use fake credentials and loopback mock endpoints for OAuth, Strava, and Encircle.

## Remote connection-only portal

Friends can authorize in a mobile browser without installing anything. The portal obtains consent and exchanges each authorization code, but never exposes the private ride API or automatically imports rides.

For a free Render deployment, use the repository's `render.yaml` Blueprint. Set the existing Strava client ID and secret as environment secrets, and set the Strava application's Authorization Callback Domain to the resulting Render hostname. Send friends the HTTPS portal URL. The free Render database expires after 30 days, so transfer the connections before then. Do not store raw GPS tracks or existing ride data on Render.

After friends have connected, use the Render database's **external** connection string with TLS (append `sslmode=require` if absent) to transfer their accounts into your existing private state directory. Install the optional connection dependency in a virtual environment:

```bash
python3 -m venv ~/.local/state/encircle-strava/venv
~/.local/state/encircle-strava/venv/bin/pip install -r sync/requirements.txt
read -rsp 'Hosted database URL: ' DATABASE_URL; printf '\n'; export DATABASE_URL
~/.local/state/encircle-strava/venv/bin/python sync/web_connections.py
unset DATABASE_URL
python3 sync/strava_sync.py import-season --local-only
```

A successfully transferred queue entry is removed from the hosted database. The local token file and checkpoint remain private. Do not publish the shared territory map without confirming the applicable Strava data-use permissions.

## Shared Graltitude callback (preferred)
Encircle uses the existing Graltitude Worker hostname without changing the Strava callback domain. Visit `https://graltitude-desktop-sync.graltitude.workers.dev/encircle` once the new route is deployed. The separate Encircle enrollment records consent for the season; the Worker holds the shared app's refresh tokens so Graltitude and Encircle don't rotate copies independently.

After friends have joined, run `python3 sync/strava_sync.py import-shared-season --local-only`. The organizer import key is stored in owner-only `shared-worker.json` in the existing state directory. This command imports only the separately enrolled athletes, not everyone who uses Graltitude. It never transfers their access or refresh tokens to the laptop. The older `import-season` command is for standalone local authorizations; avoid refreshing a local copy for an athlete who is also connected to the shared Worker.
