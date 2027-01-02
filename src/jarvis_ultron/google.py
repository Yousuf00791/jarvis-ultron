"""Gmail + Calendar via Google APIs (stdlib urllib, OAuth token file).

Setup: run scripts/google_auth.py once with a Google Cloud OAuth
"Desktop app" client_secret.json to create data/google_token.json.
Tools degrade with setup instructions when no token is configured.
"""
from __future__ import annotations

import json
import threading
import time
import urllib.parse
import urllib.request


class GoogleNotConfigured(RuntimeError):
    pass


class GoogleClient:
    def __init__(self, token_path: str = "data/google_token.json", opener=None):
        self.token_path = token_path
        self._opener = opener or urllib.request.urlopen
        self._token: dict | None = None
        self._lock = threading.RLock()

    def _load_token(self) -> dict:
        with self._lock:
            if self._token is None:
                try:
                    with open(self.token_path, encoding="utf-8") as f:
                        self._token = json.load(f)
                except (OSError, ValueError) as e:
                    raise GoogleNotConfigured(
                        "Google is not connected. Run: python scripts/google_auth.py "
                        "(needs an OAuth Desktop client_secret.json; see README)."
                    ) from e
            return self._token

    def _access_token(self) -> str:
        with self._lock:
            tok = self._load_token()
            expires = float(tok.get("expires_at") or 0)
            if expires and expires < time.time():
                if not tok.get("refresh_token"):
                    raise GoogleNotConfigured(
                        "Google access token expired and no refresh_token is stored; "
                        "re-run scripts/google_auth.py."
                    )
                # Serialized by self._lock so concurrent calls refresh once.
                self._refresh(tok)
            token = tok.get("access_token")
            if not token:
                raise GoogleNotConfigured("Google token has no access_token; re-run scripts/google_auth.py.")
            return str(token)

    def _refresh(self, tok: dict) -> None:
        body = urllib.parse.urlencode({
            "client_id": tok.get("client_id", ""),
            "client_secret": tok.get("client_secret", ""),
            "refresh_token": tok["refresh_token"],
            "grant_type": "refresh_token",
        }).encode()
        data = self._request("POST", "https://oauth2.googleapis.com/token", body=body, auth=False)
        tok["access_token"] = data["access_token"]
        tok["expires_at"] = time.time() + int(data.get("expires_in", 3600))
        self._token = tok
        try:
            with open(self.token_path, "w", encoding="utf-8") as f:
                json.dump(tok, f)
        except OSError:
            pass

    def _request(self, method: str, url: str, body: bytes | None = None, auth: bool = True) -> dict:
        headers = {"Content-Type": "application/json"}
        if auth:
            headers["Authorization"] = f"Bearer {self._access_token()}"
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        with self._opener(req, timeout=30) as resp:
            return json.loads(resp.read())

    # Gmail -----------------------------------------------------------------
    def list_messages(self, query: str = "in:inbox", max_results: int = 5) -> list[dict]:
        q = urllib.parse.quote(query)
        listing = self._request("GET", f"https://gmail.googleapis.com/gmail/v1/users/me/messages?maxResults={max_results}&q={q}")
        out = []
        for ref in listing.get("messages", []):
            msg = self._request("GET", f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{ref['id']}")
            headers = {h.get("name", "").lower(): h.get("value", "") for h in (msg.get("payload") or {}).get("headers", [])}
            out.append({"subject": headers.get("subject", "(no subject)"),
                        "from": headers.get("from", ""), "snippet": msg.get("snippet", "")})
        return out

    def create_draft(self, to: str, subject: str, body_text: str) -> str:
        import base64

        raw_b64 = base64.urlsafe_b64encode(
            f"To: {to}\r\nSubject: {subject}\r\nContent-Type: text/plain; charset=UTF-8\r\n\r\n{body_text}".encode()
        ).decode()
        data = self._request("POST", "https://gmail.googleapis.com/gmail/v1/users/me/drafts",
                             body=json.dumps({"message": {"raw": raw_b64}}).encode())
        return str(data.get("id", "draft created"))

    # Calendar ---------------------------------------------------------------
    def list_events(self, max_results: int = 10) -> list[dict]:
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        url = ("https://www.googleapis.com/calendar/v3/calendars/primary/events"
               f"?timeMin={urllib.parse.quote(now)}&singleEvents=true&orderBy=startTime&maxResults={max_results}")
        data = self._request("GET", url)
        out = []
        for ev in data.get("items", []):
            start = (ev.get("start") or {}).get("dateTime") or (ev.get("start") or {}).get("date", "")
            out.append({"summary": ev.get("summary", "(no title)"), "start": start})
        return out

    def create_event(self, summary: str, start_iso: str, end_iso: str) -> str:
        body = json.dumps({"summary": summary, "start": {"dateTime": start_iso}, "end": {"dateTime": end_iso}}).encode()
        data = self._request("POST", "https://www.googleapis.com/calendar/v3/calendars/primary/events", body=body)
        return str(data.get("id", "event created"))
