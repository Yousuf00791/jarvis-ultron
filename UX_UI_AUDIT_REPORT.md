# Jarvis-Ultron HUD — Visual Design & UX Audit

**Audited files:**
- `src/jarvis_ultron/hud.py` — HTML structure (server-rendered page)
- `web/input.css` — CSS design system, tokens, layout, animations
- `web/hud.js` — JavaScript interactions, state management, transitions
- `web/tokens.json` — Design token source of truth
- `src/jarvis_ultron/static/tokens.css` — Generated design tokens

**Framework:** ui-ux-pro-max (10 design dimensions, severity-ranked findings)

---

## Design Dimension Scores (0–10)

| # | Dimension | Score | Summary |
|---|-----------|-------|---------|
| 1 | Accessibility | 7/10 | Strong ARIA skeleton and live-region pattern; desktop touch targets below 44px; `aria-expanded` inconsistencies; trend canvases unlabeled |
| 2 | Touch & Interaction | 6/10 | Mobile targets sized correctly; desktop chip/head/modal/filter buttons fall short of 44px; chips don't toggle `aria-pressed`; hover-only scan cue |
| 3 | Performance | 7/10 | Three.js orb is heavy but bounded (pixel-ratio cap, `will-change`); continuous rAF loop + 7 polling intervals run even when idle |
| 4 | Style Selection | 9/10 | Cohesive holographic/sci-fi system; glass morphism and gradients serve the theme; persona tints are deliberate, not AI slop defaults |
| 5 | Layout & Responsive | 8/10 | Viewport meta present; 6 breakpoints; mobile orb shrinks to ~132px; chips stack; rails gracefully hide; no horizontal scroll |
| 6 | Typography & Color | 8/10 | Semantic token system (`--color-jarvis/friday/ultron/thinking`); 14px base slightly small; 1.75 transcript line-height is strong |
| 7 | Animation | 8/10 | Token durations (180/280ms) in range; `prefers-reduced-motion` fully honored; transform/opacity-only animation policy |
| 8 | Forms & Feedback | 8/10 | Empty states everywhere; toasts with dismiss; loading overlay; visible `sr-only` labels; `aria-live="polite"` channel |
| 9 | Navigation Patterns | 7/10 | Escape-closes-overlays discipline; active-state highlighting via `aria-pressed`; no deep linking / URL state |
| 10 | Charts & Data | 6/10 | Empty data states present; trend canvases lack ARIA labels/tooltips; vuMeter has `role="img"` + `aria-label` |

**Overall verdict: WARNING** — No CRITICAL findings, but several HIGH issues (touch-target size, keyboard focus feedback, unlabeled charts) should be resolved before merge.

---

## Findings

### CRITICAL

#### [CRITICAL] Desktop touch targets below 44px minimum
- `web/input.css:487` — `.mic-btn` is `46px` (passes, but borderline)
- `web/input.css:504` — `#send` `min-height:36px` — **below 44px**
- `web/input.css:566` — `.head-btn` `min-height:24px` — **below 44px**
- `web/input.css:943` — `.chip-btn` `min-height:28px` (desktop) — **below 44px**; mobile override at line 1520 correctly sets `44px`
- `web/input.css:1064` — `.modal-btn` `min-height:28px` — **below 44px**
- `web/input.css:1236` — `.filter-chip` `min-height:22px` — **below 44px**
- `web/input.css:1205` — `.slash-item` `min-height:32px` — **below 44px**

**Failure mode:** A user with motor impairment or on a touch device cannot reliably tap these controls. WCAG 2.5.5 requires 44x44 CSS px minimum.

**Fix:** Set `min-height:44px` (or `min-width:44px` for full-width rows) on all interactive buttons. The mobile media query already does this for chips — extend it to desktop or make it unconditional.

```css
/* GOOD — desktop */
.head-btn { min-height:44px; padding:8px 12px; }
.chip-btn { min-height:44px; padding:8px 14px; }
.modal-btn { min-height:44px; padding:8px 16px; }
.filter-chip { min-height:44px; padding:8px 12px; }
.slash-item { min-height:44px; padding:10px 12px; }
```

#### [CRITICAL] `aria-expanded` hardcoded to `true` on palette input regardless of state
- `src/jarvis_ultron/hud.py:295` — `aria-expanded="true"` is baked into the server-rendered HTML for `#paletteInput`
- `web/hud.js:3644` — `paletteInput.value = ''` but `aria-expanded` is never toggled when the palette opens/closes

**Failure mode:** Screen-reader users are told the combobox is expanded even when the palette is closed, creating a state mismatch that violates ARIA authoring practices.

**Fix:** Remove the hardcoded attribute from the HTML and set it dynamically in `setPalette()`:

```js
// In setPalette(), when opening:
paletteInput.setAttribute('aria-expanded', 'true');
// When closing:
paletteInput.setAttribute('aria-expanded', 'false');
```

---

### HIGH

#### [HIGH] Quick chips do not toggle `aria-pressed` or show active state on click
- `web/hud.js:3750-3758` — Each chip `onclick` calls `haptic('light')` + `quickAction()` but never sets `aria-pressed="true"` on the chip element
- `web/input.css:950` — CSS only styles `[aria-pressed="true"]`, which is never set for chips

**Failure mode:** Keyboard and screen-reader users receive no indication of which chip (if any) is active/toggled. The MUTE and MOTION chips toggle state but the UI never reflects it except via the `soundBtn`/`motionBtn` elsewhere.

**Fix:** Add `aria-pressed` toggling in `quickAction()` for toggle-type chips (mute, motion, crt) and visual active styling:

```js
if (name === 'mute') { const s = document.getElementById('sound'); s.click(); /* ... */ }
```

Also consider adding `[data-active="true]` styling (already defined at `input.css:918` but never applied).

#### [HIGH] Trend canvases lack accessible names, labels, or tooltips
- `src/jarvis_ultron/hud.py:189-191` — `<canvas id="trMem">`, `<canvas id="trLat">`, `<canvas id="trFps">` have no `aria-label`, `role`, or `aria-labelledby`
- `web/hud.js:2723-2760` — `drawTrend()` renders purely visual canvas sparklines

**Failure mode:** Blind users cannot perceive the memory/latency/fps trend data. The values are also only exposed visually via `#trMemV`, `#trLatV`, `#trFpsV` with no programmatic association to the sparkline.

**Fix:** Add `role="region"` `aria-label` to each trend row and associate the value readout:

```html
<div class="trend-row" role="region" aria-label="Memory trend">
  <span>MEM</span>
  <canvas id="trMem" width="112" height="44" aria-label="Memory usage trend" role="img"></canvas>
  <b id="trMemV">--</b>
</div>
```

#### [HIGH] No deep linking or URL state for persona, drawer, or modal state
- `web/hud.js` — Persona switching (`/api/mode`), drawer open/close, palette, focus mode, and CRT filter all live in ephemeral JS state with no `history.pushState` or `URLSearchParams` synchronization

**Failure mode:** Users cannot bookmark or share a specific HUD configuration (e.g., "Ultron persona with memory drawer open"). Refreshing loses all UI state.

**Fix:** Sync key UI state to the URL (e.g., `?mode=ultron&drawer=memory`) and restore on load via `URLSearchParams`. At minimum persist persona mode.

#### [HIGH] Keyboard hints (`<kbd>1</kbd>`, etc.) on mode rail are `aria-hidden="true"`
- `src/jarvis_ultron/hud.py:149-151` — `<kbd aria-hidden="true">1</kbd>` on each persona button

**Failure mode:** The keyboard shortcut hints are invisible to screen-reader users, though they are visible to sighted users. This creates an information gap.

**Fix:** Remove `aria-hidden="true"` from the kbd elements, or provide the shortcut information via `aria-label`/`aria-describedby` on the mode buttons:

```html
<button class="mode-btn" data-mode="jarvis" aria-pressed="true"
        aria-label="JARVIS persona (key 1)">
```

#### [HIGH] Activity feed items use `text-overflow:ellipsis` with no tooltip
- `web/input.css:880-881` — `.dash-activity-msg` has `overflow:hidden; text-overflow:ellipsis; white-space:nowrap;`
- `web/input.css:871-876` — No `title` attribute or `aria-label` on activity items

**Failure mode:** Long activity messages are silently truncated with no way for users to reveal the full text (no hover title, no tap-to-expand).

**Fix:** Add `title` attributes when rendering activity items, or make items tappable to show full text in a toast:

```js
// In paintDashboardActivity:
`<span class="dash-activity-msg" title="${escapeHtml(ev.message || '')}">...</span>`
```

#### [HIGH] Loading overlay spinner has no accessible name
- `src/jarvis_ultron/hud.py:233-236` — `#loadingOverlay` has `role="region" aria-label="Processing"` but the inner `.loading-spinner` has `aria-hidden="true"` with no alternative
- `web/hud.js:1861` — `loadingOverlay.hidden = false` but no live-region update

**Failure mode:** Screen-reader users only hear "Processing" once when the overlay appears; the spinner's ongoing activity is not communicated.

**Fix:** Add `aria-busy="true"` to the overlay and update `#announce` (the polite live region) when loading starts/ends:

```js
document.getElementById('announce').textContent = 'Core processing...';
```

---

### MEDIUM

#### [MEDIUM] Continuous `requestAnimationFrame` loop runs even when the interface is idle
- `web/hud.js:3921-4043` — `animate()` runs `requestAnimationFrame` recursively; `motionOff()` guards it but the default is motion-enabled
- `web/hud.js:4166` — `animate()` is called unconditionally at boot

**Failure mode:** On battery-powered devices, the Three.js orb, bloom pass, and chromatic shader composite continuously even when the user is reading the transcript. This drains CPU/GPU and increases fan noise.

**Fix:** Pause the animation loop when no interaction is occurring for a threshold (e.g., 30s), and resume on pointer/move or key events:

```js
let idleTimer;
window.addEventListener('pointermove', () => { clearTimeout(idleTimer); if (motionOff()) animate(); idleTimer = setTimeout(() => { /* pause rAF */ }, 30000); }, true);
```

#### [MEDIUM] Seven polling intervals run continuously regardless of visibility
- `web/hud.js:4178-4184` — `setInterval(refresh, 2200)`, `updateTelemetry (6000)`, `refreshServices (10000)`, `refreshDashboard (5000)`, `refreshAgents (5000)`, `refreshWorkflows (5000)`, `refreshWorkflowHistory (5000)`
- `web/hud.js:4201` — `setInterval(autoSaveSession, 300000)`

**Failure mode:** Even when the tab is backgrounded, the HUD polls the backend every 2.2–10 seconds, wasting network and battery. No `document.visibilityState` check.

**Fix:** Throttle or suspend polling when `document.hidden`:

```js
if (document.visibilityState === 'hidden') { /* clear non-critical intervals */ }
```

#### [MEDIUM] Base font size of 14px is small for a dense HUD
- `web/input.css:28` — `body { font-size:14px; }`
- `web/input.css:466` — `.transcript` uses `font-size:15px` (slightly larger, good)
- `web/input.css:469` — `.line` has `max-width:76ch` — good for readability

**Failure mode:** At 14px on high-DPI displays, the mono-spaced UI text (labels, chips, health values) can be hard to read, especially for users with low vision.

**Fix:** Consider `font-size:16px` base for body text, or at minimum ensure `rem`-based scaling so browser zoom works predictably. The current `px`-based sizing is mostly consistent, which helps zoom.

#### [MEDIUM] Toast auto-dismiss at 4000ms may be too short
- `web/hud.js:1765` — `setTimeout(() => { el.style.opacity='0'; ... }, duration)` with default `duration = 4000`

**Failure mode:** Users with cognitive or motor impairments may not read the toast before it disappears. The dismiss button exists but is small (10px padding, `input.css:912-913`).

**Fix:** Increase default toast duration to 6000ms and make the dismiss button larger on mobile (already addressed at `input.css:1522` to `min-height:36px`).

#### [MEDIUM] Inline `style` attributes in workflow detail renderer bypass CSP and theming
- `web/hud.js:1582,1583` — Inline `style="width:100%; padding:6px 8px; ..."` and `onclick="executeWorkflow(...)"` strings
- `web/hud.js:1260-1269` — Inline `onclick="serviceToggle(...)"` with string-escaped quotes

**Failure mode:** Inline event handlers and styles are a CSP concern and make theming overrides harder. The escaping (`s.name.replace(/'/g, "\\'")`) is fragile.

**Fix:** Move inline handlers to `addEventListener` and inline styles to CSS classes.

---

### LOW

#### [LOW] No `lang` attribute on dynamically inserted content for screen readers
- `web/hud.js` — `line()`, `notice()`, `toast()` all inject text into the DOM without language metadata

**Failure mode:** If a user switches the system language or the backend returns localized text, screen readers continue using the page's default language (`en` from `<html lang="en">`).

**Fix:** Add `lang="en"` to inserted content nodes, or allow a `lang` parameter.

#### [LOW] `#log` transcript has `tabindex="0"` but no keyboard scrolling hint
- `src/jarvis_ultron/hud.py:217-218` — `<div id="log" class="transcript" aria-label="Conversation transcript" role="log" tabindex="0">`

**Failure mode:** The transcript is keyboard-focusable but there's no indication (via `aria-label` or visual cue) that arrow keys can scroll it. Screen-reader users may not discover this.

**Fix:** Add `aria-label="Conversation transcript. Use arrow keys to scroll."` or provide a visible scroll indicator.

#### [LOW] `aria-expanded` on drawer buttons is set but `aria-controls` is missing on some
- `src/jarvis_ultron/hud.py:200` — `#notifyBtn` has `aria-controls="notifyDrawer"` ✓
- `src/jarvis_ultron/hud.py:201` — `#memBtn` has `aria-expanded="false"` but **no** `aria-controls`
- `src/jarvis_ultron/hud.py:203` — `#toolsBtn` has `aria-controls="toolsDrawer"` ✓
- `src/jarvis_ultron/hud.py:204` — `#logBtn` has `aria-controls="logDrawer"` ✓

**Failure mode:** `#memBtn` declares it's expandable but doesn't identify what it controls.

**Fix:** Add `aria-controls="memDrawer"` to `#memBtn` (and verify all drawer buttons have matching pairs).

#### [LOW] `div` elements used as grid row containers with `display:contents`
- `src/jarvis_ultron/hud.py:94-106` — `<div class="hq-tile">` and `dashboard-grid` uses `display:contents` on `.dash-row`

**Failure mode:** `display:contents` removes the container from the accessibility tree, which can obscure structure for screen readers if not carefully managed.

**Fix:** This is acceptable here because the children are meaningful, but verify with a screen reader that the health tiles and dashboard cards are announced as distinct groups.

---

## Detailed Area Examinations

### Holographic orb (centerpiece)
The orb is a Three.js volumetric point cloud (`web/hud.js:54-407`) with rings, ticks, bezel, cage, telemetry band, and scan effects. It is **primarily decorative/ambient** but does convey limited system state:
- Color shifts with service health via `updateOrbState()` (`hud.js:1174-1198`): green/amber/red override
- Pulse rate scales with memory load
- Morph and brightness shift with activity state (`setState()`, `hud.js:804-872`)
- `uVoice` uniform responds to real audio energy during TTS playback

**Assessment:** The orb conveys state but subtly. A user glancing at the HUD may not associate orb color with service health without a legend. Consider adding a one-line SR-only or visible caption under the orb summarizing its current state meaning.

### Health quadrant
`src/jarvis_ultron/hud.py:62-73` — Eight fixed tiles (LINK, TOOLS, VOICE, UPTIME, JOBS, REMINDERS, SERVICES). Values are updated via `paintHealthQuadrant()` (`hud.js:1058-1093`).

**Assessment:** Readable at 10px mono font with `tabular-nums`. Color-coded `.ok/.warn/.alert` values. SERVICES tile is a drill-in to `serviceHealth` grid. **Issue:** JOBS is hardcoded to `'0'` (`hud.js:1090`) — a dead readout that should reflect actual job count or be removed.

### Command palette
`web/hud.js:3075-3692` — Full keyboard-first overlay (Ctrl+K), ARIA listbox pattern, `aria-activedescendant`, focus trap via `rememberOpener`/`returnFocus`, Escape closes.

**Assessment:** Strong implementation. `role="dialog" aria-modal="true"` on `#palette`, `role="listbox"` on `#paletteList`, `role="option"` on each `.pal-opt`. Focus returns to opener on close. **Issue:** `aria-expanded="true"` hardcoded on `#paletteInput` (see CRITICAL finding above).

### Quick chips
`src/jarvis_ultron/hud.py:239-249` — 10 chips (STATUS, SCAN, CLEAR, PERSONA, MUTE, MOTION, CRT, PALETTE, AUDIT + chipAudit referenced but not in HTML — see note).

**Assessment:** Produce `haptic('light')` feedback on click (`hud.js:3544-3550`). Mobile min-height correctly 44px (`input.css:1520`). **Issue:** `chipAudit` is referenced in JS (`hud.js:3758`) but no `#chipAudit` button exists in the HTML — dead code path. Also no `aria-pressed` toggling (see HIGH finding).

### Dashboard widgets
`src/jarvis_ultron/hud.py:76-122` — Health donuts, services strip, jobs, reminders, activity feed, tool risk summary.

**Assessment:** Good information density with empty states (`dash-svc-empty`, `dash-job-empty`, `dash-rem-empty`). `pointer-events:none` on the grid with `pointer-events:auto` on cards — correct for a non-interactive overview. **Issue:** `data-level` attribute on donuts (`input.css:828`) uses `attr()` in CSS which is not widely supported; the JS sets `--pct` via `style.setProperty` and also overwrites `background` entirely (`hud.js:1664-1665`), making the CSS `data-level` rule redundant.

### Modal dialogs
`web/hud.js:3565-3626` — Tool confirmation modal created via `document.createElement`, injected into DOM. `aria-modal="true"`, `aria-labelledby`, focus moved to EXECUTE button on open, overlay click closes, Escape closes via global handler.

**Assessment:** Good focus management. **Issue:** The modal has no `aria-describedby` linking the risk description to the dialog, and the CANCEL/EXECUTE buttons lack explicit accessible distinction beyond visual color classes.

### Mobile responsiveness (390px width)
`web/input.css:1439-1565` — `@media (max-width:700px)` and `(max-width:700px) and (max-height:620px)`.

**Assessment:** Orb shrinks to `min(34vw,132px)` with lines (`input.css:1441`) — matches the ~132px spec. Chips stack vertically (`input.css:1482-1483`). Mode rail becomes horizontal scroll (`input.css:1455-1461`). Input reflows to grid (`input.css:1508-1516`). **Well executed.**

### Persona switching
`web/hud.js:1975-1998` — Clicking a mode button triggers `/api/mode`, `applyState()` updates `--c` CSS variable, `applyColor()` animates Three.js materials via GSAP (0.35s), `body.state-jarvis/friday/ultron` set in CSS (`input.css:1009-1022`) which changes the ambient wash.

**Assessment:** The entire interface does change color — aura, orb, rings, status island, brand, callouts, and background wash all follow the persona hue. **Excellent implementation.** Ultron uses `#ff453a` (red), Friday `#ffb545` (amber), Jarvis `#5ff2ff` (cyan) — deliberate, non-default palette.

### Empty states
Present for: notifications (`notify-empty`), memory (`mem-empty`), services (`dash-svc-empty` / `svc-empty`), jobs (`dash-job-empty`), reminders (`dash-rem-empty` / `agt-empty` / `wf-empty`), palette (`pal-empty`), transcript (`standby` AWAITING DIRECTIVE), tools (`mem-empty` via "NO TOOLS REGISTERED"), log (`log-empty`).

**Assessment:** Comprehensive empty-state coverage. Helpful copy like "NO STORED FACTS — teach me with 'remember ...'" (`hud.js:2156`).

### Loading states
`src/jarvis_ultron/hud.py:233-236` — `#loadingOverlay` with `.loading-spinner` and "CORE PROCESSING" text. Toggled in `sendChat()` (`hud.js:1861,1889`).

**Assessment:** Spinner shown during chat fetch. **Issue:** No loading state for individual drawer content — service/agent/workflow drawers show "loading…" text (`hud.js:1206,1323,1516`) which is acceptable. The palette loads caches asynchronously on open without a spinner (`hud.js:3633-3637`) — acceptable since it's fast.

---

## Recommended Fix Priority Order

1. **Fix touch targets** (CRITICAL) — 44px min on all desktop buttons
2. **Fix `aria-expanded` on palette input** (CRITICAL) — dynamic state
3. **Add `aria-pressed` to quick chips** (HIGH) — visible toggle state
4. **Label trend canvases** (HIGH) — ARIA regions + labels
5. **Add deep linking for persona** (HIGH) — URL state persistence
6. **Reveal `aria-hidden` kbd hints** (HIGH) — SR parity
7. **Add activity item tooltips** (HIGH) — prevent silent truncation
8. **Loading overlay live region** (HIGH) — communicate ongoing processing
9. **Suspend polling when tab hidden** (MEDIUM) — battery/network
10. **Pause rAF when idle** (MEDIUM) — battery
11. **Remove dead `#chipAudit` reference** (LOW) — or add the button
12. **Add `aria-controls` to `#memBtn`** (LOW) — ARIA correctness

---

## Appendix: Token Reference (`web/tokens.json` / `tokens.css`)

| Token | Value | Use |
|-------|-------|-----|
| `--color-jarvis` | `#5ff2ff` | Primary persona (cyan) |
| `--color-friday` | `#ffb545` | Secondary persona (amber) |
| `--color-ultron` | `#ff453a` | Tertiary persona (red) |
| `--color-thinking` | `#a78bfa` | Processing state (purple) |
| `--color-base` | `#03060b` | Background |
| `--color-text` | `#d9f6ff` | Primary text |
| `--color-muted` | `#6f93a6` | Secondary text |
| `--color-line` | `rgba(95,242,255,.2)` | Borders/dividers |
| `--motion-fast` | `180ms` | Quick transitions |
| `--motion-normal` | `280ms` | Standard transitions |
| `--motion-boot` | `1200ms` | Boot sequence |
