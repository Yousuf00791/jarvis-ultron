# Energy Core HUD — consolidated design review (2026-12-19)

Reviewed by four independent agents: visual design critique, UX/WCAG 2.2 audit,
implementation/performance review, and brutal product critique. Target: commit
`59ea789` (Energy Core HUD). No code was changed in this review.

## My verdict
**Strong demo, weak interface. Not 100× better — different and shinier.**
The orb is the only genuinely premium element; everything around it is competent
but stock sci-fi dashboard vocabulary. More importantly, the design fails its
core job: the actual conversation is trapped in a 34px ellipsized strip while the
decoration owns ~55% of the viewport. It currently behaves like a screensaver
with a chat box bolted on.

## Where the reviewers agree (highest confidence)
1. **Hierarchy is inverted.** Orb + big name + status pill + persona chip + brand
   all compete for first read. The information the user came for is smallest.
2. **The transcript is unusable.** `#log` is 34px tall, `overflow:hidden`,
   `white-space:nowrap`, ellipsized, not focusable, cannot scroll. Long replies
   are silently truncated (UX H2, product dealbreaker).
3. **Persona color does not reach the orb.** The Fresnel shader adds a literal
   white term (`vec3(0.85)*f`), bloom is 0.62, and thinking overwrites `uColor`
   with violet. ULTRON appears cyan-white/red CSS only (visual #1, impl #3).
4. **There is no real voice control.** No mic button, no push-to-talk, no interim
   transcript. "Listening" is triggered by pressing Enter (product).
5. **Status is theater.** CPU/MEM/disk chips tell you nothing about the assistant;
   the state pill is 9px, not announced, and a hardcoded 1.7s timer lies about
   speaking. Stalled commands leave the pill stuck in THINKING (UX H1/M6/M7).
6. **Short viewport and zoom break.** At 1280×495 and 360×640 the title, tagline,
   waveform and transcript overlap; `position:fixed` + `overflow:hidden` prevents
   recovery (visual, UX M8).
7. **Typography is flat and over-tracked.** 9–12px everywhere except the 54px
   name; `.28em`/`.44em` tracking hurts recognition; `text-indent:.42em`
   over-corrects and misaligns title vs tagline (visual).

## Critical implementation bugs
- **Chromatic pass forces `alpha=1`** (`web/hud.js:131`): the full-screen Paper
  god-ray backdrop is completely occluded but still rendered at 2× DPR — the
  largest wasted GPU cost (impl CRITICAL #1).
- **`applyColor()` passes a `THREE.Color` to `getShaderColorFromString()`**
  (`web/hud.js:152`), which only accepts strings/arrays → gray/NaN uniform; also
  mixes linear-sRGB with sRGB (impl HIGH #2).
- **`killTweensOf()` targets parents, not children** (`hud.js:167`), so state
  tweens fight and values jump (impl #4).
- **Reduced motion never re-renders color changes and gets stuck THINKING**
  (impl #6, UX M6).
- **Fetch has no timeout/error handling**; mode handler can stick in THINKING
  (impl #7, UX H1).
- **`document.body.className = 'state-'+next` wipes base utility classes**
  (impl #11); `gsap` null guards inconsistent (#12).
- **axe result:** 33 passes, 1 real `region` violation, ~20 color-contrast
  incompletes (not "0 violations" as the token doc claimed). Input focus is
  invisible because `.in input{outline:0}` beats `:focus-visible` (UX H3).

## What is genuinely good (keep)
- Chrome restraint: no panels/cards, floating minimal labels.
- One typographic system, coherent tracking language (needs tiering).
- Real four-state machine with distinct shader/bloom/scale behavior.
- Reduced-motion intent, `aria-pressed`, focus-visible on buttons, AXE mostly clean.
- Fresnel + bloom orb is a strong asset — just too large and wrongly colored.

## Prioritized fix plan

### P0 — correctness (do first)
1. Chroma shader: `float a=texture2D(tDiffuse,vUv).a; gl_FragColor=vec4(r,g,b,a);`
   set `renderer.setClearColor(0x000000,0)`; cap Paper `minPixelRatio:1`,
   `maxPixelCount:~2.1M`; consider dropping one WebGL layer.
2. `applyColor`: pass the hex string to `getShaderColorFromString`; set only
   `u_colors` via `setUniforms`; stop violet override; restore persona color on
   idle; kill real tween targets / add `overwrite:true`.
3. Add `AbortController` + ~10s timeout to `/api/chat`; `try/catch/finally`
   always settles state; use plain `setTimeout` for state resets; guard all gsap.
4. Transcript: `overflow-y:auto`, `tabindex=0`, wrapping lines, ≥13px text,
   taller container, last-20-line cap; add scrims behind text; input focus ring.
5. Landmarks (`<header>`, `<footer role=region>`), `role=status aria-live=polite`
   on state pill, toggle state classes without wiping base classes; reduced
   motion must still set text/status and render once.

### P1 — the actual step change
6. **Invert hierarchy:** conversation becomes the hero (~60–70% viewport) with
   readable multi-line replies; shrink orb to a 100–160px "eye" near the input
   or corner that pulses with state.
7. **Build a real voice loop:** prominent mic / push-to-talk, interim transcript
   while listening, state driven by actual STT/TTS events.
8. **Make personas behavioral:** distinct greeting, vocabulary, cadence and
   motion signature (JARVIS precise/instant, ULTRON angular/faster/red-only);
   persona color visible in every state.
9. **Type system:** display 36–54px / weight 500 / .26em; labels 11–12px/.12em;
   body 13–14px/.03em. Reduce over-tracking, fix text-indent to half tracking.
10. **Consolidate signal:** remove decorative telemetry into a diagnostics
    drawer; one status line; mode rail grouped/labeled and synchronized.
11. **Design the orb properly:** segmented arc-reactor geometry, visible wire
    core, counter-rotating rings, fewer motes, radial fade, no confetti.
12. **Reflow:** rem-based flow/grid instead of fixed px; allow scroll; design for
    360px width and 495px height; scrims for text over shader.

## Bottom line
Keep the Fresnel orb as an asset, but demote it from hero to status element and
give the screen back to conversation and microphone. Fix the P0 bugs before any
further aesthetic work. Until then, "100× better" is not supported by the artifact.

## P0 implementation status (2026-12-19)
Implemented in commit after this review:
- Chroma shader preserves alpha; Paper shader DPR capped; renderer clear alpha=0.
- `applyColor` uses hex strings; only `u_colors` is uploaded; reduced motion immediate.
- Persona color restored on idle; violet override removed; real tween targets killed.
- Bloom reduced to 0.38 base with higher threshold so persona color survives.
- `AbortController` timeouts + error text; state always settles via plain timers.
- Stale `/api/state` responses guarded by generation counter; mode click applies
  the `/api/mode` response directly, fixing the JARVIS/ULTRON desync.
- Transcript scrollable, wrapping, 13px, scrim, 20-line cap; input focus ring.
- `<header>`/`<footer role=region>` landmarks, status live region, aria-hidden decor.
- Body state classes toggled instead of overwriting base classes.
- Pointer parallax coalesced into animate(); ring opacity bounded.
Verified: 96/96 tests, `node --check` clean, axe 22 passes/0 violations, no page
errors, ULTRON screenshot shows red orb + synchronized rail, reduced-motion boot hidden.
## P1 implementation status (2026-12-19)
- Conversation is now the hero: large scrollable transcript panel (left 180 / right 184 / top 104 / bottom 24), 14px wrapping text, scrim, focusable.
- Orb demoted to a 140px status eye at bottom-right with the same Fresnel/glow but capped DPR and cheaper post stack.
- Real push-to-talk: MIC button → `/api/listen-once` using the backend mic + faster-whisper; `/api/partial` streams interim text; HUD mode no longer runs a competing continuous mic loop.
- Personas differ behaviorally: distinct greeting logged on switch, distinct motion signature (JARVIS precise .18s, FRIDAY fast .12s, ULTRON slow .42s), persona color visible in all states.
- Fixed streaming capture hang on pure silence; state/activity exposed by `/api/state`.

Verified: 99/99 tests, axe 23 passes/0 violations, no page errors, ULTRON red screenshot, MIC endpoint returns quickly with no speech.
