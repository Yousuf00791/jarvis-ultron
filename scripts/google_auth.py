"""One-time Google OAuth (loopback) for Gmail/Calendar.

1. Google Cloud Console -> enable Gmail + Calendar APIs -> create an OAuth
   "Desktop app" client -> download client_secret.json
2. Run: python scripts/google_auth.py [path/to/client_secret.json]
3. Browser opens, you approve, token is saved to data/google_token.json
   (gitignored). Refresh tokens are stored so access renews automatically.
"""
from __future__ import annotations

import json
import sys
import threading
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly",
          "https://www.googleapis.com/auth/gmail.compose",
          "https://www.googleapis.com/auth/calendar"]
REDIRECT = "http://127.0.0.1:8765/"
OUT = "data/google_token.json"


def main(secret_path: str = "client_secret.json") -> int:
    with open(secret_path, encoding="utf-8") as f:
        cfg = json.load(f)
    creds = cfg.get("installed") or cfg.get("web") or {}
    client_id, client_secret = creds["client_id"], creds["client_secret"]

    code_holder: dict = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            code_holder["code"] = (qs.get("code") or [""])[0]
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"Jarvis-Ultron connected. You can close this tab.")

        def log_message(self, *a):
            pass

    server = HTTPServer(("127.0.0.1", 8765), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    auth_url = ("https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": client_id, "redirect_uri": REDIRECT, "response_type": "code",
        "scope": " ".join(SCOPES), "access_type": "offline", "prompt": "consent"}))
    print("Opening browser for Google approval...")
    webbrowser.open(auth_url)
    for _ in range(300):
        if code_holder.get("code"):
            break
        threading.Event().wait(1)
    server.shutdown()
    if not code_holder.get("code"):
        print("Timed out waiting for approval.", file=sys.stderr)
        return 1

    body = urllib.parse.urlencode({
        "code": code_holder["code"], "client_id": client_id, "client_secret": client_secret,
        "redirect_uri": REDIRECT, "grant_type": "authorization_code"}).encode()
    req = urllib.request.Request("https://oauth2.googleapis.com/token", data=body)
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 - fixed Google endpoint
        token = json.loads(resp.read())
    import os
    import time

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    record = {"access_token": token["access_token"], "refresh_token": token.get("refresh_token", ""),
              "client_id": client_id, "client_secret": client_secret,
              "expires_at": time.time() + int(token.get("expires_in", 3600))}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(record, f, indent=2)
    print(f"Saved {OUT}. Google tools are ready (try: 'check my email').")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "client_secret.json"))
