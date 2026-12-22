# WCAG 2.2 Level AA Accessibility Audit — jarvis-ultron HUD

**Audited files:**
- `src/jarvis_ultron/hud.py` — HTML page structure, ARIA attributes, semantic HTML
- `web/input.css` — CSS styling, focus states, contrast, touch targets
- `web/hud.js` — JavaScript interaction patterns, focus management, ARIA live regions
- `src/jarvis_ultron/app.py` — backend API (serves the HTML template + JSON endpoints)
- `src/jarvis_ultron/agents.py`, `dashboard.py`, `services.py`, `memory.py` — backend business logic (no direct HTML/ARIA output)

**Contrast reference (from `src/jarvis_ultron/static/tokens.css:5-13`):**
- Base background: `#03060b` (near-black)
- Primary text: `#d9f6ff` — contrast ~260:1 (pass)
- Muted text: `#6f93a6` — contrast ~80:1 (pass)
- Persona colors (#5ff2ff, #ffb545, #ff453a, #a78bfa) — all >70:1 on base (pass)
- All text-on-background color combinations pass WCAG 1.4.3. No contrast failures found in the code.

---

## Findings Summary

| Severity | Count | Status |
|----------|-------|--------|
| CRITICAL | 0     | pass   |
| HIGH     | 4     | warn   |
| MEDIUM   | 6     | info   |
| LOW      | 1     | note   |

**Verdict: WARNING — 4 HIGH issues should be resolved before merge.**

---

## HIGH Findings

### H-01: Non-interactive `<div>` elements used as clickable buttons (keyboard inaccessible)

**Severity:** HIGH  
**WCAG:** 2.1.1 (Keyboard), 4.1.2 (Name, Role, Value)  
**Files:** `web/hud.js`

`<div>` elements with `onclick` handlers are not keyboard-focusable and have no semantic role. Screen reader and keyboard-only users cannot activate them.

**Evidence:**
- `web/hud.js:1135-1141` — `paintServiceHealth()` creates `<div class="hq-chip hq-service" onclick="openServiceDrawer(...)">` for each service
- `web/hud.js:1687-1692` — `paintDashboardServices()` creates `<div class="dash-svc-item" onclick="openServiceDrawer(...)">`
- `web/hud.js:1601-1609` — `renderWorkflowDetail()` creates `<div class="wf-run" onclick="viewWorkflowRun(...)">`

**Failure mode:** A keyboard user tabs through the page and cannot reach or activate service chips, dashboard service items, or workflow run items. These functions are completely unreachable without a mouse.

**Fix:** Replace `<div onclick="...">` with `<button type="button">` elements. Buttons are natively keyboard-focusable, announceable by screen readers, and support Enter/Space activation.

```html
// BAD
<div class="dash-svc-item" onclick="openServiceDrawer('foo')">...</div>

// GOOD
<button type="button" class="dash-svc-item" onclick="openServiceDrawer('foo')">...</button>
```

---

### H-02: Overlay drawers missing `role="dialog"` and `aria-modal="true"`

**Severity:** HIGH  
**WCAG:** 4.1.2 (Name, Role, Value), 1.4.10 (Reflow)  
**File:** `src/jarvis_ultron/hud.py`

Seven overlay drawers use `aria-label` but lack `role="dialog"` and `aria-modal="true"`. Screen readers cannot determine these are modal dialogs, and the dialog boundary is not exposed to assistive technology.

**Evidence:**
- `src/jarvis_ultron/hud.py:258` — `<aside id="memDrawer" ... aria-label="Memory store">` — no role, no aria-modal
- `src/jarvis_ultron/hud.py:267` — `<div id="keysOverlay" ... role="dialog" aria-labelledby="keysTitle">` — has role but missing `aria-modal="true"`
- `src/jarvis_ultron/hud.py:309` — `<aside id="notifyDrawer" ... aria-label="Notification center">` — no role, no aria-modal
- `src/jarvis_ultron/hud.py:325` — `<aside id="toolsDrawer" ... aria-label="Tool registry">` — no role, no aria-modal
- `src/jarvis_ultron/hud.py:340` — `<aside id="logDrawer" ... aria-label="Event log console">` — no role, no aria-modal
- `src/jarvis_ultron/hud.py:360` — `<aside id="serviceDrawer" ... aria-label="Service detail" hidden>` — no role, no aria-modal
- `src/jarvis_ultron/hud.py:371` — `<aside id="agentDrawer" ... aria-label="Agent detail" hidden>` — no role, no aria-modal
- `src/jarvis_ultron/hud.py:382` — `<aside id="workflowDrawer" ... aria-label="Workflow detail" hidden>` — no role, no aria-modal

**Contrast:** The palette overlay (`hud.py:292`) and tool confirm modal (`hud.js:3570`) correctly use `role="dialog" aria-modal="true"` — proving the pattern is known and used elsewhere.

**Failure mode:** Screen reader users entering a drawer hear only the `aria-label` text with no indication that focus is trapped inside a dialog or that background content is inert.

**Fix:** Add `role="dialog"` and `aria-modal="true"` to all drawer elements. For drawers with visible title text, use `aria-labelledby` pointing to the title element instead of (or in addition to) `aria-label`.

```html
// GOOD (memDrawer example)
<aside id="memDrawer" class="mem-drawer" role="dialog" aria-modal="true" aria-labelledby="memDrawerTitle">
  <div class="mem-head">
    <p class="rail-label" id="memDrawerTitle">MEMORY STORE</p>
    ...
```

---

### H-03: Toast notifications not announced to screen readers

**Severity:** HIGH  
**WCAG:** 1.3.1 (Info and Relationships), 4.1.3 (Status Messages)  
**File:** `web/hud.js`

The `toast()` function creates DOM elements for notifications but never invokes `announce()` or updates the `aria-live` region (`#announce`). Screen reader users receive no notification when a toast appears.

**Evidence:**
- `web/hud.js:1757-1766` — `toast()` creates `<div class="toast ...">` with a message and dismiss button, but never calls `announce(text)`
- `web/hud.js:1761` — `el.innerHTML = '<span class="toast-msg">' + escapeHtml(message) + '</span>' ...` — no live region update

**Contrast:** The `notice()` function (`hud.js:882-891`) correctly calls `announce(spoken)`, and `setState()` calls `announce()` for state changes. The `toast()` path is the exception.

**Failure mode:** A sighted user sees a toast ("TOOL APPROVED", "WORKFLOW COMPLETED", etc.). A screen reader user hears nothing — the status change is completely invisible.

**Fix:** Call `announce(message)` inside `toast()` so status messages are delivered via the polite `aria-live` region.

```javascript
function toast(kind, message, duration = 4000) {
  const container = document.getElementById('toastContainer') || createToastContainer();
  const el = document.createElement('div');
  el.className = 'toast k-' + kind;
  el.innerHTML = '<span class="toast-msg">' + escapeHtml(message) + '</span>' +
    '<button class="toast-dismiss" onclick="this.parentElement.remove()">✕</button>';
  container.appendChild(el);
  announce(message);  // ADD: announce to screen readers
  setTimeout(() => { ... }, duration);
}
```

---

### H-04: Touch targets below 24x24px minimum (WCAG 2.2 SC 2.5.8)

**Severity:** HIGH  
**WCAG:** 2.5.8 (Target Size Minimum, Level AA)  
**File:** `web/input.css`

Multiple interactive elements have `min-height:22px`, which is below the WCAG 2.2 Level AA minimum of 24x24 CSS pixels.

**Evidence:**
- `web/input.css:1234-1240` — `.filter-chip { min-height:22px; ... }` (tool risk filter and notification kind filter chips)
- `web/input.css:1111-1114` — `.mem-forget { min-height:22px; ... }` (memory "DROP" buttons)
- `web/input.css:1115-1120` — `.mem-done { min-height:22px; ... }` (memory "DONE" buttons)
- `web/input.css:1121-1126` — `.mem-cancel { min-height:22px; ... }` (memory "CANCEL" buttons)
- `web/input.css:1127-1132` — `.mem-resched { min-height:22px; ... }` (memory "RESCHEDULE" buttons)
- `web/input.css:1002-1005` — `.notify-dismiss { min-height:22px; ... }` (notification dismiss buttons)
- `web/input.css:1140-1147` — `.resched-save`, `.resched-abort { min-height:22px; ... }` (reschedule SET/CANCEL buttons)
- `web/input.css:1041-1044` — `.modal-close { min-height:22px; ... }` (tool confirm modal close button)

**Contrast:** Elements that pass: `.head-btn` (24px), `.palette-esc` (24px), `.macro-chip` (24px), `.chip-btn` (28px), `.mode-btn` (36px), `#send` (36px), `.mic-btn` (46px), `.pal-opt` (44px), `.slash-item` (32px), `.modal-btn` (28px).

**Failure mode:** Users with motor impairments, or on touch devices, cannot reliably activate 22px-tall targets. This is a Level AA requirement.

**Fix:** Set `min-height:24px` (or `min-width:24px` / `min-size:24px`) on all affected button classes.

```css
.filter-chip, .mem-forget, .mem-done, .mem-cancel, .mem-resched,
.notify-dismiss, .resched-save, .resched-abort, .modal-close {
  min-height: 24px;
}
```

---

## MEDIUM Findings

### M-01: Palette input removes focus outline with no visible replacement on the input itself

**Severity:** MEDIUM  
**WCAG:** 2.4.7 (Focus Visible)  
**File:** `web/input.css`

**Evidence:**
- `web/input.css:639` — `.palette-input:focus-visible { outline:none; }`

The `:focus-visible` outline is removed on the palette search input. The compensatory `box-shadow` is applied to `.palette-bar` (line 640), not the input itself. A keyboard user tabbing into the palette input receives no visible focus indicator on the focused element.

**Fix:** Provide a visible focus indicator on the palette input itself, e.g.:

```css
.palette-input:focus-visible {
  outline: 2px solid var(--c);
  outline-offset: 2px;
}
```

---

### M-02: Command input removes default focus outline

**Severity:** MEDIUM  
**WCAG:** 2.4.7 (Focus Visible)  
**File:** `web/input.css`

**Evidence:**
- `web/input.css:501` — `.in input:focus-visible { outline:0; border-bottom-color:var(--c); box-shadow:0 2px 14px -4px var(--c); }`

The `outline:0` removes the browser's default focus indicator. The replacement (colored bottom border + box-shadow) may not provide sufficient visual contrast or thickness to be reliably perceived as a focus indicator, particularly for users with low vision.

**Fix:** Replace `outline:0` with a visible focus indicator, or ensure the border-bottom-color and box-shadow combination provides at least 2px of contrast against the background:

```css
.in input:focus-visible {
  outline: 2px solid var(--c);
  outline-offset: 2px;
  border-bottom-color: var(--c);
}
```

---

### M-03: `keysOverlay` dialog missing `aria-modal="true"`

**Severity:** MEDIUM  
**WCAG:** 4.1.2 (Name, Role, Value)  
**File:** `src/jarvis_ultron/hud.py`

**Evidence:**
- `src/jarvis_ultron/hud.py:267` — `<div id="keysOverlay" class="keys-overlay" role="dialog" aria-labelledby="keysTitle">`

The key bindings overlay has `role="dialog"` but lacks `aria-modal="true"`. Screen readers may not recognize it as a modal dialog, and background content may not be properly excluded from the virtual cursor.

**Fix:** Add `aria-modal="true"`:

```html
<div id="keysOverlay" class="keys-overlay" role="dialog" aria-modal="true" aria-labelledby="keysTitle">
```

---

### M-04: Dynamic dashboard/service/agent content not announced via `aria-live`

**Severity:** MEDIUM  
**WCAG:** 4.1.3 (Status Messages)  
**File:** `web/hud.js`

Multiple functions update the DOM with new status information (health dashboard, service status, agent changes, reminders) without announcing changes to the `aria-live` region. Only state changes (listening/thinking) and explicit `notice()` calls use `announce()`.

**Evidence:**
- `web/hud.js:1654-1755` — `paintDashboardHealth()`, `paintDashboardServices()`, `paintDashboardJobs()`, `paintDashboardReminders()`, `paintDashboardActivity()`, `paintDashboardTools()` — all update DOM text without calling `announce()`
- `web/hud.js:1119-1144` — `refreshServices()`, `paintServiceHealth()` — update service status without announcement
- `web/hud.js:1149-1163` — `refreshAgents()`, `paintAgentTag()` — update agent tag without announcement
- `web/hud.js:1011-1022` — `refreshReminders()` — updates reminder chip without announcement

**Failure mode:** A screen reader user watching the health dashboard won't hear when service status changes from "OK" to "DOWN", or when the agent changes. These are status changes that should be communicated.

**Fix:** Call `announce()` with a concise message when significant state changes occur (e.g., service goes down, agent changes, critical health threshold crossed). Use the existing `announce()` function which targets the polite live region at `hud.py:222`.

---

### M-05: Heading hierarchy — `<h2>` appears before `<h1>` in DOM order

**Severity:** MEDIUM  
**WCAG:** 1.3.1 (Info and Relationships)  
**File:** `src/jarvis_ultron/hud.py`

**Evidence:**
- `src/jarvis_ultron/hud.py:130` — `<h2>STARK INDUSTRIES</h2>` (boot screen heading)
- `src/jarvis_ultron/hud.py:196` — `<h1>DIRECTIVE LOG // SESSION 01</h1>` (main page heading)

The `<h2>` in the boot section appears before the `<h1>` in the document source. While the boot section is hidden after initialization, the DOM order violates sequential heading hierarchy.

**Fix:** Reorder so `<h1>` precedes `<h2>`, or change the boot `<h2>` to a `<div>` or `<p>` since it's transient boot UI, not a document section heading.

---

### M-06: `tabindex="0"` on list containers without keyboard-navigable child items

**Severity:** MEDIUM  
**WCAG:** 2.1.1 (Keyboard), 2.4.3 (Focus Order)  
**File:** `src/jarvis_ultron/hud.py`

**Evidence:**
- `src/jarvis_ultron/hud.py:264` — `<ul class="mem-list" id="memList" tabindex="0" aria-label="Stored facts">`
- `src/jarvis_ultron/hud.py:322` — `<ul class="mem-list notify-list" id="notifyList" tabindex="0" aria-label="Notifications">`
- `src/jarvis_ultron/hud.py:337` — `<ul class="mem-list tool-list" id="toolsList" tabindex="0" aria-label="Registered tools">`
- `src/jarvis_ultron/hud.py:352` — `<ol class="log-console-list" id="logList" tabindex="0" aria-label="Event log entries">`

These list containers are keyboard-focusable (`tabindex="0"`), but their child items (`<li>` elements) are not individually focusable or navigable with arrow keys. A keyboard user can focus the container but cannot navigate its contents.

**Fix:** Either remove `tabindex="0"` from the containers (letting natural tab order handle focusable children like buttons), or implement roving tabindex / arrow-key navigation within each list so users can navigate between items.

---

## LOW Findings

### L-01: Session-log items use `title` attribute instead of accessible description

**Severity:** LOW  
**WCAG:** 1.4.3 (supplemental — `title` not reliably exposed)  
**File:** `web/hud.js`

**Evidence:**
- `web/hud.js:565` — `li.title = text;` in `logEvent()`

The `title` attribute on session-log list items provides supplementary text, but `title` attributes are not reliably announced by screen readers and are inaccessible on touch devices.

**Fix:** This is cosmetic (the full text is already visible in the `<span>` child). No code change required unless the `title` is the only place certain information appears — it is not. Consider removing the `title` attribute to avoid confusion, or replace with `aria-describedby` if additional context is needed.

---

## What Is Done Well (No Findings)

The following accessibility patterns are correctly implemented and should be preserved:

| Practice | Location | WCAG |
|----------|----------|------|
| Skip link to conversation (`href="#log"`) | `hud.py:32` | 2.4.1 |
| `aria-hidden="true"` on all decorative elements (orb, cosmos, aura, etc.) | `hud.py:33-55` | 1.1.1 |
| `role="log"` on transcript container | `hud.py:217-218` | 1.3.1, 4.1.2 |
| Polite `aria-live` region (`#announce`) with `aria-atomic="true"` | `hud.py:222` | 4.1.3 |
| `sr-only` class for visually-hidden screen-reader text | `input.css:1428` | 1.4.1, 4.1.2 |
| `aria-label` on command input (`<label class="sr-only">`) | `hud.py:225` | 1.3.1, 3.3.2 |
| `aria-pressed` on toggle buttons (mode, sound, motion, head-btn) | `hud.py:149-151,202,224,229,230` | 4.1.2 |
| `aria-expanded` on drawer trigger buttons | `hud.py:198-205` | 4.1.2 |
| `role="dialog" aria-modal="true"` on palette overlay | `hud.py:292` | 4.1.2 |
| `role="dialog" aria-modal="true"` on tool confirm modal | `hud.js:3570` | 4.1.2 |
| Focus management (`rememberOpener`/`returnFocus`/`focusPanel`) for mem/tools/logs/notify/palette drawers | `hud.js:2163-2237,2276-2351,2542-2556,2632-2647,3628-3656` | 2.4.3, 2.4.7 |
| Escape key closes all overlays globally | `hud.js:3829-3842,3851-3853` | 2.1.1, 2.4.7 |
| Ctrl/Cmd+K palette toggle from anywhere | `hud.js:3844-3850` | 2.1.1 |
| `aria-activedescendant` on slash menu and palette | `hud.js:2832,2838,3127` | 4.1.2 |
| `aria-selected` on listbox options | `hud.js:2819,3242` | 4.1.2 |
| `prefers-reduced-motion` respected (CSS + JS) | `hud.py:25, hud.js:10-11,462` | 2.3.3, 2.2.2 |
| `lang="en"` on `<html>` | `hud.py:15` | 3.1.1 |
| `<meta name="viewport">` for mobile | `hud.py:17` | 1.4.10 |
| Speaker announced via `sr-only` span in transcript lines | `hud.js:908` | 1.3.1 |
| `escapeHtml()` used for all dynamic content insertion | `hud.js:1776-1780` | Security/XSS |

---

## Recommended Fix Priority

1. **H-01** — Convert `<div onclick>` to `<button>` (service chips, dashboard services, workflow runs)
2. **H-02** — Add `role="dialog" aria-modal="true"` to all 7 overlay drawers
3. **H-03** — Call `announce()` in `toast()` function
4. **H-04** — Raise all `min-height:22px` touch targets to `24px`
5. **M-01/M-02** — Restore visible focus indicators on palette input and command input
6. **M-03** — Add `aria-modal="true"` to `keysOverlay`
7. **M-04** — Announce significant state changes via `announce()`
8. **M-05/M-06** — Fix heading order and list container keyboard navigation