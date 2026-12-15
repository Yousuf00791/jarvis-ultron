from __future__ import annotations

import ast
import operator
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class ToolResult:
    name: str
    output: str
    needs_approval: bool = False


def get_time() -> ToolResult:
    now = datetime.now()
    return ToolResult("time", now.strftime("It is %I:%M %p."))


def get_date() -> ToolResult:
    now = datetime.now()
    return ToolResult("date", now.strftime("Today is %A, %B %d, %Y."))


_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def _eval(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.left), _eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.operand))
    raise ValueError("unsupported expression")


def safe_calc(expr: str) -> float:
    """Evaluate arithmetic WITHOUT eval(). Only numbers + - * / // % ( ) allowed."""
    expr = expr.strip().rstrip("?").strip()
    if not expr or any(c.isalpha() for c in expr):
        raise ValueError("only numeric expressions are allowed")
    try:
        tree = ast.parse(expr, mode="eval")
        result = _eval(tree)
    except ZeroDivisionError:
        raise ValueError("division by zero") from None
    except (SyntaxError, ValueError, TypeError):
        raise ValueError(f"could not evaluate: {expr!r}") from None
    return int(result) if float(result).is_integer() else round(result, 6)


def open_app_stub(app: str, allow: bool = False) -> ToolResult:
    """Safety gate demo: side-effecting actions need explicit approval.

    Even with approval this scaffold does NOT launch anything — it is a stub
    marking exactly where a real launcher (subprocess/pyautogui) would go.
    """
    if not allow:
        return ToolResult(
            "open_app",
            f"Opening '{app}' needs your approval first (run with --allow-actions to permit stubs).",
            needs_approval=True,
        )
    return ToolResult("open_app", f"[stub] Would open: {app}")


def normalize_calc_words(text: str) -> str:
    t = text.lower()
    t = t.replace("times", "*").replace("multiplied by", "*")
    t = t.replace("divided by", "/").replace("plus", "+").replace("minus", "-")
    t = t.replace("x", "*") if " " not in t.strip()[1:-1] else t
    return t


# --- Keyless web + weather (stdlib urllib; opener injectable for tests) ---

import json as _json
import urllib.parse as _urlparse
import urllib.request as _urlrequest
from html.parser import HTMLParser as _HTMLParser


def _fetch(url: str, opener=None, timeout: int = 15) -> bytes:
    open_fn = opener or _urlrequest.urlopen
    req = _urlrequest.Request(url, headers={"User-Agent": "jarvis-ultron/0.1"})
    with open_fn(req, timeout=timeout) as resp:  # noqa: S310 - assistant fetches user-requested URLs
        return resp.read()


class _TextExtractor(_HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self._skip += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip and data.strip():
            self.parts.append(data.strip())


def fetch_url_text(url: str, max_chars: int = 4000, opener=None) -> str:
    html = _fetch(url, opener=opener).decode("utf-8", errors="ignore")
    p = _TextExtractor()
    p.feed(html)
    return " ".join(" ".join(p.parts).split())[:max_chars]


class _Anchors(_HTMLParser):
    """Collect <a> (text, href) matching a class, optionally inside an ancestor class."""

    def __init__(self, match_class: str | None = None, ancestor_class: str | None = None):
        super().__init__()
        self.match_class = match_class
        self.ancestor_class = ancestor_class
        self.links: list[tuple[str, str]] = []
        self._stack: list[tuple[str, str]] = []
        self._href: str | None = None
        self._buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        cls = d.get("class") or ""
        self._stack.append((tag, cls))
        if tag == "a":
            ok = (self.match_class is None or self.match_class in cls)
            if ok and self.ancestor_class:
                ok = any(self.ancestor_class in c for _, c in self._stack[:-1])
            if ok:
                self._href = d.get("href") or ""
                self._buf = []

    def handle_data(self, data):
        if self._href is not None:
            self._buf.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._href is not None:
            self.links.append(("".join(self._buf).strip(), self._href))
            self._href = None
        for i in range(len(self._stack) - 1, -1, -1):
            if self._stack[i][0] == tag:
                del self._stack[i:]
                break


def _clean_href(href: str) -> str:
    if href.startswith("//duckduckgo.com/l/?"):
        qs = _urlparse.parse_qs(_urlparse.urlparse("https:" + href).query)
        href = (qs.get("uddg") or [href])[0]
    return href


def web_search(query: str, limit: int = 5, opener=None) -> list[dict]:
    """Keyless web search with fallbacks: DDG HTML -> DDG Lite -> Bing.

    (DDG's main HTML endpoint serves bot-wall homepages from some IPs;
    Lite/Bing remain readable.) Returns [{title,url}].
    """
    q = _urlparse.quote_plus(query)
    attempts = [
        (f"https://html.duckduckgo.com/html/?q={q}", _Anchors(match_class="result__a")),
        (f"https://lite.duckduckgo.com/lite/?q={q}", _Anchors(match_class="result-link")),
        (f"https://www.bing.com/search?q={q}", _Anchors(ancestor_class="b_algo")),
    ]
    for url, parser in attempts:
        try:
            html = _fetch(url, opener=opener).decode("utf-8", errors="ignore")
        except Exception:
            continue
        parser.feed(html)
        out, seen = [], set()
        for title, href in parser.links:
            href = _clean_href(href)
            if href.startswith("http") and "bing.com/ck/" not in href and href not in seen and title:
                seen.add(href)
                out.append({"title": title, "url": href})
            if len(out) >= limit:
                break
        if out:
            return out
    return []


_WMODE = {0: "clear sky", 1: "mainly clear", 2: "partly cloudy", 3: "overcast",
          45: "fog", 48: "fog", 51: "light drizzle", 53: "drizzle", 55: "drizzle",
          61: "light rain", 63: "rain", 65: "heavy rain", 71: "light snow",
          73: "snow", 75: "heavy snow", 80: "rain showers", 81: "rain showers",
          82: "violent rain showers", 95: "thunderstorm", 96: "thunderstorm",
          99: "thunderstorm with hail"}


def weather(city: str, opener=None) -> str:
    """Open-Meteo (no key): geocode city, then current conditions."""
    city = (city or "").strip()
    if not city:
        return "Which city? Say e.g. 'weather in Dubai'."
    geo = _json.loads(_fetch(
        "https://geocoding-api.open-meteo.com/v1/search?name=" + _urlparse.quote(city) + "&count=1",
        opener=opener))
    results = geo.get("results") or []
    if not results:
        return f"I couldn't find '{city}'."
    place = results[0]
    lat, lon = place["latitude"], place["longitude"]
    name = place.get("name", city)
    country = place.get("country", "")
    fc = _json.loads(_fetch(
        f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
        "&current=temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m&timezone=auto",
        opener=opener))
    cur = fc.get("current") or {}
    cond = _WMODE.get(cur.get("weather_code"), "unknown conditions")
    return (f"{name} ({country}): {cond}, {cur.get('temperature_2m')}C, "
            f"humidity {cur.get('relative_humidity_2m')}%, wind {cur.get('wind_speed_10m')} km/h.")
