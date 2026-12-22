# V16 Findings

## Context
Building on V15 (commit 7da6433) which added 18 features: quick-action chips, system health quadrant, notification center, saved macros, tool invocation from palette, /macro slash, /history slash, reminder cancel, CRT toggle, holographic hover scans, VU meter canvas, loading overlay, persona themes, glassmorphism.
69 unit tests pass. design_pass: axe 0 (1 label mismatch fixed).

## V15 Shipped Surface (to preserve & refine)
- head-tools: PALETTE, NOTIF, MEMORY, EXPORT, FOCUS, TOOLS, LOGS, KEYS
- quick-chips: STATUS, SCAN, CLEAR, PERSONA, MUTE, MOTION, CRT, PALETTE
- health-quadrant: LINK, TOOLS, VOICE, UPTIME, JOBS, REMINDERS
- notifyDrawer: NOTIFICATION CENTER with filter chips (ALL/SYSTEM/ALERTS/COMMANDS)
- palette: DIRECTIVES, PERSONAS, RECENT, MACROS, TOOLS groups + tool confirm modal
- /macro save|delete, /history <search>, /remind conversion
- VU meter canvas (#vuMeter), loadingOverlay, body.crt mode, body.state-* themes

## Decisions for V16
- No new dependencies (local-first constraint preserved)
- Sound via Web Audio API (oscillator/gain), no audio files
- Keyboard customizer stores remaps in MemoryStore facts ("keybind:" prefix)
- Scheduler UI renders in memory drawer pending section (due-time sorted)
- Session save/load as palette group + head dropdown

## Locked Markers (V6–V15) to Preserve
- t.closest('.mem-drawer,.keys-overlay') exact in hotkey handler
- input.value = h.dataset.hint intact
- logEvent('CMD ' + name, 'cmd'), LOG_CAP = 200
- logUnread = 0; paintLogBadge() after boot
- logLiveAt = performance.now() + 2500 gate
- /scan prints "SCAN COMPLETE // ALL SYSTEMS NOMINAL"
- .core-ring dual counter-rotating arcs
- .mobile-instruments strip (#mTurns, #mLatency, #mUptime)
- #sLog rail hidden, #logDrawer console LOG_CAP=200
- Palette: Ctrl/Meta+K, focus trap/return, backdrop click, blur panel, ARIA listbox/combobox
- V15 additions: quick-chips, health-quadrant, notifyDrawer, /macro, /history, reminder cancel, CRT, VU meter, loadingOverlay

## Open Questions (to resolve with user)
- Does V16 need a "command log" visual (history of executed commands with timestamps)?
- Should the health quadrant be collapsible / draggable?
- Any specific sound aesthetic (retro terminal, sci-fi chimes, minimal clicks)?
