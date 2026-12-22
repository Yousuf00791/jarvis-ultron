# V15 Findings

## Context
Building on V14 (command palette, reminder DONE, /remind slash) shipped at commit 8fd558f.
All V6–V13 locked markers must be preserved.
V14 verified: 60 unit tests OK, axe 0 on all views, probe 29/30 pass (1 race on /remind polling, disproven via direct API).

## Design Direction (from ui-ux-pro-max + frontend-design-direction)
- Purpose: command center / operations dashboard, dense and scannable
- Tone: industrial holographic, premium sci-fi, not generic
- Audience: operator repeating directive workflows; needs to scan health, tools, notifications at a glance
- Memorable detail: system health quadrant + quick-action chips + notification bell
- Constraints: no new dependencies, local-first, axe 0 WCAG 2.2 AA, reduced-motion/MOTION pause, mobile-responsive

## Decisions
- Macros stored as MemoryStore facts with "macro:" prefix (no new table, no migration)
- Session save/load as JSON snapshots stored in memory db (file-based would need fs access; keep in-memory for now, persist via /api/remember facts)
- Notification center as new drawer in head-tools (bell icon)
- System health quadrant as fixed panel top-left, below head
- Quick-action chips as a row below conversation-head
- Persona themes: CSS variables per persona applied to body.state-jarvis/friday/ultron

## Locked Markers to Preserve (V6–V14)
- t.closest('.mem-drawer,.keys-overlay') exact in hotkey handler
- document.querySelectorAll('.hint').forEach + input.value = h.dataset.hint
- logEvent('CMD ' + name, 'cmd'), LOG_CAP = 200
- logUnread = 0; paintLogBadge() after boot
- logLiveAt = performance.now() + 2500 gate
- /scan prints "SCAN COMPLETE // ALL SYSTEMS NOMINAL"
- .core-ring dual counter-rotating arcs
- .mobile-instruments strip (#mTurns, #mLatency, #mUptime)
- #sLog rail hidden, #logDrawer console LOG_CAP=200
- COMMANDS entries, /remind, /palette, /remind conversion
- Palette: Ctrl/Meta+K, focus trap/return, backdrop click, blur panel, ARIA listbox/combobox
