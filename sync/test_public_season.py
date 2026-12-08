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
