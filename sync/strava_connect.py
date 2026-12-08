#!/usr/bin/env python3
"""Public-facing OAuth connection portal; the private ride API stays separate."""

from http.cookies import SimpleCookie, CookieError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from html import escape
import hashlib
import hmac
import os
import secrets
import time
from urllib.parse import parse_qs, urlencode, urlsplit

from strava_sync import SCOPE, STRAVA_OAUTH, Strava, SyncError, locked_state, valid_scope, exchange_tokens

COOKIE = "encircle_oauth"
MAX_AGE = 600


def page(title, message, action=""):
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)} · Encircle</title><style>
:root{{font:16px/1.55 system-ui,sans-serif;color:#20372d;background:#f4f4ec}}
*{{box-sizing:border-box}} body{{margin:0;padding:24px}} main{{max-width:520px;margin:9vh auto}}
.brand{{font-size:24px;font-weight:750;letter-spacing:-.04em}} h1{{font-size:clamp(32px,7vw,48px);line-height:1.1;letter-spacing:-.04em;margin:36px 0 16px}}
p{{color:#59665c}} .button{{display:inline-block;padding:13px 20px;border:0;border-radius:8px;background:#243e33;color:#fffef9;font:inherit;font-weight:700;cursor:pointer;text-decoration:none}}
button:focus-visible,a:focus-visible{{outline:3px solid #bc8e3b;outline-offset:3px}} label{{display:flex;gap:10px;align-items:start;margin:24px 0}} input{{width:20px;height:20px;flex:none;accent-color:#243e33}}
</style></head><body><main><div class="brand">encircle.</div><h1>{escape(title)}</h1><p>{escape(message)}</p>{action}</main></body></html>""".encode()


def handler_for(origin, client_id, save_connection):
    state_key = secrets.token_bytes(32)

    def sign(message):
        return hmac.new(state_key, message.encode(), hashlib.sha256).hexdigest()

    def new_state():
        payload = f"{int(time.time())}.{secrets.token_urlsafe(32)}"
        return f"{payload}.{sign(payload)}"

    def valid_state(state):
        try:
            timestamp, nonce, signature = state.split(".")
            return (0 <= time.time() - int(timestamp) <= MAX_AGE
                    and secrets.compare_digest(sign(f"{timestamp}.{nonce}"), signature))
        except (ValueError, TypeError):
            return False

    class ConnectHandler(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(10)
            super().setup()

        def log_message(self, *_):
            # OAuth callbacks contain temporary authorization codes; never log URLs.
            pass

        def reply(self, status, body, headers=()):
            self.send_response(status)
            for name, value in (
                ("Content-Type", "text/html; charset=utf-8"),
                ("Content-Length", str(len(body))),
                ("Cache-Control", "no-store"),
                ("Referrer-Policy", "strict-origin"),
                ("X-Content-Type-Options", "nosniff"),
                ("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; form-action 'self' https://www.strava.com; frame-ancestors 'none'"),
                *headers,
            ):
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def redirect(self, url, cookie):
            self.reply(303, b"", (("Location", url), ("Set-Cookie", cookie)))

        def do_GET(self):
            url = urlsplit(self.path)
            if url.path in ("/", "/connect"):
                self.reply(200, page("Connect your Strava account",
                    "Purdue Cycling Club territory season · August 1–December 5, 2026. Connecting grants read-only access to eligible cycling activities. No rides are fetched until the organizer starts the import.",
                    '<form action="/authorize" method="post"><label><input type="checkbox" name="consent" value="yes" required> I agree to let Encircle use my eligible outdoor rides to calculate my Indiana territory and share my derived scores with the organizer for this season.</label><button class="button">Connect with Strava</button></form>'))
                return
            if url.path != "/callback":
                self.reply(404, page("Page not found", "Return to the connection page."))
                return
            query = parse_qs(url.query)
            jar = SimpleCookie()
            try:
                jar.load(self.headers.get("Cookie", ""))
            except CookieError:
                pass
            state = jar.get(COOKIE)
            received = query.get("state", [])
            codes = query.get("code", [])
            scopes = query.get("scope", [])
            clear = (("Set-Cookie", f"{COOKIE}=; Path=/callback; Max-Age=0; Secure; HttpOnly; SameSite=Lax"),)
            if (state is None or len(received) != 1 or
                    not secrets.compare_digest(state.value.encode(), received[0].encode()) or not valid_state(state.value) or
                    len(codes) != 1 or not codes[0] or len(scopes) != 1 or not valid_scope(scopes[0]) or "error" in query):
                self.reply(400, page("Connection not completed", "Please return to the connection page and try again.",
                    '<a class="button" href="/connect">Try again</a>'), clear)
                return
            try:
                save_connection(codes[0])
            except (SyncError, OSError):
                self.reply(503, page("Unable to connect", "Please try again in a moment or contact the organizer.",
                    '<a class="button" href="/connect">Try again</a>'), clear)
                return
            self.reply(200, page("Strava connected", "Your account is connected. The organizer will import season rides after everyone has joined. You can close this page."), clear)

        def do_POST(self):
            if self.path != "/authorize" or self.headers.get("Origin") != origin:
                self.reply(403, page("Request not allowed", "Return to the connection page."))
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 256:
                    raise ValueError
                params = parse_qs(self.rfile.read(length).decode())
            except (ValueError, UnicodeError):
                self.reply(400, page("Invalid request", "Return to the connection page."))
                return
            if params.get("consent") != ["yes"]:
                self.reply(400, page("Consent required", "Return to the connection page and confirm consent."))
                return
            state = new_state()
            query = urlencode({"client_id": client_id, "response_type": "code",
                "redirect_uri": origin + "/callback", "scope": SCOPE, "approval_prompt": "force", "state": state})
            self.redirect(f"{STRAVA_OAUTH}/authorize?{query}",
                f"{COOKIE}={state}; Path=/callback; Max-Age={MAX_AGE}; Secure; HttpOnly; SameSite=Lax")

    return ConnectHandler


def main():
    origin = (os.environ.get("ENCIRCLE_CONNECT_ORIGIN") or os.environ.get("RENDER_EXTERNAL_URL") or "").rstrip("/")
    parsed = urlsplit(origin)
    if parsed.scheme != "https" or not parsed.hostname or parsed.path or parsed.query or parsed.fragment or parsed.username:
        raise SystemExit("Set ENCIRCLE_CONNECT_ORIGIN to the public HTTPS origin.")
    if os.environ.get("DATABASE_URL"):
        from web_connections import initialize, save
        client_id = os.environ["STRAVA_CLIENT_ID"]
        client_secret = os.environ["STRAVA_CLIENT_SECRET"]
        initialize()

        def save_connection(code):
            save(exchange_tokens(client_id, client_secret, "authorization_code", code=code))
    else:
        with locked_state() as directory:
            client_id = Strava(directory).client_id

        def save_connection(code):
            with locked_state() as directory:
                Strava(directory).exchange("authorization_code", code=code)
    port = int(os.environ.get("PORT", os.environ.get("ENCIRCLE_CONNECT_PORT", "3002")))
    bind = "0.0.0.0" if os.environ.get("RENDER") == "true" else "127.0.0.1"
    with ThreadingHTTPServer((bind, port), handler_for(origin, client_id, save_connection)) as server:
        print(f"Connection portal listening on {bind}:{port} for {origin}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
