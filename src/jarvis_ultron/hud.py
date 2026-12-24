from __future__ import annotations

import json
import mimetypes
import ssl
import time
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .actions import telemetry
from .app import Assistant
from .modes import PERSONAS

STATIC_DIR = Path(__file__).resolve().parent / "static"

_MAX_BODY_BYTES = 65536  # 64 KB max request body


class RateLimiter:
    """Token-bucket rate limiter keyed by an arbitrary identifier (IP or API key).

    Default: 60 requests per minute, burst of 10.
    """

    def __init__(self, rate_per_min: int = 60, burst: int = 10):
        self.rate_per_min = rate_per_min
        self.burst = burst
        self._buckets: dict[str, deque] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.time()
        window = self._buckets[key]
        # Remove timestamps older than 1 minute
        while window and window[0] < now - 60:
            window.popleft()
        if len(window) >= self.rate_per_min:
            return False
        # Burst check: the burst-th most recent request must be outside the
        # burst window (i.e. no more than `burst` requests per burst window).
        if len(window) >= self.burst:
            burst_window = now - (60.0 * self.burst / self.rate_per_min)
            if window[len(window) - self.burst] > burst_window:
                return False
        window.append(now)
        return True

    def reset(self) -> None:
        """Clear all buckets (used by tests and server restarts)."""
        self._buckets.clear()


# Shared rate limiter instances: one per client IP, one per API key
_rate_limiter_ip = RateLimiter(rate_per_min=600, burst=100)
_rate_limiter_key = RateLimiter(rate_per_min=60, burst=10)


# ---- V21 Phase 3: Metrics Collector ----
class MetricsCollector:
    """Prometheus-compatible metrics collector for the HUD server.

    Tracks request counts, latency, error rates per endpoint, and system info.
    Output is formatted as Prometheus text exposition format.
    """

    def __init__(self):
        self._request_count: dict[str, int] = defaultdict(int)  # key: "method:endpoint:status"
        self._request_latency_sum: dict[str, float] = defaultdict(float)  # key: "method:endpoint"
        self._request_latency_count: dict[str, int] = defaultdict(int)  # key: "method:endpoint"
        self._active_requests: dict[str, int] = defaultdict(int)  # key: "method:endpoint"
        self._start_time: float = time.time()
        self._lock = __import__("threading").RLock()

    def record_request(self, method: str, endpoint: str, status: int, duration_ms: float):
        """Record a completed HTTP request."""
        with self._lock:
            key = f"{method}:{endpoint}:{status}"
            self._request_count[key] += 1
            lat_key = f"{method}:{endpoint}"
            self._request_latency_sum[lat_key] += duration_ms
            self._request_latency_count[lat_key] += 1

    def record_active_request(self, method: str, endpoint: str, delta: int):
        """Track active/in-flight requests."""
        with self._lock:
            key = f"{method}:{endpoint}"
            self._active_requests[key] += delta
            if self._active_requests[key] < 0:
                self._active_requests[key] = 0

    def get_metrics_text(self) -> str:
        """Return Prometheus-formatted text exposition format."""
        lines: list[str] = []

        with self._lock:
            uptime = time.time() - self._start_time

            # System info
            lines.append("# HELP hud_uptime_seconds Uptime of the HUD server in seconds")
            lines.append("# TYPE hud_uptime_seconds counter")
            lines.append(f"hud_uptime_seconds {uptime:.6f}")
            lines.append("")

            # Request count by endpoint
            lines.append("# HELP hud_http_requests_total Total number of HTTP requests")
            lines.append("# TYPE hud_http_requests_total counter")
            for key in sorted(self._request_count.keys()):
                method, endpoint, status = key.split(":", 2)
                count = self._request_count[key]
                lines.append(
                    f'hud_http_requests_total{{method="{method}",endpoint="{endpoint}",status="{status}"}} {count}'
                )
            lines.append("")

            # Request latency
            lines.append("# HELP hud_http_request_duration_seconds HTTP request latency in seconds")
            lines.append("# TYPE hud_http_request_duration_seconds histogram")
            for key in sorted(self._request_latency_sum.keys()):
                method, endpoint = key.split(":", 1)
                total = self._request_latency_sum[key]
                count = self._request_latency_count[key]
                avg = total / count if count > 0 else 0
                lines.append(
                    f'hud_http_request_duration_seconds_sum{{method="{method}",endpoint="{endpoint}"}} {total:.6f}'
                )
                lines.append(
                    f'hud_http_request_duration_seconds_count{{method="{method}",endpoint="{endpoint}"}} {count}'
                )
                lines.append(
                    f'hud_http_request_duration_seconds_avg{{method="{method}",endpoint="{endpoint}"}} {avg:.6f}'
                )
            lines.append("")

            # Active requests
            lines.append("# HELP hud_http_requests_active Number of active HTTP requests")
            lines.append("# TYPE hud_http_requests_active gauge")
            for key in sorted(self._active_requests.keys()):
                method, endpoint = key.split(":", 1)
                count = self._active_requests[key]
                if count > 0:
                    lines.append(
                        f'hud_http_requests_active{{method="{method}",endpoint="{endpoint}"}} {count}'
                    )
            lines.append("")

            # Python version info
            import sys

            lines.append("# HELP hud_build_info HUD build information")
            lines.append("# TYPE hud_build_info gauge")
            lines.append(
                f'hud_build_info{{version="0.1.0",python="{sys.version.split()[0]}"}} 1'
            )
            lines.append("")

        return "\n".join(lines) + "\n"


# Singleton metrics collector
_metrics = MetricsCollector()

_PAGE = """<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#03060b">
<title>STARK INDUSTRIES // COMMAND INTERFACE</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Ccircle cx='16' cy='16' r='12' fill='%2303060b'/%3E%3Ccircle cx='16' cy='16' r='7' fill='%235ff2ff'/%3E%3C/svg%3E">
<link rel="stylesheet" href="/static/app.css">
<link rel="manifest" href="/static/manifest.json">
<style>
  :root { font-family:ui-monospace, "Cascadia Code", "SFMono-Regular", Consolas, monospace; }
  @media (prefers-reduced-motion: reduce) { *,*::before,*::after { animation:none !important; } }
</style>
<script type="importmap">
{ "imports": { "three": "/static/three.module.js", "three/addons/": "/static/three-addons/" } }
</script>
</head>
<body class="bg-base-100 text-base-content state-idle">
<a class="skip-link" href="#log">Skip to conversation</a>
<div id="bg" aria-hidden="true"></div>
<div class="aurora" aria-hidden="true"><i></i><i></i></div>
<div class="cosmos" aria-hidden="true"></div>
<div class="radar" aria-hidden="true"><span>045</span><span>135</span><span>225</span><span>315</span></div>
<div class="stage-floor" aria-hidden="true"><div class="floor-rings"><i></i><i></i><i></i></div><div class="floor-glow"></div></div>
<svg class="constellation a" viewBox="0 0 180 140" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width=".7"><path d="M14 112 L38 84 L66 92 L88 58 L118 66 L140 34 L166 22"/><path d="M66 92 L74 122 L104 118 L118 66"/><path d="M38 84 L30 50 L58 30 L88 58"/></g><g fill="currentColor"><circle cx="14" cy="112" r="1.9"/><circle cx="38" cy="84" r="2.5"/><circle cx="66" cy="92" r="1.7"/><circle cx="88" cy="58" r="3"/><circle cx="118" cy="66" r="2.1"/><circle cx="140" cy="34" r="2.3"/><circle cx="166" cy="22" r="1.6"/><circle cx="30" cy="50" r="1.7"/><circle cx="58" cy="30" r="2.1"/><circle cx="74" cy="122" r="1.5"/><circle cx="104" cy="118" r="1.8"/></g></svg>
<svg class="constellation b" viewBox="0 0 180 140" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width=".7"><path d="M14 112 L38 84 L66 92 L88 58 L118 66 L140 34 L166 22"/><path d="M66 92 L74 122 L104 118 L118 66"/><path d="M38 84 L30 50 L58 30 L88 58"/></g><g fill="currentColor"><circle cx="14" cy="112" r="1.9"/><circle cx="38" cy="84" r="2.5"/><circle cx="66" cy="92" r="1.7"/><circle cx="88" cy="58" r="3"/><circle cx="118" cy="66" r="2.1"/><circle cx="140" cy="34" r="2.3"/><circle cx="166" cy="22" r="1.6"/><circle cx="30" cy="50" r="1.7"/><circle cx="58" cy="30" r="2.1"/><circle cx="74" cy="122" r="1.5"/><circle cx="104" cy="118" r="1.8"/></g></svg>
<div class="motes" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i></div>
<div class="aura" aria-hidden="true"></div>
<div class="vignette" aria-hidden="true"></div>
<div class="grain" aria-hidden="true"></div>
<div class="scanline" aria-hidden="true"></div>
<div class="hud-frame" aria-hidden="true"><i></i><i></i><i></i><i></i></div>
<div class="hud-meta left" aria-hidden="true"><b></b><span id="sysMeta">SYS // ONLINE</span></div>
<div class="hud-meta right" aria-hidden="true"><span id="fps">--</span> FPS &middot; <span id="clockDate">--- --</span> &middot; <span id="clock">--:--:--</span></div>
<canvas id="orb" aria-hidden="true"></canvas>
<div id="orb-visual" aria-hidden="true"></div>
<div class="orb-particles" aria-hidden="true"></div>
<div class="core-ring" aria-hidden="true"><i></i><i></i></div>
<div class="orbit-caption" aria-hidden="true"><span id="orbName">JARVIS</span><small id="orbTag">Composed. Dry. Efficient.</small></div>
<div class="stark-scan-grid" aria-hidden="true"></div>
<div class="stark-ribbon top" aria-hidden="true"></div>
<div class="stark-ribbon bottom" aria-hidden="true"></div>
<div class="stark-ribbon left" aria-hidden="true"></div>
<div class="stark-ribbon right" aria-hidden="true"></div>
<div class="stark-glitch-band" aria-hidden="true"></div>
<div class="stark-readout" aria-hidden="true">CORE // 98.4%</div>
<div class="stark-readout" aria-hidden="true">MODE // STANDBY</div>
<div class="stark-readout" aria-hidden="true">LINK // ACTIVE</div>
<div class="stark-readout" aria-hidden="true">VOICE // ONLINE</div>
<div class="stark-readout" aria-hidden="true">CPU // 12%</div>
<div class="stark-readout" aria-hidden="true">MEM // 34%</div>
<button type="button" class="hud-toggle-btn" aria-label="Toggle HUD overlay" id="hudToggleBtn">⚡</button>
<div id="stark-hud" class="stark-hud">
<div class="mobile-instruments" aria-hidden="true">
  <span>TURNS <b id="mTurns">00</b></span>
  <span>RESPONSE <b id="mLatency">--</b><small>MS</small></span>
  <span>UPTIME <b id="mUptime">00:00</b></span>
</div>
<div class="core-callouts" aria-hidden="true">
  <span class="callout co-a"><span class="co-txt"><b>Containment field</b><em>GEODESIC // L1</em></span><i></i></span>
  <span class="callout co-b rev"><i></i><span class="co-txt"><b>Telemetry band</b><em>48 SLOTS</em></span></span>
  <span class="callout co-c"><span class="co-txt"><b>Voice core</b><em id="coOut">OUTPUT 34%</em></span><i></i></span>
</div>

<div id="health-quadrant" class="health-quadrant" role="region" aria-label="System health" tabindex="0">
  <div class="hq-head">SYSTEM HEALTH</div>
  <div class="hq-grid">
    <div class="hq-tile"><span class="hq-label">LINK</span><b class="hq-value" id="hqLink">-- MS</b></div>
    <div class="hq-tile"><span class="hq-label">TOOLS</span><b class="hq-value" id="hqTools">--</b></div>
    <div class="hq-tile"><span class="hq-label">VOICE</span><b class="hq-value" id="hqVoice">--%</b></div>
    <div class="hq-tile"><span class="hq-label">UPTIME</span><b class="hq-value" id="hqUptime">00:00</b></div>
    <div class="hq-tile"><span class="hq-label">JOBS</span><b class="hq-value" id="hqJobs">0</b></div>
    <div class="hq-tile"><span class="hq-label">REMINDERS</span><b class="hq-value" id="hqReminders">0</b></div>
    <div class="hq-tile hq-tile-services"><span class="hq-label">SERVICES</span><div id="serviceHealth" class="hq-service-grid">--</div></div>
  </div>
</div>

<!-- V18 Phase 2A: Live dashboard — the ops deck overlay -->
<div id="dashboard" class="dashboard-grid" role="region" aria-label="Live dashboard" hidden>
  <div class="dash-head">
    <p class="dash-title">DASHBOARD <span>// LIVE</span></p>
    <span class="dash-head-sync" id="dashSync">SYNC --:--:--</span>
    <button type="button" class="dash-close" id="dashClose" aria-label="Close dashboard">CLOSE</button>
  </div>
  <div class="dash-row">
    <!-- Health gauges -->
    <section class="dash-card dash-health" aria-label="System load">
      <div class="dash-card-head">SYSTEM LOAD</div>
      <div class="dash-gauge">
        <div class="dash-health-ring" id="ringCpu"><span class="dash-ring-val" id="dashCpu">--</span><span class="dash-unit">CPU</span></div>
        <span class="dash-ring-meta" id="dashCpuMeta">-- CORES</span>
      </div>
      <div class="dash-gauge">
        <div class="dash-health-ring" id="ringMem"><span class="dash-ring-val" id="dashMem">--</span><span class="dash-unit">MEM</span></div>
        <span class="dash-ring-meta" id="dashMemMeta">SYSTEM RAM</span>
      </div>
      <div class="dash-gauge">
        <div class="dash-health-ring" id="ringDisk"><span class="dash-ring-val" id="dashDisk">--</span><span class="dash-unit">DISK</span></div>
        <span class="dash-ring-meta" id="dashDiskMeta">LOCAL DISK</span>
      </div>
    </section>
    <!-- Services strip -->
    <section class="dash-card dash-services" aria-label="Managed services">
      <div class="dash-card-head">SERVICES</div>
      <div class="dash-service-list" id="dashServices">
        <div class="dash-empty">NO MANAGED SERVICES</div>
      </div>
    </section>
    <!-- Jobs -->
    <section class="dash-card dash-jobs" aria-label="Scheduled jobs">
      <div class="dash-card-head">ACTIVE JOBS</div>
      <div class="dash-job-list" id="dashJobs">
        <div class="dash-empty">NO SCHEDULED JOBS</div>
      </div>
    </section>
    <!-- Reminders -->
    <section class="dash-card dash-reminders" aria-label="Pending reminders">
      <div class="dash-card-head">PENDING REMINDERS</div>
      <div class="dash-reminder-list" id="dashReminders">
        <div class="dash-empty">NO PENDING REMINDERS</div>
      </div>
    </section>
  </div>
  <div class="dash-row dash-row-full">
    <!-- Recent activity -->
    <section class="dash-card dash-activity" aria-label="Recent activity">
      <div class="dash-card-head">RECENT ACTIVITY</div>
      <div class="dash-activity-list" id="dashActivity"></div>
    </section>
    <!-- Tool risk summary -->
    <section class="dash-card dash-tools" aria-label="Tool registry risk">
      <div class="dash-card-head">TOOL REGISTRY</div>
      <div class="dash-tool-bar" id="dashToolBar" aria-hidden="true"><i class="tb-safe"></i><i class="tb-confirm"></i><i class="tb-danger"></i></div>
      <div class="dash-tool-row"><span><i class="dot safe" aria-hidden="true"></i>SAFE</span><b id="dashToolsSafe">0</b></div>
      <div class="dash-tool-row"><span><i class="dot confirm" aria-hidden="true"></i>CONFIRM</span><b id="dashToolsConfirm">0</b></div>
      <div class="dash-tool-row"><span><i class="dot danger" aria-hidden="true"></i>DANGER</span><b id="dashToolsDanger">0</b></div>
    </section>
  </div>
</div>

<div id="holo" class="holo-stage">
<div class="projector" aria-hidden="true"></div>
<div class="glitch-band" aria-hidden="true"></div>

<div id="boot" class="boot">
  <div class="boot-reticle"><i></i><i></i><i></i><i></i></div>
  <h2>STARK INDUSTRIES</h2>
  <div class="boot-bar"></div>
  <small>INITIALIZING COMMAND INTERFACE</small>
</div>

<header>
  <div class="brand"><svg class="brand-mark" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="6.2"/><circle cx="8" cy="8" r="2.1" class="fill"/></svg>STARK INDUSTRIES <span>// COMMAND INTERFACE</span></div>
  <div class="status-island hud-glass holo-glass">
    <i aria-hidden="true"></i><span>CORE</span><b id="statePill">IDLE</b><em class="si-meter" aria-hidden="true"><b></b><b></b><b></b><b></b><b></b><b></b></em><u class="si-sweep" aria-hidden="true"></u>
  </div>
  <div class="status-chips">
    <span>CPU <b id="tmCpu">--</b><i class="tm-pips" id="mCpu" aria-hidden="true"></i></span>
    <span>MEM <b id="tmMem">--</b><i class="tm-meter" aria-hidden="true"><u id="mMem"></u></i></span>
    <span>DISK <b id="tmDisk">--</b><i class="tm-meter" aria-hidden="true"><u id="mDisk"></u></i></span>
  </div>
  <span class="head-tools">
    <button type="button" class="head-btn palette-btn" id="paletteBtn" aria-haspopup="dialog" aria-controls="paletteOverlay" aria-expanded="false" aria-label="Open command palette" title="Command palette (Ctrl+K)">PALETTE</button>
    <button type="button" class="head-btn" id="notifyBtn" aria-haspopup="dialog" aria-controls="notifyDrawer" aria-expanded="false" aria-label="NOTIF">NOTIF</button>
    <button type="button" class="head-btn" id="memBtn" aria-expanded="false" aria-controls="memDrawer">MEMORY</button>
    <button type="button" class="head-btn" id="exportBtn">EXPORT</button>
    <button type="button" class="head-btn" id="focusBtn" aria-pressed="false">FOCUS</button>
    <button type="button" class="head-btn" id="toolsBtn" aria-expanded="false" aria-controls="toolsDrawer">TOOLS</button>
    <button type="button" class="head-btn" id="logBtn" aria-expanded="false" aria-controls="logDrawer">LOGS<b class="log-badge" id="logBadge" hidden aria-hidden="true"></b></button>
    <button type="button" class="head-btn" id="keysBtn" aria-expanded="false" aria-controls="keysOverlay">KEYS</button>
    <button type="button" class="head-btn" id="dashBtn" aria-expanded="false" aria-controls="dashboard">DASH</button>
  </span>
  <div class="mobile-core" aria-hidden="true"><b id="mobileInitial">J</b><i></i></div>
</header>
<aside class="mode-rail" aria-label="Persona selection">
  <p class="rail-label" aria-hidden="true">PERSONA</p>
  <button class="mode-btn active" data-mode="jarvis" aria-pressed="true"><svg class="mode-glyph" viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="6.4"/><circle cx="10" cy="10" r="2" class="fill"/></svg><span class="mode-name">JARVIS</span><kbd aria-hidden="true">1</kbd></button>
  <button class="mode-btn" data-mode="friday" aria-pressed="false"><svg class="mode-glyph" viewBox="0 0 20 20" aria-hidden="true"><circle cx="7.4" cy="10" r="4.7"/><circle cx="12.6" cy="10" r="4.7"/><circle cx="10" cy="10" r="1.3" class="fill"/></svg><span class="mode-name">FRIDAY</span><kbd aria-hidden="true">2</kbd></button>
  <button class="mode-btn" data-mode="ultron" aria-pressed="false"><svg class="mode-glyph" viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="6.4" stroke-dasharray="20 7 9 7"/><circle cx="10" cy="10" r="2" class="fill"/></svg><span class="mode-name">ULTRON</span><kbd aria-hidden="true">3</kbd></button>
</aside>
<aside class="session-rail" aria-label="Session instrumentation">
  <p class="rail-label" aria-hidden="true">SESSION</p>
  <dl class="session-grid">
    <div><dt>TURNS</dt><dd id="sTurns">00</dd></div>
    <div><dt>RESPONSE</dt><dd><span id="sLatency">--</span><small>MS</small></dd></div>
    <div><dt>UPTIME</dt><dd id="sUptime">00:00</dd></div>
  </dl>
  <div class="vu-wrap" aria-hidden="true">
    <p class="rail-label">VOICE</p>
    <div class="vu" id="vu"></div>
  </div>
  <div class="log-wrap" aria-hidden="true" hidden>
    <p class="rail-label">ACTIVITY <b class="log-count" id="sLogCount">0</b></p>
    <ol class="session-log" id="sLog"></ol>
  </div>
  <button type="button" class="log-trigger" id="logRailBtn" aria-expanded="false" aria-controls="logDrawer"><span>EVENT LOG</span><b id="logRailCount" aria-hidden="true">0</b></button>
  <div class="recent-wrap" hidden>
    <p class="rail-label" aria-hidden="true">RECENT</p>
    <ul class="recent-list" id="recentList" aria-label="Recent directives"></ul>
  </div>
</aside>
<aside class="side-instrument" aria-hidden="true">
  <p class="rail-label">AUTONOMY</p>
  <p class="side-value" id="autonomyTag">CONFIRM</p>
  <p class="rail-label">AGENT</p>
  <p class="side-value" id="agentTag">GENERAL</p>
  <p class="rail-label">VOICE LINK</p>
  <div class="link-bars"><i></i><i></i><i></i><i></i><i></i><i></i></div>
  <p class="rail-label">LINK RTT</p>
  <p class="side-value" id="linkRtt">-- MS</p>
  <p class="rail-label">PIPELINE</p>
  <p class="side-value">LOCAL</p>
  <p class="rail-label">EVENT BUFFER</p>
  <p class="side-value" id="logBufferTag">0 HELD</p>
  <p class="rail-label">TREND</p>
  <div class="trend">
    <div class="trend-row"><span>MEM</span><canvas id="trMem" width="112" height="44" role="img" aria-label="Memory trend sparkline"></canvas><b id="trMemV">--</b></div>
    <div class="trend-row"><span>LAT</span><canvas id="trLat" width="112" height="44" role="img" aria-label="Latency trend sparkline"></canvas><b id="trLatV">--</b></div>
    <div class="trend-row"><span>FPS</span><canvas id="trFps" width="112" height="44" role="img" aria-label="Frame rate trend sparkline"></canvas><b id="trFpsV">--</b></div>
  </div>
</aside>

<main class="conversation" aria-label="Assistant conversation">
  <div class="conversation-head"><h1>DIRECTIVE LOG // SESSION 01</h1><span class="head-meta" aria-hidden="true">TURNS <b id="turnMeta">00</b></span>
  </div>
  <div id="standby" class="standby">
    <span class="standby-lead">AWAITING DIRECTIVE</span>
    <span class="standby-options">
      <button type="button" class="hint" data-hint="what can you do">what can you do</button>
      <button type="button" class="hint" data-hint="system status">system status</button>
      <button type="button" class="hint" data-hint="switch to ultron" data-hint-mode>switch to ultron</button>
      <button type="button" class="hint hint-palette" id="standbyPalette" data-palette aria-haspopup="dialog" aria-controls="paletteOverlay"><span>command palette</span> <kbd id="standbyKey">Ctrl</kbd><kbd>K</kbd></button>
    </span>
  </div>
  <div id="log" class="transcript" aria-label="Conversation transcript"
       role="log" tabindex="0"></div>
  <div id="partial" class="partial" aria-hidden="true"></div>
  <div id="notice" class="notice" aria-hidden="true"></div>
  <!-- One polite status channel for state changes and notices; #log is the second. -->
  <div id="announce" class="sr-only" role="status" aria-live="polite" aria-atomic="true"></div>
  <div class="in">
    <button id="mic" class="mic-btn" aria-pressed="false" aria-label="MIC — activate to listen">MIC</button>
    <label class="sr-only" for="msg">Command input</label><span aria-hidden="true">&gt;</span>
    <input id="msg" placeholder="command or use MIC" autocomplete="off" role="combobox"
           aria-expanded="false" aria-controls="slashPop" aria-autocomplete="list">
    <button id="send">EXECUTE</button>
    <button id="sound" class="sound-btn" aria-pressed="true" aria-label="VOL — voice output on">VOL</button>
    <button id="motion" class="motion-btn" aria-pressed="true" aria-label="MOTION — pause interface motion">MOTION</button>
  </div>
  <div id="slashPop" class="slash-pop" role="listbox" aria-label="Command menu" hidden></div>
  <div id="loadingOverlay" class="loading-overlay" hidden role="region" aria-label="Processing">
    <div class="loading-spinner" aria-hidden="true"></div>
    <span class="loading-text">CORE PROCESSING</span>
  </div>
</main>

<div id="quick-chips" class="quick-chips" role="region" aria-label="Quick actions">
  <button type="button" class="chip-btn" id="chipStatus">STATUS</button>
  <button type="button" class="chip-btn" id="chipScan">SCAN</button>
  <button type="button" class="chip-btn" id="chipClear">CLEAR</button>
  <button type="button" class="chip-btn" id="chipPersona">PERSONA</button>
  <button type="button" class="chip-btn" id="chipMute">MUTE</button>
  <button type="button" class="chip-btn" id="chipMotion">MOTION</button>
  <button type="button" class="chip-btn" id="chipCrt" aria-pressed="false">CRT</button>
  <button type="button" class="chip-btn" id="chipPalette" aria-pressed="false">PALETTE</button>
  <button type="button" class="chip-btn" id="chipAudit">AUDIT</button>
</div>

<div id="macro-chips" class="macro-chips" role="region" aria-label="Saved macros" hidden></div>

<div class="waveform" aria-hidden="true">
  <canvas id="vuMeter" width="200" height="40" role="img" aria-label="Voice level meter"></canvas>
</div>
<div id="reminders" class="reminders" aria-hidden="true"></div>

<aside id="memDrawer" class="mem-drawer" role="dialog" aria-modal="true" aria-label="Memory store">
  <div class="mem-head">
    <p class="rail-label">MEMORY STORE</p>
    <button type="button" class="head-btn" id="memClose">CLOSE</button>
  </div>
  <p class="mem-count" id="memCount">0 FACTS · 0 PENDING</p>
  <ul class="mem-list" id="memList" tabindex="0" aria-label="Stored facts"></ul>
</aside>

<div id="keysOverlay" class="keys-overlay" role="dialog" aria-modal="true" aria-labelledby="keysTitle">
  <div class="mem-head">
    <p class="rail-label" id="keysTitle">KEY BINDINGS</p>
    <button type="button" class="head-btn" id="keysClose">CLOSE</button>
  </div>
  <dl class="keys-grid">
    <div><dt><kbd>1</kbd><kbd>2</kbd><kbd>3</kbd></dt><dd>switch persona</dd></div>
    <div><dt><kbd>/</kbd></dt><dd>focus command line</dd></div>
    <div><dt><kbd id="keysMod">Ctrl</kbd><kbd>K</kbd></dt><dd>command palette</dd></div>
    <div><dt><kbd>&uarr;</kbd><kbd>&darr;</kbd></dt><dd>command history</dd></div>
    <div><dt><kbd>Enter</kbd></dt><dd>send directive</dd></div>
    <div><dt><kbd>M</kbd></dt><dd>memory store</dd></div>
    <div><dt><kbd>T</kbd></dt><dd>tool registry</dd></div>
    <div><dt><kbd>L</kbd></dt><dd>event log console</dd></div>
    <div><dt><kbd>N</kbd></dt><dd>notification center</dd></div>
    <div><dt><kbd>V</kbd></dt><dd>voice capture</dd></div>
    <div><dt><kbd>F</kbd></dt><dd>focus mode</dd></div>
    <div><dt><kbd>?</kbd></dt><dd>this legend</dd></div>
    <div><dt><kbd>Esc</kbd></dt><dd>close overlays, stop listening</dd></div>
    <div id="keybind-list"><dt>Custom keys</dt><dd id="keybind-list-items">loading keybindings…</dd></div>
  </dl>
</div>
</div>

<div id="paletteOverlay" class="palette-overlay" hidden>
  <div id="palette" class="palette" role="dialog" aria-modal="true" aria-labelledby="paletteTitle">
    <div class="palette-bar">
      <span class="palette-glyph" aria-hidden="true"></span>
      <input id="paletteInput" class="palette-input" type="text" role="combobox" aria-label="Search commands and directives" aria-expanded="false" aria-controls="paletteList" aria-autocomplete="list" placeholder="SEARCH COMMANDS OR TYPE A DIRECTIVE" autocomplete="off" spellcheck="false">
      <button type="button" class="palette-esc" id="paletteClose">ESC</button>
    </div>
    <div class="palette-scope"><h2 id="paletteTitle">COMMAND PALETTE</h2><b id="paletteQuery" aria-hidden="true">FULL REGISTER</b></div>
    <div class="palette-list" id="paletteList" role="listbox" aria-label="Palette results"></div>
    <div class="palette-foot" aria-hidden="true">
      <span><kbd>&uarr;</kbd><kbd>&darr;</kbd> NAVIGATE</span>
      <span><kbd>ENTER</kbd> RUN</span>
      <span><kbd>ESC</kbd> CLOSE</span>
      <b id="paletteMeta">0 MATCHES</b>
    </div>
  </div>
</div>

<aside id="notifyDrawer" class="mem-drawer notify-drawer" role="dialog" aria-modal="true" aria-label="Notification center">
  <div class="mem-head">
    <p class="rail-label" id="notifyTitle">NOTIFICATION CENTER</p>
    <button type="button" class="head-btn" id="notifyClose">CLOSE</button>
    <button type="button" class="head-btn" id="notifyClear">CLEAR ALL</button>
  </div>
  <div class="tools-filter" id="notifyFilter" role="group" aria-label="Filter notifications by kind">
    <button type="button" class="filter-chip" data-kind="all" aria-pressed="true">ALL</button>
    <button type="button" class="filter-chip" data-kind="sys" aria-pressed="false">SYSTEM</button>
    <button type="button" class="filter-chip" data-kind="alert" aria-pressed="false">ALERTS</button>
    <button type="button" class="filter-chip" data-kind="cmd" aria-pressed="false">COMMANDS</button>
  </div>
  <p class="mem-count" id="notifyCount">0 NOTIFICATIONS</p>
  <ul class="mem-list notify-list" id="notifyList" tabindex="0" aria-label="Notifications"></ul>
</aside>

<aside id="toolsDrawer" class="mem-drawer" role="dialog" aria-modal="true" aria-label="Tool registry">
  <div class="mem-head">
    <p class="rail-label">TOOL REGISTRY</p>
    <button type="button" class="head-btn" id="toolsClose">CLOSE</button>
  </div>
  <p class="mem-count" id="toolsCount">0 REGISTERED</p>
  <div class="tools-filter" id="toolsFilter" role="group" aria-label="Filter tools by risk">
    <button type="button" class="filter-chip" data-risk="all" aria-pressed="true">ALL</button>
    <button type="button" class="filter-chip" data-risk="safe" aria-pressed="false">SAFE</button>
    <button type="button" class="filter-chip" data-risk="confirm" aria-pressed="false">CONFIRM</button>
    <button type="button" class="filter-chip" data-risk="dangerous" aria-pressed="false">DANGER</button>
  </div>
  <ul class="mem-list tool-list" id="toolsList" tabindex="0" aria-label="Registered tools"></ul>
</aside>

<aside id="logDrawer" class="mem-drawer log-drawer" role="dialog" aria-modal="true" aria-label="Event log console">
  <div class="mem-head">
    <p class="rail-label" id="logTitle">EVENT LOG</p>
    <button type="button" class="head-btn" id="logClose">CLOSE</button>
  </div>
  <p class="mem-count" id="logCount">0 EVENTS // LIVE BUFFER</p>
  <div class="tools-filter" id="logFilter" role="group" aria-label="Filter events by kind">
    <button type="button" class="filter-chip" data-kind="all" aria-pressed="true">ALL</button>
    <button type="button" class="filter-chip" data-kind="cmd" aria-pressed="false">COMMANDS</button>
    <button type="button" class="filter-chip" data-kind="alert" aria-pressed="false">ALERTS</button>
    <button type="button" class="filter-chip" data-kind="sys" aria-pressed="false">SYSTEM</button>
  </div>
  <ol class="log-console-list" id="logList" tabindex="0" aria-label="Event log entries"></ol>
  <div class="log-actions">
    <button type="button" class="head-btn" id="logCopy">COPY LOG</button>
    <span class="log-hint" aria-hidden="true">NEWEST FIRST &middot; LOCAL TIME</span>
  </div>
</aside>

<!-- V18 Phase 2B: Service detail drawer -->
<aside id="serviceDrawer" class="mem-drawer" role="dialog" aria-modal="true" aria-label="Service detail" hidden>
  <div class="mem-head">
    <p class="rail-label" id="svcDrawerTitle">SERVICE DETAIL</p>
    <button type="button" class="head-btn" id="svcDrawerClose">CLOSE</button>
  </div>
  <div id="svcDrawerContent" class="svc-drawer-content">
    <div class="svc-empty">select a service</div>
  </div>
</aside>

<!-- V19 Phase 1: Agent detail drawer -->
<aside id="agentDrawer" class="mem-drawer" role="dialog" aria-modal="true" aria-label="Agent detail" hidden>
  <div class="mem-head">
    <p class="rail-label" id="agtDrawerTitle">AGENT DETAIL</p>
    <button type="button" class="head-btn" id="agtDrawerClose">CLOSE</button>
  </div>
  <div id="agtDrawerContent" class="agt-drawer-content">
    <div class="agt-empty">select an agent</div>
  </div>
</aside>

<!-- V19 Phase 2: Workflow drawer -->
<aside id="workflowDrawer" class="mem-drawer" role="dialog" aria-modal="true" aria-label="Workflow detail" hidden>
  <div class="mem-head">
    <p class="rail-label" id="wfDrawerTitle">WORKFLOW DETAIL</p>
    <button type="button" class="head-btn" id="wfDrawerClose">CLOSE</button>
  </div>
  <div id="wfDrawerContent" class="wf-drawer-content">
    <div class="wf-empty">select a workflow</div>
  </div>
</aside>

<script src="/static/gsap.min.js"></script>
<script src="/static/sw.js"></script>
<script type="module" src="/static/hud.js"></script>

</div>

  <!-- === HOLOGRAPHIC RETICLE GRID === -->
  <div class="stark-reticle-grid" aria-hidden="true"></div>

  <!-- === ENERGY CONDUIT NETWORK === -->
  <div class="stark-conduit conduit-left" aria-hidden="true"></div>
  <div class="stark-conduit conduit-right" aria-hidden="true"></div>
  <div class="stark-conduit conduit-top" aria-hidden="true"></div>
  <div class="stark-conduit conduit-bottom" aria-hidden="true"></div>

  <!-- === QUANTUM ENTANGLEMENT LINES === -->
  <div class="stark-entanglement l1" aria-hidden="true"></div>
  <div class="stark-entanglement l2" aria-hidden="true"></div>
  <div class="stark-entanglement l3" aria-hidden="true"></div>
  <div class="stark-entanglement l4" aria-hidden="true"></div>

  <!-- === HOLOGRAPHIC BADGES === -->
  <div class="stark-holo-badge b1" aria-hidden="true">SYS // ONLINE</div>
  <div class="stark-holo-badge b2" aria-hidden="true">LNK // ACTIVE</div>
  <div class="stark-holo-badge b3" aria-hidden="true">PWR // 98%</div>
  <div class="stark-holo-badge b4" aria-hidden="true">THR // NOMINAL</div>
  <div class="stark-holo-badge b5" aria-hidden="true">COR // STABLE</div>
  <div class="stark-holo-badge b6" aria-hidden="true">MEM // 34%</div>

  <!-- === STATUS INDICATOR BADGES === -->
  <div class="stark-status-badge s1" aria-hidden="true">LINK OK</div>
  <div class="stark-status-badge s2" aria-hidden="true">VOX READY</div>
  <div class="stark-status-badge s3" aria-hidden="true">PWR NOM</div>
  <div class="stark-status-badge s4" aria-hidden="true">SYS GO</div>

  <!-- === TEMPORAL DISTORTION RINGS === -->
  <div class="stark-temporal-ring t1" aria-hidden="true"></div>
  <div class="stark-temporal-ring t2" aria-hidden="true"></div>
  <div class="stark-temporal-ring t3" aria-hidden="true"></div>

  <!-- === HOLOGRAPHIC PROJECTION BEAMS === -->
  <div class="stark-projection-beam-nl top" aria-hidden="true"></div>
  <div class="stark-projection-beam-nl bottom" aria-hidden="true"></div>
  <div class="stark-projection-beam-nl left" aria-hidden="true"></div>
  <div class="stark-projection-beam-nl right" aria-hidden="true"></div>

  <!-- === ENERGY FIELD DISTORTION === -->
  <div class="stark-heat-haze" aria-hidden="true"></div>

</body></html>

  <!-- === ORBITAL SATELLITE RINGS === -->
  <div class="stark-orbital-ring or1" aria-hidden="true"></div>
  <div class="stark-orbital-ring or2" aria-hidden="true"></div>
  <div class="stark-orbital-ring or3" aria-hidden="true"></div>
  <div class="stark-orbital-sat s1" aria-hidden="true"></div>
  <div class="stark-orbital-sat s2" aria-hidden="true"></div>
  <div class="stark-orbital-sat s3" aria-hidden="true"></div>
  <div class="stark-orbital-sat s4" aria-hidden="true"></div>
  <div class="stark-orbital-sat s5" aria-hidden="true"></div>
  <div class="stark-orbital-sat s6" aria-hidden="true"></div>

  <!-- === HOLOGRAPHIC PARTICLES === -->
  <div class="stark-holo-particle p1" aria-hidden="true"></div>
  <div class="stark-holo-particle p2" aria-hidden="true"></div>
  <div class="stark-holo-particle p3" aria-hidden="true"></div>
  <div class="stark-holo-particle p4" aria-hidden="true"></div>
  <div class="stark-holo-particle p5" aria-hidden="true"></div>
  <div class="stark-holo-particle p6" aria-hidden="true"></div>
  <div class="stark-holo-particle p7" aria-hidden="true"></div>
  <div class="stark-holo-particle p8" aria-hidden="true"></div>

  <!-- === GLITCH SCAN LINES === -->
  <div class="stark-scan-glitch" aria-hidden="true"></div>

  <!-- === PERSONA GLOWS === -->
  <div class="stark-glow-jarvis" aria-hidden="true"></div>
  <div class="stark-glow-friday" aria-hidden="true"></div>
  <div class="stark-glow-ultron" aria-hidden="true"></div>

  <!-- === AUDIO WAVE === -->
  <div class="stark-audio-wave" aria-hidden="true">
    <div class="wave-bar w1" aria-hidden="true"></div>
    <div class="wave-bar w2" aria-hidden="true"></div>
    <div class="wave-bar w3" aria-hidden="true"></div>
    <div class="wave-bar w4" aria-hidden="true"></div>
    <div class="wave-bar w5" aria-hidden="true"></div>
    <div class="wave-bar w6" aria-hidden="true"></div>
    <div class="wave-bar w7" aria-hidden="true"></div>
  </div>

</body></html>

  <!-- === PARTICLE DUST FIELD === -->
  <div class="stark-dust-particle d1" aria-hidden="true"></div>
  <div class="stark-dust-particle d2" aria-hidden="true"></div>
  <div class="stark-dust-particle d3" aria-hidden="true"></div>
  <div class="stark-dust-particle d4" aria-hidden="true"></div>
  <div class="stark-dust-particle d5" aria-hidden="true"></div>
  <div class="stark-dust-particle d6" aria-hidden="true"></div>
  <div class="stark-dust-particle d7" aria-hidden="true"></div>
  <div class="stark-dust-particle d8" aria-hidden="true"></div>
  <div class="stark-dust-particle d9" aria-hidden="true"></div>
  <div class="stark-dust-particle d10" aria-hidden="true"></div>

  <!-- === AUDIO REACTIVE RINGS === -->
  <div class="stark-audio-ring t1" aria-hidden="true"></div>
  <div class="stark-audio-ring t2" aria-hidden="true"></div>
  <div class="stark-audio-ring t3" aria-hidden="true"></div>

  <!-- === FLOATING TELEMETRY PANELS === -->
  <div class="stark-telemetry-panel t1" aria-hidden="true">SYS // ONLINE</div>
  <div class="stark-telemetry-panel t2" aria-hidden="true">LNK // ACTIVE</div>
  <div class="stark-telemetry-panel t3" aria-hidden="true">PWR // 98%</div>
  <div class="stark-telemetry-panel t4" aria-hidden="true">MEM // 34%</div>
  <div class="stark-telemetry-panel t5" aria-hidden="true">CPU // 12%</div>
  <div class="stark-telemetry-panel t6" aria-hidden="true">VOX // ONLINE</div>

  <!-- === QUANTUM TUNNELING LINES === -->
  <div class="stark-qt-t1" aria-hidden="true"></div>
  <div class="stark-qt-t2" aria-hidden="true"></div>
  <div class="stark-qt-t3" aria-hidden="true"></div>
  <div class="stark-qt-t4" aria-hidden="true"></div>

  <!-- === NEURAL NETWORK NODES === -->
  <div class="stark-neural-net" aria-hidden="true">
    <div class="stark-nn-node n1" aria-hidden="true"></div>
    <div class="stark-nn-node n2" aria-hidden="true"></div>
    <div class="stark-nn-node n3" aria-hidden="true"></div>
    <div class="stark-nn-node n4" aria-hidden="true"></div>
    <div class="stark-nn-node n5" aria-hidden="true"></div>
    <div class="stark-nn-node n6" aria-hidden="true"></div>
    <div class="stark-nn-node n7" aria-hidden="true"></div>
    <div class="stark-nn-node n8" aria-hidden="true"></div>
    <div class="stark-nn-node n9" aria-hidden="true"></div>
    <div class="stark-nn-node n10" aria-hidden="true"></div>
    <div class="stark-nn-node n11" aria-hidden="true"></div>
    <div class="stark-nn-node n12" aria-hidden="true"></div>
    <div class="stark-nn-line l1" aria-hidden="true"></div>
    <div class="stark-nn-line l2" aria-hidden="true"></div>
    <div class="stark-nn-line l3" aria-hidden="true"></div>
    <div class="stark-nn-line l4" aria-hidden="true"></div>
    <div class="stark-nn-line l5" aria-hidden="true"></div>
    <div class="stark-nn-line l6" aria-hidden="true"></div>
    <div class="stark-nn-line l7" aria-hidden="true"></div>
    <div class="stark-nn-line l8" aria-hidden="true"></div>
  </div>

  <!-- === PLASMA ENERGY FIELD === -->
  <div class="stark-plasma-field p1" aria-hidden="true"></div>
  <div class="stark-plasma-field p2" aria-hidden="true"></div>
  <div class="stark-plasma-field p3" aria-hidden="true"></div>

  <!-- === CHRONOS TIME DILATION === -->
  <div class="stark-temporal-ring t1" aria-hidden="true"></div>
  <div class="stark-temporal-ring t2" aria-hidden="true"></div>
  <div class="stark-temporal-ring t3" aria-hidden="true"></div>

  <!-- === QUANTUM ENTANGLEMENT PAIRS === -->
  <div class="stark-entanglement-pair stark-ep-a1" aria-hidden="true"></div>
  <div class="stark-entanglement-pair stark-ep-b1" aria-hidden="true"></div>
  <div class="stark-entanglement-pair stark-ep-a2" aria-hidden="true"></div>
  <div class="stark-entanglement-pair stark-ep-b2" aria-hidden="true"></div>
  <div class="stark-entanglement-pair stark-ep-a3" aria-hidden="true"></div>
  <div class="stark-entanglement-pair stark-ep-b3" aria-hidden="true"></div>
  <div class="stark-entanglement stark-el-a1" aria-hidden="true"></div>
  <div class="stark-entanglement stark-el-b1" aria-hidden="true"></div>
  <div class="stark-entanglement stark-el-a2" aria-hidden="true"></div>
  <div class="stark-entanglement stark-el-b2" aria-hidden="true"></div>

  <!-- === CRYSTALLINE REFRACTION === -->
  <div class="stark-crystal c1" aria-hidden="true"></div>
  <div class="stark-crystal c2" aria-hidden="true"></div>
  <div class="stark-crystal c3" aria-hidden="true"></div>

  <!-- ── NEURAL SYNAPSE FLASHES ── -->
  <div class="stark-synapse s1" aria-hidden="true"></div>
  <div class="stark-synapse s2" aria-hidden="true"></div>
  <div class="stark-synapse s3" aria-hidden="true"></div>
  <div class="stark-synapse s4" aria-hidden="true"></div>

  <!-- ── DATA STREAM WATERFALL ── -->
  <div class="stark-data-ticker top" aria-hidden="true"></div>
  <div class="stark-data-ticker bottom" aria-hidden="true"></div>

  <!-- ── PHASE SHIFT OVERLAY ── -->
  <div class="stark-phase-shift" aria-hidden="true"></div>

  <!-- ── CORE PULSE ── -->
  <div class="stark-core-pulse" aria-hidden="true"></div>

</body></html>

  <!-- === QUANTUM ENTANGLEMENT NETWORK === -->
  <div class="stark-quantum-entangle qe-a1" aria-hidden="true"></div>
  <div class="stark-quantum-entangle qe-b1" aria-hidden="true"></div>
  <div class="stark-quantum-entangle qe-a2" aria-hidden="true"></div>
  <div class="stark-quantum-entangle qe-b2" aria-hidden="true"></div>
  <div class="stark-quantum-entangle qe-a3" aria-hidden="true"></div>
  <div class="stark-quantum-entangle qe-b3" aria-hidden="true"></div>

  <!-- === QUANTUM ENTANGLEMENT LINES === -->
  <div class="stark-entanglement-line-x qe-a1" aria-hidden="true"></div>
  <div class="stark-entanglement-line-x qe-b1" aria-hidden="true"></div>
  <div class="stark-entanglement-line-x qe-a2" aria-hidden="true"></div>
  <div class="stark-entanglement-line-x qe-b2" aria-hidden="true"></div>

  <!-- === NEURAL SYNAPSE NETWORK === -->
  <div class="stark-neural-net-x" aria-hidden="true">
    <div class="stark-nn-node-x n1" aria-hidden="true"></div>
    <div class="stark-nn-node-x n2" aria-hidden="true"></div>
    <div class="stark-nn-node-x n3" aria-hidden="true"></div>
    <div class="stark-nn-node-x n4" aria-hidden="true"></div>
    <div class="stark-nn-node-x n5" aria-hidden="true"></div>
    <div class="stark-nn-node-x n6" aria-hidden="true"></div>
    <div class="stark-nn-node-x n7" aria-hidden="true"></div>
    <div class="stark-nn-node-x n8" aria-hidden="true"></div>
    <div class="stark-nn-node-x n9" aria-hidden="true"></div>
    <div class="stark-nn-node-x n10" aria-hidden="true"></div>
    <div class="stark-nn-line-x l1" aria-hidden="true"></div>
    <div class="stark-nn-line-x l2" aria-hidden="true"></div>
    <div class="stark-nn-line-x l3" aria-hidden="true"></div>
    <div class="stark-nn-line-x l4" aria-hidden="true"></div>
    <div class="stark-nn-line-x l5" aria-hidden="true"></div>
    <div class="stark-nn-line-x l6" aria-hidden="true"></div>
    <div class="stark-nn-line-x l7" aria-hidden="true"></div>
    <div class="stark-nn-line-x l8" aria-hidden="true"></div>
  </div>

  <!-- === PLASMA ENERGY FIELD === -->
  <div class="stark-plasma-field-x pf-p1" aria-hidden="true"></div>
  <div class="stark-plasma-field-x pf-p2" aria-hidden="true"></div>
  <div class="stark-plasma-field-x pf-p3" aria-hidden="true"></div>

  <!-- === CHRONOS TIME DILATION === -->
  <div class="stark-time-dilation td-t1" aria-hidden="true"></div>
  <div class="stark-time-dilation td-t2" aria-hidden="true"></div>
  <div class="stark-time-dilation td-t3" aria-hidden="true"></div>

  <!-- === QUANTUM ENTANGLEMENT PAIRS === -->
  <div class="stark-entanglement-pair ep-a1" aria-hidden="true"></div>
  <div class="stark-entanglement-pair ep-b1" aria-hidden="true"></div>
  <div class="stark-entanglement-pair ep-a2" aria-hidden="true"></div>
  <div class="stark-entanglement-pair ep-b2" aria-hidden="true"></div>
  <div class="stark-entanglement-pair ep-a3" aria-hidden="true"></div>
  <div class="stark-entanglement-pair ep-b3" aria-hidden="true"></div>

  <!-- === CRYSTALLINE REFRACTION === -->
  <div class="stark-crystal c1" aria-hidden="true"></div>
  <div class="stark-crystal c2" aria-hidden="true"></div>
  <div class="stark-crystal c3" aria-hidden="true"></div>

  <!-- ── NEURAL SYNAPSE FLASHES ── -->
  <div class="stark-synapse-x s1" aria-hidden="true"></div>
  <div class="stark-synapse-x s2" aria-hidden="true"></div>
  <div class="stark-synapse-x s3" aria-hidden="true"></div>
  <div class="stark-synapse-x s4" aria-hidden="true"></div>

  <!-- ── DATA STREAM WATERFALL ── -->
  <div class="stark-data-stream left" aria-hidden="true"></div>
  <div class="stark-data-stream right" aria-hidden="true"></div>

  <!-- ── PHASE SHIFT OVERLAY ── -->
  <div class="stark-phase-shift-x" aria-hidden="true"></div>

  <!-- ── CORE PULSE ── -->
  <div class="stark-core-pulse" aria-hidden="true"></div>

</body></html>
</body></html>
"""


def _state(assistant: Assistant) -> dict:
    p = assistant.persona
    return {
        "mode": assistant.mode.value,
        "display": p.display,
        "color": p.color,
        "tagline": p.tagline,
        "greeting": p.greeting,
        "autonomy": p.autonomy,
        "activity": getattr(assistant, "activity", "idle"),
    }


def make_server(
    host: str,
    port: int,
    assistant: Assistant,
    ssl_cert: str | None = None,
    ssl_key: str | None = None,
) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # quiet
            pass

        def _json(self, payload: dict, status: int = 200):
            body = json.dumps(payload).encode()
            start_time = getattr(self, "_request_start_time", None)
            try:
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, PATCH, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type, X-API-Key")
                self.end_headers()
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass  # client aborted a pending request (e.g. MIC cancellation)
            finally:
                # Record metrics after response is sent (or failed)
                if start_time is not None:
                    duration_ms = (time.time() - start_time) * 1000
                    _metrics.record_request(self.command, self.path, status, duration_ms)

        def _rate_limited(self):
            # Exempt static file requests (HTML, CSS, JS, images) from rate limiting
            if not self.path.startswith("/api/"):
                return False
            client = self.client_address[0] if self.client_address else "unknown"
            if not _rate_limiter_ip.allow(client):
                self._json({"error": "rate limited", "retry_after": 60}, 429)
                return True
            return False

        def _auth_required(self):
            """Check API key authentication for state-changing endpoints.

            Returns (key_dict, None) if authenticated, or (None, error_response) if not.
            Read-only GET endpoints are exempt; POST/DELETE/PATCH require a valid key
            ONLY IF at least one API key exists (backward compatibility).
            POST /api/auth/keys is always exempt (bootstrap endpoint).
            """
            # Read-only GETs are public
            if self.command == "GET":
                return None, None
            # OPTIONS preflight is public
            if self.command == "OPTIONS":
                return None, None
            # Key creation endpoint is always public (bootstrap)
            if self.path == "/api/auth/keys" and self.command == "POST":
                return None, None

            # If no API keys exist yet, auth is not required (backward compat)
            try:
                keys = assistant.memory.list_api_keys()
            except Exception:
                keys = []
            if not keys:
                return None, None

            auth_header = self.headers.get("X-API-Key", "")
            if not auth_header:
                self._json({"error": "authentication required", "auth_header": "X-API-Key"}, 401)
                return None, ("error", 401)

            key = assistant.validate_api_key(auth_header)
            if key is None:
                self._json({"error": "invalid or inactive API key"}, 401)
                return None, ("error", 401)

            return key, None


        def _options(self):
            """Handle CORS preflight."""
            try:
                self.send_response(204)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, PATCH, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type, X-API-Key")
                self.send_header("Access-Control-Max-Age", "86400")
                self.end_headers()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

        def _static(self, rel: str):
            try:
                target = (STATIC_DIR / rel).resolve()
            except (OSError, ValueError):
                self._json({"error": "bad path"}, 400)
                return
            if STATIC_DIR not in target.parents or not target.is_file():
                self._json({"error": "not found"}, 404)
                return
            try:
                body = target.read_bytes()
            except OSError:
                self._json({"error": "not found"}, 404)
                return
            ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
            if ctype.startswith("text/") or "javascript" in ctype:
                ctype += "; charset=utf-8"
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self._request_start_time = time.time()
            if self._rate_limited():
                return
            if self.path == "/api/state":
                self._json(_state(assistant))
            elif self.path == "/api/partial":
                self._json({
                    "text": getattr(assistant, "_last_partial", ""),
                    "activity": getattr(assistant, "activity", "idle"),
                })
            elif self.path == "/api/telemetry":
                self._json(telemetry())
            elif self.path == "/api/reminders":
                try:
                    with assistant._lock:
                        pending = assistant.memory.pending_reminders()
                except Exception:
                    pending = []
                self._json({"pending": pending})
            elif self.path == "/api/macros":
                try:
                    with assistant._lock:
                        macros = assistant.memory.get_macros()
                except Exception:
                    macros = []
                self._json({"macros": macros})
            elif self.path == "/api/keybinds":
                try:
                    with assistant._lock:
                        keybinds = assistant.memory.get_keybinds()
                except Exception:
                    keybinds = {}
                self._json({"keybinds": keybinds})
            elif self.path == "/api/sessions":
                try:
                    with assistant._lock:
                        sessions = assistant.memory.list_sessions()
                except Exception:
                    sessions = []
                self._json({"sessions": sessions})
            elif self.path == "/api/memory":
                try:
                    with assistant._lock:
                        facts = [[k, v] for k, v in assistant.memory.all_facts()
                                 if not k.startswith(assistant.memory.SESSION_PREFIX)]
                        pending = assistant.memory.pending_reminders()
                except Exception:
                    facts, pending = [], []
                self._json({"facts": facts, "pending": pending})
            elif self.path == "/api/webhooks":
                try:
                    with assistant._lock:
                        hooks = [{"name": k.split(":", 1)[-1], "url": v}
                                 for k, v in assistant.memory.all_facts()
                                 if k.startswith("webhook:") and v]
                except Exception:
                    hooks = []
                self._json({"webhooks": hooks})
            elif self.path == "/api/transcript":
                try:
                    with assistant._lock:
                        rows = assistant.memory.history(500)
                except Exception:
                    rows = []
                self._json({"history": rows})
            elif self.path == "/api/models":
                try:
                    models = assistant.list_models()
                except Exception:
                    models = []
                self._json({"models": models, "current": assistant.settings.ollama_model})
            elif self.path == "/api/brain/health":
                try:
                    health = assistant.brain.health()
                except Exception:
                    health = {"backend": "unknown", "online": False, "error": "health check failed"}
                self._json(health)
            elif self.path == "/api/brain/models":
                try:
                    models = assistant.brain.list_models()
                except Exception:
                    models = []
                self._json({"models": models, "current": assistant.settings.ollama_model})
            elif self.path == "/api/pending":
                try:
                    pending = assistant.get_pending()
                except Exception:
                    pending = None
                self._json({"pending": pending})
            elif self.path == "/api/plugins":
                try:
                    plugins = assistant.list_plugins()
                except Exception:
                    plugins = []
                self._json({"plugins": plugins})
            elif self.path == "/api/jobs":
                try:
                    with assistant._lock:
                        jobs = assistant.memory.get_jobs()
                except Exception:
                    jobs = []
                self._json({"jobs": jobs})
            elif self.path == "/api/services":
                try:
                    services = assistant.list_services()
                except Exception:
                    services = []
                self._json({"services": services})
            elif self.path == "/api/dashboard":
                try:
                    from .dashboard import get_dashboard
                    payload = get_dashboard().build_payload(assistant)
                except Exception:
                    payload = {}
                self._json(payload)
            elif self.path == "/api/metrics":
                metrics_text = _metrics.get_metrics_text()
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
                self.send_header("Content-Length", str(len(metrics_text.encode())))
                self.end_headers()
                try:
                    self.wfile.write(metrics_text.encode())
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    pass
            elif self.path.startswith("/api/services/"):
                name = self.path.split("/api/services/")[1]
                if not name:
                    self._json({"error": "service name required"}, 400)
                    return
                try:
                    detail = assistant.get_service_detail(name)
                except Exception:
                    detail = None
                if detail is None:
                    self._json({"error": "service not found"}, 404)
                else:
                    self._json(detail)
            elif self.path == "/api/agents":
                try:
                    roster = assistant.get_agent_roster()
                except Exception:
                    roster = []
                self._json({"agents": roster, "last": assistant.get_last_agent()})
            elif self.path.startswith("/api/agents/"):
                name = self.path.split("/api/agents/")[1]
                if not name:
                    self._json({"error": "agent name required"}, 400)
                    return
                try:
                    detail = assistant.get_agent_detail(name)
                except Exception:
                    detail = None
                if detail is None:
                    self._json({"error": "agent not found"}, 404)
                else:
                    self._json(detail)
            elif self.path == "/api/pending-tools":
                try:
                    agent_name = None
                    # Parse query string for optional agent filter
                    if "?" in self.path:
                        qs = self.path.split("?", 1)[1]
                        for part in qs.split("&"):
                            if part.startswith("agent="):
                                agent_name = part.split("=", 1)[1]
                    pending = assistant.get_pending_tools(agent_name)
                except Exception:
                    pending = []
                self._json({"pending": pending})
            elif self.path.startswith("/api/pending-tools/") and self.path.endswith("/approve"):
                pending_id = self.path.split("/api/pending-tools/")[1].split("/")[0]
                try:
                    result = assistant.approve_pending_tool(pending_id)
                except Exception:
                    result = {"error": "approve failed"}, 500
                if isinstance(result, tuple):
                    self._json(result[0], result[1])
                else:
                    self._json(result)
            elif self.path.startswith("/api/pending-tools/") and self.path.endswith("/deny"):
                pending_id = self.path.split("/api/pending-tools/")[1].split("/")[0]
                try:
                    result = assistant.deny_pending_tool(pending_id)
                except Exception:
                    result = {"error": "deny failed"}, 500
                if isinstance(result, tuple):
                    self._json(result[0], result[1])
                else:
                    self._json(result)
            elif self.path == "/api/workflows":
                try:
                    workflows = assistant.get_workflows()
                except Exception:
                    workflows = []
                self._json({"workflows": workflows})
            elif self.path.startswith("/api/workflows/"):
                rest = self.path[len("/api/workflows/"):]
                if rest == "execute":
                    length = int(self.headers.get("Content-Length") or 0)
                    try:
                        data = json.loads(self.rfile.read(length) or b"{}")
                        name = str(data.get("name", "")).strip()
                        input_text = str(data.get("input", "")).strip()
                        if not name or not input_text:
                            self._json({"error": "name and input required"}, 400)
                            return
                        result = assistant.execute_workflow(name, input_text)
                        if isinstance(result, tuple):
                            self._json(result[0], result[1])
                        else:
                            self._json(result)
                    except (ValueError, json.JSONDecodeError):
                        self._json({"error": "bad request"}, 400)
                elif rest == "history":
                    try:
                        history = assistant.get_workflow_history()
                    except Exception:
                        history = []
                    self._json({"history": history})
                else:
                    run_id = rest
                    try:
                        run = assistant.get_workflow_run(run_id)
                    except Exception:
                        run = None
                    if run is None:
                        self._json({"error": "workflow run not found"}, 404)
                    else:
                        self._json(run)
            elif self.path == "/api/auth/keys":
                try:
                    keys = assistant.list_api_keys()
                except Exception:
                    keys = []
                self._json({"keys": keys})
            elif self.path == "/api/audit/log":
                try:
                    audit = assistant.get_audit_log()
                except Exception:
                    audit = []
            elif self.path == "/api/audit/export":
                try:
                    audit = assistant.export_audit()
                except Exception:
                    audit = []
                self._json({"audit": audit})
            elif self.path.startswith("/static/"):
                self._static(self.path[len("/static/"):])
            elif self.path in ("/", "/index.html"):
                body = _PAGE.encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self._json({"error": "not found"}, 404)

        def do_POST(self):
            self._request_start_time = time.time()
            if self._rate_limited():
                return
            length = int(self.headers.get("Content-Length") or 0)
            if length > _MAX_BODY_BYTES:
                self._json({"error": "request body too large"}, 413)
                return
            key, err = self._auth_required()
            if err:
                return
            # Per-key rate limiting for authenticated requests
            if key is not None:
                key_id = str(key.get("id", key.get("key_hash", "unknown")))
                if not _rate_limiter_key.allow(key_id):
                    self._json({"error": "rate limited per API key", "retry_after": 60}, 429)
                    return
            if self.path in ("/api/chat", "/api/trigger"):
                length = int(self.headers.get("Content-Length") or 0)
                if length > _MAX_BODY_BYTES:
                    self._json({"error": "request body too large"}, 413)
                    return
                try:
                    data = json.loads(self.rfile.read(length) or b"{}")
                    text = str(data.get("text") or data.get("query") or "").strip()
                    if not text:
                        self._json({"error": "empty text"}, 400)
                        return
                    reply = assistant.handle(text, speak=False)
                    self._json({**_state(assistant), "reply": reply})
                except (ValueError, json.JSONDecodeError):
                    self._json({"error": "bad request"}, 400)
            elif self.path == "/api/chat/stream":
                key, err = self._auth_required()
                if err:
                    return
                length = int(self.headers.get("Content-Length") or 0)
                if length > _MAX_BODY_BYTES:
                    self._json({"error": "request body too large"}, 413)
                    return
                try:
                    data = json.loads(self.rfile.read(length) or b"{}")
                    text = str(data.get("text") or data.get("query") or "").strip()
                    if not text:
                        self._json({"error": "empty text"}, 400)
                        return
                    self._stream_chat(assistant, text)
                except (ValueError, json.JSONDecodeError):
                    self._json({"error": "bad request"}, 400)
            elif self.path == "/api/listen-once":
                try:
                    self._json(assistant.listen_once())
                except Exception as e:
                    self._json({"error": str(e)}, 503)
            elif self.path == "/api/listen-cancel":
                self._json({"cancelled": assistant.cancel_listen()})
            elif self.path == "/api/tts":
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    data = json.loads(self.rfile.read(length) or b"{}")
                    text = str(data.get("text") or "").strip()[:2000]
                    synth = getattr(assistant.tts, "synthesize_wav", None)
                    if not text or synth is None:
                        self._json({"error": "no audio engine"}, 503)
                        return
                    wav = synth(text, assistant.persona)
                    self.send_response(200)
                    self.send_header("Content-Type", "audio/wav")
                    self.send_header("Content-Length", str(len(wav)))
                    self.end_headers()
                    try:
                        self.wfile.write(wav)
                    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                        pass
                except Exception as e:
                    self._json({"error": str(e)}, 503)
            elif self.path == "/api/stt":
                length = int(self.headers.get("Content-Length") or 0)
                if length > _MAX_BODY_BYTES:
                    self._json({"error": "request body too large"}, 413)
                    return
                audio_bytes = self.rfile.read(length)
                try:
                    from .voice import FasterWhisperSTT
                    stt = FasterWhisperSTT(model_size="tiny")
                    text = stt.transcribe(audio_bytes)
                    self._json({"text": text})
                except Exception as e:
                    self._json({"error": str(e)}, 503)
            elif self.path == "/api/mode":
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    data = json.loads(self.rfile.read(length) or b"{}")
                    from .modes import parse_mode

                    target = parse_mode(str(data.get("mode", "")))
                    if target is None:
                        self._json({"error": "unknown mode"}, 400)
                        return
                    assistant.switch_mode(target)
                    self._json(_state(assistant))
                except (ValueError, json.JSONDecodeError):
                    self._json({"error": "bad request"}, 400)
            elif self.path == "/api/forget":
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    data = json.loads(self.rfile.read(length) or b"{}")
                    key = str(data.get("key", "")).strip()
                    if not key:
                        self._json({"error": "missing key"}, 400)
                        return
                    with assistant._lock:
                        gone = assistant.memory.forget(key)
                    self._json({"forgotten": bool(gone)})
                except (ValueError, json.JSONDecodeError):
                    self._json({"error": "bad request"}, 400)
            elif self.path == "/api/remember":
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    data = json.loads(self.rfile.read(length) or b"{}")
                    key = str(data.get("key", "")).strip()
                    value = str(data.get("value", "")).strip()
                    if not key or not value:
                        self._json({"error": "missing key or value"}, 400)
                        return
                    with assistant._lock:
                        assistant.memory.remember(key, value)
                    self._json({"stored": True, "key": key, "value": value})
                except (ValueError, json.JSONDecodeError):
                    self._json({"error": "bad request"}, 400)
            elif self.path == "/api/reminders/complete":
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    data = json.loads(self.rfile.read(length) or b"{}")
                    rid = int(data.get("id"))
                    with assistant._lock:
                        pending = {int(r["id"]) for r in assistant.memory.pending_reminders()}
                        if rid not in pending:
                            self._json({"error": "unknown reminder"}, 404)
                            return
                        assistant.memory.complete_reminder(rid)
                    self._json({"completed": True, "id": rid})
                except (ValueError, TypeError, KeyError, json.JSONDecodeError):
                    self._json({"error": "bad request"}, 400)
            elif self.path == "/api/macros":
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    data = json.loads(self.rfile.read(length) or b"{}")
                    action = str(data.get("action", "")).strip()
                    with assistant._lock:
                        if action == "add":
                            name = str(data.get("name", "")).strip()
                            text = str(data.get("text", "")).strip()
                            if not name or not text:
                                self._json({"error": "name and text required"}, 400)
                                return
                            assistant.memory.add_macro(name, text)
                            self._json({"saved": True, "name": name})
                        elif action == "delete":
                            name = str(data.get("name", "")).strip()
                            if not name:
                                self._json({"error": "name required"}, 400)
                                return
                            gone = assistant.memory.delete_macro(name)
                            self._json({"deleted": bool(gone)})
                        else:
                            self._json({"error": "unknown action"}, 400)
                except (ValueError, json.JSONDecodeError):
                    self._json({"error": "bad request"}, 400)
            elif self.path == "/api/keybinds":
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    data = json.loads(self.rfile.read(length) or b"{}")
                    key = str(data.get("key", "")).strip()
                    value = str(data.get("value", "")).strip()
                    if not key:
                        self._json({"error": "key required"}, 400)
                        return
                    with assistant._lock:
                        assistant.memory.set_keybind(key, value)
                    self._json({"set": True, "key": key, "value": value})
                except (ValueError, json.JSONDecodeError):
                    self._json({"error": "bad request"}, 400)
            elif self.path == "/api/session/save":
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    data = json.loads(self.rfile.read(length) or b"{}")
                    name = str(data.get("name", "")).strip()
                    snapshot = data.get("snapshot")
                    if not name or snapshot is None:
                        self._json({"error": "name and snapshot required"}, 400)
                        return
                    with assistant._lock:
                        assistant.memory.save_session(name, snapshot)
                    self._json({"saved": True, "name": name})
                except (ValueError, json.JSONDecodeError):
                    self._json({"error": "bad request"}, 400)
            elif self.path == "/api/session/load":
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    data = json.loads(self.rfile.read(length) or b"{}")
                    name = str(data.get("name", "")).strip()
                    if not name:
                        self._json({"error": "name required"}, 400)
                        return
                    with assistant._lock:
                        snapshot = assistant.memory.load_session(name)
                    if snapshot is None:
                        self._json({"error": "session not found"}, 404)
                        return
                    self._json({"snapshot": snapshot, "name": name})
                except (ValueError, json.JSONDecodeError):
                    self._json({"error": "bad request"}, 400)
            elif self.path == "/api/clear":
                try:
                    with assistant._lock:
                        cleared = assistant.memory.clear_history()
                except Exception:
                    cleared = 0
                self._json({"cleared": int(cleared)})
            elif self.path == "/api/tools":
                try:
                    with assistant._lock:
                        reg = getattr(assistant, "registry", None)
                        specs = list(reg.tools.values()) if reg is not None else []
                    tools = [
                        {"name": s.name, "risk": s.risk, "description": s.description}
                        for s in sorted(specs, key=lambda s: (s.risk, s.name))
                    ]
                except Exception:
                    tools = []
                self._json({"tools": tools})
            elif self.path == "/api/services":
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    data = json.loads(self.rfile.read(length) or b"{}")
                    action = str(data.get("action", "")).strip()
                    name = str(data.get("name", "")).strip()
                    if not name or not action:
                        self._json({"error": "name and action required"}, 400)
                        return
                    result = assistant.service_action(name, action)
                    if isinstance(result, tuple):
                        self._json(result[0], result[1])
                    else:
                        self._json(result)
                except (ValueError, json.JSONDecodeError):
                    self._json({"error": "bad request"}, 400)
            elif self.path == "/api/macros":
                try:
                    with assistant._lock:
                        macros = assistant.memory.get_macros()
                except Exception:
                    macros = []
                self._json({"macros": macros})
            elif self.path == "/api/models/switch":
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    data = json.loads(self.rfile.read(length) or b"{}")
                    model = str(data.get("model", "")).strip()
                    if not model:
                        self._json({"error": "model required"}, 400)
                        return
                    result, status = assistant.switch_model(model)
                    self._json(result, status)
                except (ValueError, json.JSONDecodeError):
                    self._json({"error": "bad request"}, 400)
            elif self.path == "/api/embed/set":
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    data = json.loads(self.rfile.read(length) or b"{}")
                    kind = str(data.get("kind", "")).strip()
                    model = str(data.get("model", "")).strip() or None
                    result, status = assistant.set_embed_provider(kind, model)
                    self._json(result, status)
                except (ValueError, json.JSONDecodeError):
                    self._json({"error": "bad request"}, 400)
            elif self.path == "/api/pending/approve":
                try:
                    reply = assistant.approve_pending()
                    self._json({"reply": reply})
                except Exception:
                    self._json({"error": "bad request"}, 400)
            elif self.path == "/api/pending/deny":
                try:
                    reply = assistant.deny_pending()
                    self._json({"reply": reply})
                except Exception:
                    self._json({"error": "bad request"}, 400)
            elif self.path == "/api/plugins":
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    data = json.loads(self.rfile.read(length) or b"{}")
                    action = str(data.get("action", "")).strip()
                    name = str(data.get("name", "")).strip()
                    if not action or not name:
                        self._json({"error": "action and name required"}, 400)
                        return
                    result = assistant.toggle_plugin(name, action)
                    self._json(result)
                except (ValueError, json.JSONDecodeError):
                    self._json({"error": "bad request"}, 400)
            elif self.path == "/api/commands/custom":
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    data = json.loads(self.rfile.read(length) or b"{}")
                    action = str(data.get("action", "")).strip()
                    name = str(data.get("name", "")).strip()
                    text = str(data.get("text", "")).strip()
                    if not action or not name:
                        self._json({"error": "action and name required"}, 400)
                        return
                    result = assistant.custom_command(action, name, text)
                    self._json(result)
                except (ValueError, json.JSONDecodeError):
                    self._json({"error": "bad request"}, 400)
            elif self.path == "/api/workflows":
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    data = json.loads(self.rfile.read(length) or b"{}")
                    name = str(data.get("name", "")).strip()
                    description = str(data.get("description", "")).strip()
                    steps = data.get("steps", [])
                    if not name or not steps:
                        self._json({"error": "name and steps required"}, 400)
                        return
                    result = assistant.add_workflow(name, description, steps)
                    if isinstance(result, tuple):
                        self._json(result[0], result[1])
                    else:
                        self._json(result)
                except (ValueError, json.JSONDecodeError):
                    self._json({"error": "bad request"}, 400)
            elif self.path == "/api/workflows/execute":
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    data = json.loads(self.rfile.read(length) or b"{}")
                    name = str(data.get("name", "")).strip()
                    input_text = str(data.get("input", "")).strip()
                    if not name or not input_text:
                        self._json({"error": "name and input required"}, 400)
                        return
                    result = assistant.execute_workflow(name, input_text)
                    if isinstance(result, tuple):
                        self._json(result[0], result[1])
                    else:
                        self._json(result)
                except (ValueError, json.JSONDecodeError):
                    self._json({"error": "bad request"}, 400)
            elif self.path == "/api/auth/keys":
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    data = json.loads(self.rfile.read(length) or b"{}")
                    name = str(data.get("name", "")).strip()
                    if not name:
                        self._json({"error": "name required"}, 400)
                        return
                    result = assistant.generate_api_key(name)
                    if isinstance(result, tuple):
                        self._json(result[0], result[1])
                    else:
                        self._json(result)
                except (ValueError, json.JSONDecodeError):
                    self._json({"error": "bad request"}, 400)
            elif self.path == "/api/audit/add":
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    data = json.loads(self.rfile.read(length) or b"{}")
                    actor = str(data.get("actor", "")).strip()
                    action = str(data.get("action", "")).strip()
                    target = str(data.get("target", "")).strip()
                    detail = str(data.get("detail", "")).strip()
                    if not actor or not action:
                        self._json({"error": "actor and action required"}, 400)
                        return
                    result = assistant.add_audit_entry(actor, action, target, detail)
                    self._json(result)
                except (ValueError, json.JSONDecodeError):
                    self._json({"error": "bad request"}, 400)
            elif self.path == "/api/webhooks":
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    data = json.loads(self.rfile.read(length) or b"{}")
                    action = str(data.get("action", "")).strip()
                    url = str(data.get("url", "")).strip()
                    if not action or not url:
                        self._json({"error": "action and url required"}, 400)
                        return
                    result = assistant.configure_webhook(action, url)
                    self._json(result)
                except (ValueError, json.JSONDecodeError):
                    self._json({"error": "bad request"}, 400)
            elif self.path == "/api/jobs":
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    data = json.loads(self.rfile.read(length) or b"{}")
                    name = str(data.get("name", "")).strip()
                    interval = int(data.get("interval_minutes", 0))
                    query = str(data.get("query", "")).strip()
                    if not name or not interval or not query:
                        self._json({"error": "name, interval_minutes, and query required"}, 400)
                        return
                    with assistant._lock:
                        jid = assistant.memory.add_job(name, interval, query)
                    self._json({"added": True, "id": jid})
                except (ValueError, json.JSONDecodeError):
                    self._json({"error": "bad request"}, 400)
            else:
                self._json({"error": "not found"}, 404)

        def do_DELETE(self):
            self._request_start_time = time.time()
            if self._rate_limited():
                return
            key, err = self._auth_required()
            if err:
                return
            # Per-key rate limiting for authenticated requests
            if key is not None:
                key_id = str(key.get("id", key.get("key_hash", "unknown")))
                if not _rate_limiter_key.allow(key_id):
                    self._json({"error": "rate limited per API key", "retry_after": 60}, 429)
                    return
            if self.path.startswith("/api/reminders/"):
                try:
                    rid = int(self.path.split("/api/reminders/")[1])
                    with assistant._lock:
                        if not any(int(r["id"]) == rid for r in assistant.memory.pending_reminders()):
                            self._json({"error": "unknown reminder"}, 404)
                            return
                        gone = assistant.memory.cancel_reminder(rid)
                    self._json({"deleted": bool(gone), "id": rid})
                except (ValueError, IndexError):
                    self._json({"error": "bad request"}, 400)
            elif self.path.startswith("/api/jobs/"):
                try:
                    jid = int(self.path.split("/api/jobs/")[1])
                    with assistant._lock:
                        gone = assistant.memory.delete_job(jid)
                    self._json({"deleted": bool(gone), "id": jid})
                except (ValueError, IndexError):
                    self._json({"error": "bad request"}, 400)
            elif self.path.startswith("/api/services/"):
                try:
                    name = self.path.split("/api/services/")[1]
                    result = assistant.service_action(name, "delete")
                    if isinstance(result, tuple):
                        self._json(result[0], result[1])
                    else:
                        self._json(result)
                except (ValueError, IndexError):
                    self._json({"error": "bad request"}, 400)
            elif self.path.startswith("/api/workflows/"):
                try:
                    name = self.path.split("/api/workflows/")[1]
                    result = assistant.delete_workflow(name)
                    if isinstance(result, tuple):
                        self._json(result[0], result[1])
                    else:
                        self._json(result)
                except (ValueError, IndexError):
                    self._json({"error": "bad request"}, 400)
            elif self.path.startswith("/api/auth/keys/"):
                try:
                    key_id = int(self.path.split("/api/auth/keys/")[1])
                    result = assistant.delete_api_key(key_id)
                    if isinstance(result, tuple):
                        self._json(result[0], result[1])
                    else:
                        self._json(result)
                except (ValueError, IndexError):
                    self._json({"error": "bad request"}, 400)
            else:
                self._json({"error": "not found"}, 404)

        def do_PATCH(self):
            self._request_start_time = time.time()
            if self._rate_limited():
                return
            length = int(self.headers.get("Content-Length") or 0)
            if length > _MAX_BODY_BYTES:
                self._json({"error": "request body too large"}, 413)
                return
            key, err = self._auth_required()
            if err:
                return
            # Per-key rate limiting for authenticated requests
            if key is not None:
                key_id = str(key.get("id", key.get("key_hash", "unknown")))
                if not _rate_limiter_key.allow(key_id):
                    self._json({"error": "rate limited per API key", "retry_after": 60}, 429)
                    return
            if self.path.startswith("/api/reminders/"):
                try:
                    rid = int(self.path.split("/api/reminders/")[1])
                    length = int(self.headers.get("Content-Length") or 0)
                    data = json.loads(self.rfile.read(length) or b"{}")
                    due_at_str = str(data.get("due_at", "")).strip()
                    if not due_at_str:
                        self._json({"error": "due_at required"}, 400)
                        return
                    due_at = datetime.fromisoformat(due_at_str)
                    with assistant._lock:
                        if not any(int(r["id"]) == rid for r in assistant.memory.pending_reminders()):
                            self._json({"error": "unknown reminder"}, 404)
                            return
                        ok = assistant.memory.update_reminder(rid, due_at)
                    self._json({"updated": bool(ok), "id": rid})
                except (ValueError, IndexError):
                    self._json({"error": "bad request"}, 400)
            elif self.path.startswith("/api/auth/keys/"):
                try:
                    key_id = int(self.path.split("/api/auth/keys/")[1])
                    length = int(self.headers.get("Content-Length") or 0)
                    data = json.loads(self.rfile.read(length) or b"{}")
                    active = bool(data.get("active", True))
                    if active:
                        new_active = assistant.memory.toggle_api_key(key_id)
                        if new_active is None:
                            self._json({"error": "api key not found"}, 404)
                            return
                    else:
                        new_active = assistant.memory.toggle_api_key(key_id)
                        if new_active is None:
                            self._json({"error": "api key not found"}, 404)
                            return
                    self._json({"active": new_active, "id": key_id})
                except (ValueError, IndexError):
                    self._json({"error": "bad request"}, 400)
            else:
                self._json({"error": "not found"}, 404)

        def _stream_chat(self, assistant, text: str):
            """SSE stream chat response from the brain."""
            try:
                system = assistant.persona.system_prompt
                try:
                    facts = assistant.memory.relevant_context(text, assistant.embedder)
                except Exception:
                    facts = ""
                if not facts:
                    facts = assistant.memory.facts_context()
                if facts:
                    system = system + " " + facts

                # Try streaming if the brain supports it
                brain = getattr(assistant, "brain", None)
                stream_fn = getattr(brain, "complete_stream", None) if brain else None

                if stream_fn:
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("Connection", "keep-alive")
                    self.end_headers()

                    try:
                        for chunk in stream_fn(system, text, assistant.mode):
                            if chunk:
                                data = json.dumps({"chunk": chunk, "done": False})
                                self.wfile.write(f"data: {data}\n\n".encode())
                                self.wfile.flush()
                    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                        pass
                    try:
                        self.wfile.write(b"data: {\"done\": true}\n\n")
                        self.wfile.flush()
                    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                        pass
                else:
                    # Fallback: non-streaming response as single SSE event
                    reply = assistant.handle(text, speak=False)
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("Connection", "keep-alive")
                    self.end_headers()
                    data = json.dumps({"chunk": reply, "done": True})
                    self.wfile.write(f"data: {data}\n\n".encode())
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

        def do_OPTIONS(self):
            self._request_start_time = time.time()
            """Handle CORS preflight requests."""
            try:
                self.send_response(204)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, PATCH, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type, X-API-Key")
                self.send_header("Access-Control-Max-Age", "86400")
                self.end_headers()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

    server = ThreadingHTTPServer((host, port), Handler)

    # SSL/TLS support
    if ssl_cert and ssl_key:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(ssl_cert, ssl_key)
        # Modern TLS settings
        ctx.options |= ssl.OP_NO_TLSv1 | ssl.OP_NO_TLSv1_1
        ctx.set_ciphers("ECDHE+AESGCM:ECDHE+CHACHA20:DHE+AESGCM:DHE+CHACHA20")
        server.socket = ctx.wrap_socket(server.socket, server_side=True)

    return server
