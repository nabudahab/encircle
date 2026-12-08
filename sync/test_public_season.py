import gzip
import json
from datetime import timedelta
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

import public_season as season
import standby
import strava_sync as sync


class PublicSeasonTest(unittest.TestCase):
    def test_both_importers_publish_the_same_squares_and_resume_after_a_rate_limit(self):
        # Set ENCIRCLE_TEST_POSTGRES for an end-to-end check on an isolated database.
        import os
        real_db = os.environ.get("ENCIRCLE_TEST_POSTGRES") == "1"
        job = {"athlete": "999999999999", "rider": str(uuid4()), "generation": str(uuid4())}
        endpoint = "/imports/" + job["generation"]
        files = {}
        calls = []
        limited = False
        rides = [(sync.SEASON_START + timedelta(hours=i), i) for i in (1,2)]
        def worker(key, path, body=None):
            if body is None:
                return files.get(path)
            files[path] = json.loads(gzip.decompress(body))
            return {"ok": True}
        def streams(_self, path, **query):
            nonlocal limited
            activity = int(path.split("/")[2])
            calls.append(activity)
            if activity == 2 and not limited:
                limited = True
                raise sync.StatusError("Strava", 429)
            return {"latlng":{"data":[[40.42,-86.913],[40.421,-86.914]]},"time":{"data":[0,4]}}
        with tempfile.TemporaryDirectory() as tmp, patch.object(season,"worker",side_effect=worker), \
             patch.object(sync,"list_rides",return_value=rides), patch.object(sync.SharedStrava,"get",streams):
            from contextlib import ExitStack
            with ExitStack() as stack:
                if not real_db:
                    def fake_import(_account, _start, activity, *, season, scored_ids):
                        streams(None, f"/activities/{activity}/streams")
                        scored_ids.append(str(activity))
                    stack.enter_context(patch.object(sync,"import_ride",side_effect=fake_import))
                    stack.enter_context(patch.object(season,"totals",side_effect=lambda athlete,ids:
                        {"squares":[[1,2,len(ids)]],"enclosed":0,"matched":len(ids)}))
                with self.assertRaises(sync.StatusError):
                    standby.process(job, "fixture")
                self.assertEqual(files[endpoint+"/progress"]["cursor"], 1)
                standby.process(job, "fixture")
                self.assertEqual(calls, [1,2,2])
                hosted = files[endpoint]
                self.assertTrue(hosted["squares"])
                season.process(job,"fixture",Path(tmp))
                self.assertEqual(files[endpoint],hosted)

    def test_shared_strava_forwards_activity_tickets_and_rate_limit_pauses_until_next_window(self):
        seen_urls = []
        def fake_request(_service, request):
            seen_urls.append(request.full_url)
            if "/activities?" in request.full_url:
                return [{"id": 42, "start_date": "2026-08-01T12:00:00Z", "sport_type": "Ride", "ticket": "sig-42"}]
            return {"latlng": {"data": [[40.42, -86.913], [40.421, -86.914]]}}
        account = sync.SharedStrava("7", "key", public=True)
        with patch.object(sync, "request_json", side_effect=fake_request):
            account.get("/athlete/activities", page=1)
            account.get("/activities/42/streams", keys="latlng,time", key_by_type="true")
        self.assertIn("tickets=1", seen_urls[0])
        self.assertIn("ticket=sig-42", seen_urls[1])
        self.assertEqual(season.rate_limit_reset(1800), 2705)
        self.assertEqual(season.rate_limit_reset(2699), 2705)

        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            sync.write_state(directory / "shared-worker.json", {"import_key": "key"})
            jobs = [{"athlete": "1", "rider": str(uuid4()), "generation": str(uuid4())},
                    {"athlete": "2", "rider": str(uuid4()), "generation": str(uuid4())}]
            attempted = []
            def fail_429(job, _key, _dir):
                attempted.append(job["athlete"])
                raise sync.StatusError("Shared Strava Worker", 429)
            with patch.object(season, "worker", return_value=jobs), \
                 patch.object(season, "process", side_effect=fail_429), \
                 patch.object(season.time, "time", return_value=2000):
                season.run(directory)
                self.assertEqual(attempted, ["1"])
                retries = sync.read_state(directory / "public-retries.json")
                self.assertEqual(retries["_rate_limit_until"], 2705)
                season.run(directory)
                self.assertEqual(attempted, ["1"])
