# Round-2 design review — conversation-first HUD (2026-12-19)

Four independent agents reviewed the current build after P0/P1: visual design,
UX/WCAG 2.2, implementation/performance, and brutal product critique. Evidence:
`web/input.css`, `web/hud.js`, `src/jarvis_ultron/hud.py`, `app.py`, `listen.py`,
`cli.py`, screenshots `p1_desktop.png`, `p1_ultron.png`, `p1_short.png`, live axe
scans at four viewports. No code was changed by this review.

## My verdict
**Still mediocre — structurally better, functionally fragile.** The hierarchy
inversion was the right call: conversation is now the hero and the orb is a
140px status eye. But the promoted hero is an ~85% empty rectangle, voice is
still a small button inside a text-input bar, and the headline P1 feature
(push-to-talk) is broken by a silence-timing bug. This is not yet a product
someone would choose to use; it is a much better prototype with real defects.

## Where the reviewers agree
1. **Empty-stage problem.** The large conversation panel holds one italic SYS line; at 1440×900 it reads like an app that failed to load. Short viewport (1280×495) is the better composition.
2. **Voice-first identity contradiction.** MIC is a 34px button inside a text bar; feedback is scattered across button pulse, 12px interim line, waveform, and orb. The UI still says "type first."
3. **Conversation is a debug log.** Wrapping/scrolling/focus are technically fixed, but flat 14px monospace lines, `WHO>` prefixes, no turn structure, no readable measure, and no empty-state guidance make it unpleasant to read.
4. **Persona is still mostly hue + copy.** Motion timings (0.18/0.12/0.42s) are imperceptible; geometry and typography never change. `--line` stays hardcoded cyan (`rgba(95,242,255,.2)`) and `.mode-btn.active` background stays cyan in all modes, so the new color is pasted onto a cyan dashboard.
5. **Chrome theater.** CPU/MEM/disk chips tell you nothing about the assistant; five places say "JARVIS"; the mic state is not exposed to assistive tech.

## Critical implementation defects (from the implementation agent)
- **PTT cuts off before speech.** Our fix for the streaming hang broke the normal case: `collect_until_silence` and `_capture_streaming` now exit after ~20 quiet frames (600ms) even if no speech was ever heard. Press MIC, pause, speak → "No speech detected." This is the single most damaging bug.
- **Lock held across blocking I/O.** `Assistant.listen_once()` holds `_lock` through capture + STT + brain + TTS. While MIC is open, `/api/chat` and `/api/mode` block past their 12s/8s client timeouts. Client abort doesn't cancel the server thread; pressing MIC again stacks hung handlers.
- **Interim transcript is dead unless `--stream`.** Partials are only emitted in the streaming capture branch; default HUD invocation without `--stream` never writes `/api/partial`.
- **`switch_mode()` is unsynchronized** and leaves `activity="thinking"` stuck; concurrent `/api/state` reads can see torn state.
- **Structured MIC error unreachable** because `fetchJson` throws on non-OK before parsing the 503 body.
- **Stale partial polls** can re-write "hearing..." after the turn ends; no sequence guard.
- **HUD mode disables scheduled jobs/compaction** (they only ran in `run_forever()`, now bypassed).
- Shared SQLite connection accessed from handler threads without a DB lock; wake gate still applied to push-to-talk; reply scraped from history instead of returned by the turn.

## UX/a11y findings (live axe, 4 viewports)
- **P1:** `#mic` accessible name "Push to talk" omits visible "MIC" — WCAG 2.5.3 Label in Name, serious axe violation in all six scans. Fix: `aria-label="MIC — push to talk"`.
- **P1:** `max-width:900px` breakpoint collapses the layout: at 390px the input is 22px wide and the rail overlaps the panel. Short-height layout is fine; width breakpoint is broken. Needs a real stacked layout at ≤700px.
- **P2:** `#partial` is a polite live region updated every 250ms (12 DOM mutations in 2.5s); auto-scroll yanks readers away from history; no `<main>` landmark/skip link; mic busy state not exposed via `aria-busy`; 21 color-contrast incompletes (manual sampling shows actual text 5.9–16.5:1, so AA passes but is not machine-verifiable).
- **Wrong doc claim:** `DESIGN-TOKENS.md` says "22 passes, 0 violations"; real WCAG 2.1/2.2 scan is 35 passes, 2 violations, 1 incomplete rule (21 nodes).
- **Verified good:** focus order, focus rings, target sizes, keyboard transcript scrolling, mode sync, rendered contrast, no console errors, short-viewport reflow.

## Disagreement note
Two reviewers said the ULTRON orb renders white/silver; the `p1_ultron.png` screenshot I inspected shows a red-tinted orb and red accents. The code-level finding they agree on — hardcoded cyan `--line` and active-button tint — is real and explains the "red pasted on cyan" impression. Trust the code finding; treat the orb-color claim as unresolved rather than confirmed.

## Prioritized next moves
1. **Reliability first:** fix pre-speech silence timeout; use separate mic lock / short state critical sections; server-side capture cap below HTTP timeout; cancel semantics; bypass wake gate for PTT; return actual reply from the turn.
2. **Voice-first redesign:** make MIC the primary control (large centered push-to-talk), keyboard secondary; one focal listening surface with interim text; kill scattered feedback; add an intentional standby state with example directives.
3. **Make conversation designed:** readable measure (~65ch), turn hierarchy, sans-for-prose or at least weight/size contrast, reduced tracking, "jump to latest" when scrolled up.
4. **Persona as shape, not hue:** persona-driven `--line`/radius/rule, ULTRON octahedron/sharp rings and stepped waveform, JARVIS calm precise, FRIDAY quick; give the orb a pupil.
5. **A11y cleanup:** MIC label, stacked breakpoint, main landmark, `aria-busy`, live-region debounce, doc numbers.

Bottom line: P1 fixed the size mistake but traded it for an empty stage and exposed reliability bugs. Fix the mic/lock defects before any further visual polish.
