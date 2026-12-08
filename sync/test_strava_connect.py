import http.client
from http.server import ThreadingHTTPServer
import threading
import unittest
from urllib.parse import parse_qs, urlencode, urlsplit

from strava_connect import handler_for


class ConnectTests(unittest.TestCase):
    def test_can_connect_only_after_consent_and_matching_oauth_state(self):
        saved = []
        origin = "https://encircle.example"
        with ThreadingHTTPServer(("127.0.0.1", 0), handler_for(origin, "123", saved.append)) as server:
            thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
            thread.start()
            try:
                def request(method, path, body=None, headers=None):
                    with_connection = http.client.HTTPConnection("127.0.0.1", server.server_port)
                    try:
                        with_connection.request(method, path, body, headers or {})
                        response = with_connection.getresponse()
                        return response.status, dict(response.getheaders()), response.read()
                    finally:
                        with_connection.close()

                self.assertEqual(request("GET", "/connect")[0], 200)
                self.assertEqual(request("GET", "/api/game")[0], 404)
                self.assertEqual(request("POST", "/authorize", "consent=yes", {"Origin": "https://other.example"})[0], 403)
                self.assertEqual(request("POST", "/authorize", "consent=no", {"Origin": origin})[0], 400)
                status, headers, _ = request("POST", "/authorize", "consent=yes", {"Origin": origin})
                self.assertEqual(status, 303)
                query = parse_qs(urlsplit(headers["Location"]).query)
                self.assertEqual(query["redirect_uri"], [origin + "/callback"])
                self.assertEqual(query["scope"], ["activity:read"])
                self.assertIn("Secure; HttpOnly; SameSite=Lax", headers["Set-Cookie"])
                cookie = headers["Set-Cookie"].split(";", 1)[0]
                callback = "/callback?" + urlencode({"state": query["state"][0], "scope": "activity:read", "code": "fake-code"})
                self.assertEqual(request("GET", callback)[0], 400)
                self.assertEqual(request("GET", callback.replace("activity%3Aread", "activity%3Aread_all"), headers={"Cookie": cookie})[0], 400)
                self.assertEqual(request("GET", callback.replace(query["state"][0], "forged"), headers={"Cookie": "encircle_oauth=forged"})[0], 400)
                self.assertEqual(saved, [])
                status, headers, body = request("GET", callback, headers={"Cookie": cookie})
                self.assertEqual(status, 200)
                self.assertIn(b"Strava connected", body)
                self.assertIn("Max-Age=0", headers["Set-Cookie"])
                self.assertEqual(saved, ["fake-code"])
            finally:
                server.shutdown()
                thread.join()
