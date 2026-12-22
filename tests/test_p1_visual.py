import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.hud import _PAGE

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "web" / "hud.js").read_text(encoding="utf-8")
CSS = (ROOT / "web" / "input.css").read_text(encoding="utf-8")


class TestP1VisualRedesign(unittest.TestCase):
    def test_particle_core_and_saturated_persona_colors(self):
        for marker in ('CLOUD_COUNT = 5200', 'DUST_COUNT = 900', 'cloudGeo.setAttribute(\'aSeed\'',
                       'cloudUniforms', 'uCore', 'uEdge', 'uMorph', 'uVoice',
                       'ringMat.color.copy(ring)', 'starGeo', 'makeHaloTexture', 'haloMat',
                       'personaFx()', 'tickPos', 'ring2Speed', 'trailGeometry', 'trailMaterial',
                       'orbitA', 'orbitB', 'orbitAMat', 'orbitBMat', 'scanMat', 'glintMat',
                       'makeGlintTexture', 'vertexColors: true'):
            self.assertIn(marker, JS)
        self.assertIn('mix(uCore, uEdge, k * 0.9)', JS)
        self.assertIn('voiceEnergy', JS)
        self.assertNotIn('uFresnel', JS)
        self.assertNotIn('fresnelUniforms', JS)

    def test_hero_orb_and_mobile_presence(self):
        self.assertIn('left:50%; top:var(--orb-top); transform:translate(-50%,-50%) translateZ(120px)', CSS)
        self.assertIn('left:max(6vw, calc(50% - 440px)); right:max(6vw, calc(50% - 440px))', CSS)
        self.assertIn('body.has-lines { --orb-top:23%; --orb-size:min(32vh,320px); }', CSS)
        self.assertIn('class="mobile-core"', _PAGE)
        self.assertIn('id="mobileInitial"', _PAGE)
        self.assertIn('.mobile-core{display:grid', CSS)
        self.assertIn('mobileInitial.textContent = state.display[0]', JS)
        self.assertIn('#orb{display:block;clip-path:circle(50%);transition:none}', CSS)
        self.assertIn('--orb-size:min(48vw,190px)', CSS)
        self.assertIn('.in{display:grid;grid-template-columns:46px 12px minmax(0,1fr) auto auto', CSS)
        self.assertIn('.in .mic-btn{grid-column:1;grid-row:1/3;align-self:center}', CSS)
        self.assertIn('document.body.classList.add(\'has-lines\')', JS)

    def test_designed_idle_state(self):
        for marker in ('class="standby-lead"', 'class="standby-options"', 'class="hint"',
                       'data-hint="what can you do"'):
            self.assertIn(marker, _PAGE)
        self.assertIn('document.querySelectorAll(\'.hint\').forEach', JS)
        self.assertNotIn('aria-hidden="true">AWAITING DIRECTIVE', _PAGE)

    def test_glow_discipline_and_display_type(self):
        self.assertIn('--font-display:', CSS)
        self.assertIn('font-family:var(--font-display)', CSS)
        self.assertIn('color-mix(in srgb,var(--c) 4%,transparent)', CSS)
        self.assertNotIn('class="beam beam-a"', _PAGE)
        self.assertNotIn('bgUniforms.u_colors = [getShaderColorFromString(hex)', JS)
        self.assertIn('UnrealBloomPass(new THREE.Vector2(140, 140), 0.18', JS)
        self.assertEqual(JS.count('text-shadow:0 0 24px color-mix'), 0)

    def test_orb_hero_composition(self):
        self.assertNotIn('id="name"', _PAGE)
        self.assertNotIn('id="tagline"', _PAGE)
        self.assertIn('DIRECTIVE LOG // SESSION 01', _PAGE)
        self.assertIn('--orb-size:min(56vh,580px)', CSS)
        self.assertIn('top:calc(var(--orb-top) + var(--orb-size) * 0.5 + 8px)', CSS)
        self.assertIn('#orb{display:block;clip-path:circle(50%)', CSS)

    def test_v3_atmosphere_typography_and_shortcuts(self):
        for marker in ('class="aura"', 'class="grain"', 'class="mode-glyph"',
                       'aria-hidden="true">1</kbd>', 'aria-hidden="true">2</kbd>', 'aria-hidden="true">3</kbd>'):
            self.assertIn(marker, _PAGE)
        for marker in ('--font-body:"Segoe UI Variable Text"', '.aura {', '@keyframes auraBreathe',
                       '.grain {', 'font-family:var(--font-body)', '.mode-glyph {', '.mode-btn kbd {',
                       '@keyframes coreDot', '@keyframes coreRing', 'body.state-thinking .aura',
                       'body.motion-paused .aura',
                       '.aura,.status-island i { animation:none !important; }'):
            self.assertIn(marker, CSS)
        for marker in ('PERSONA_ORDER', "['1', '2', '3'].indexOf(e.key)", "e.key === '/'",
                       'orbitA.rotation.z += ringSpin * fx.orbitSpeed', 'glintMat.opacity = glintBase',
                       'scanTarget', 'Math.min(window.devicePixelRatio || 1, 2)'):
            self.assertIn(marker, JS)

    def test_v4_projection_chamber_and_instrument_deck(self):
        for marker in ('class="aurora"', 'class="stage-floor"', 'class="hud-frame"',
                       'class="hud-meta left"', 'id="fps"', 'id="clock"', 'class="brand-mark"'):
            self.assertIn(marker, _PAGE)
        for marker in ('.aurora {', '@keyframes auroraDrift', '.stage-floor {', '--horizon:calc',
                       '.hud-frame {', '.hud-meta {', '.brand-mark {', 'modeGlyphSpin',
                       '.in:focus-within', '#send::after', 'body.motion-paused .aurora::before',
                       'body.motion-allowed .aurora::before'):
            self.assertIn(marker, CSS)
        for marker in ('bezelMat', 'bezelSpeed', 'pulseMat', 'pulsePhase', 'starsNear',
                       'starsFar', 'fpsEl', 'clockEl', 'updateClock', 'auroraDrift'):
            self.assertIn(marker, JS + CSS)

    def test_v5_deep_space_instruments_and_session_rail(self):
        for marker in ('class="cosmos"', 'class="radar"', 'class="constellation a"',
                       'class="constellation b"', 'class="session-rail"', 'id="sTurns"',
                       'id="sLatency"', 'id="sUptime"', 'id="vu"', 'class="tm-pips"',
                       'class="tm-meter"', 'id="turnMeta"', 'class="head-meta"'):
            self.assertIn(marker, _PAGE)
        for marker in ('.cosmos {', '@keyframes cosmosDrift', '@keyframes shootingStar',
                       '.radar {', '@keyframes radarSpin', '@keyframes radarSweep', '.radar span {',
                       '.constellation {', '@keyframes constellationDrift', '.session-rail {',
                       '.session-grid {', '.vu i {', '.tm-pips {', '.tm-meter {', '.head-meta {',
                       'body.motion-paused .cosmos', 'body.motion-paused .radar::before',
                       'body.motion-allowed .radar::before',
                       '.cosmos::before,.cosmos::after,.radar::after { display:none !important; }'):
            self.assertIn(marker, CSS)
        for marker in ('spikeMat', 'makeBeacon', 'beaconAMat', 'beaconBMat', 'vuBars', 'calmMeters',
                       'recordTurn', 'paintSession', 'sessionStart', 'mCpu', 'mMem', 'mDisk',
                       'starsNear.material.opacity'):
            self.assertIn(marker, JS)

    def test_v6_observatory_deck_glow_log_and_gyroscope(self):
        for marker in ('class="floor-glow"', 'class="motes"', 'class="si-sweep"',
                       'class="session-log" id="sLog"', 'class="side-instrument"',
                       'id="autonomyTag"', 'class="link-bars"', 'class="boot-reticle"'):
            self.assertIn(marker, _PAGE)
        for marker in ('.floor-glow {', '.stage-floor { --voice:.4; }', '@keyframes moteRise',
                       '.motes {', '.si-sweep {', '@keyframes siSweep', '.session-log {',
                       '@keyframes logIn', '.side-instrument {', '.side-value {',
                       '.link-bars {', '@keyframes linkPulse', '.boot-reticle {',
                       '@keyframes bootRing', 'body.motion-paused .motes i',
                       'body.motion-allowed .motes', 'body.motion-paused .si-sweep',
                       'body.motion-allowed .state-thinking .si-sweep',
                       'translate3d(calc(var(--px,0) * -14px)'):
            self.assertIn(marker, CSS)
        for marker in ('const orbitC =', 'orbitCMat', 'beaconCMat', 'logEvent', 'pxTarget',
                       "setProperty('--px'", "setProperty('--voice'", 'stageFloor',
                       'autonomyTag', 'sLog', 'loggedMode'):
            self.assertIn(marker, JS)

    def test_v7_containment_cage_telemetry_band_and_deck_grid(self):
        for marker in ('class="floor-rings"', 'class="si-meter"'):
            self.assertIn(marker, _PAGE)
        for marker in ('.floor-rings {', '@keyframes floorSweep', '.floor-rings::after {',
                       '.floor-rings i:nth-child(2)', 'opacity:calc(.48 + var(--voice,.4) * .52)',
                       '.si-meter {', '.si-meter b {', '@keyframes siMeter',
                       'body.motion-paused .floor-rings::after', 'body.motion-paused .si-meter b',
                       'body.motion-allowed .floor-rings::after', 'body.motion-allowed .si-meter b',
                       '.floor-rings::after { display:none !important; }',
                       'rotateX(74deg)'):
            self.assertIn(marker, CSS)
        for marker in ('const cage = new THREE.LineSegments', 'WireframeGeometry',
                       'IcosahedronGeometry(0.72, 1)', 'makeTelemetryTexture',
                       'const teleRing', 'cageBase', 'teleBase', 'cage.rotation.y',
                       'teleRing.rotation.z', 'cageMat.opacity', 'teleMat.opacity',
                       "[cageMat, ring], [teleMat, edge]"):
            self.assertIn(marker, JS)

    def test_v8_deck_tools_memory_export_focus_legend(self):
        SRC = (ROOT / "src" / "jarvis_ultron" / "hud.py").read_text(encoding="utf-8")
        for marker in ('class="head-tools"', 'id="memBtn"', 'id="exportBtn"',
                       'id="focusBtn"', 'id="keysBtn"', 'id="memDrawer"',
                       'id="keysOverlay"', 'class="keys-grid"', 'KEY BINDINGS'):
            self.assertIn(marker, _PAGE)
        for marker in ('/api/memory', '/api/transcript', '/api/forget'):
            self.assertIn(marker, SRC)
        for marker in ('.head-tools {', '.head-btn {', '.mem-drawer {', '.mem-list {',
                       '.keys-grid {', '@keyframes drawerIn', '@keyframes keysIn',
                       'body.focus-mode .mode-rail',
                       'body.motion-paused .mem-drawer.open',
                       'body.motion-allowed .mem-drawer.open',
                       '.mem-drawer.open,.keys-overlay.open,.mem-list li { animation:none !important; }',
                       'body.motion-allowed .keys-overlay.open',
                       '-webkit-line-clamp:5'):
            self.assertIn(marker, CSS)
        for marker in ('function renderMemory', 'function setMemory', 'function setLegend',
                       'function setFocus', "'/api/forget'", "'/api/transcript'",
                       'cmdHistory', 'histCaret', "e.key === 'ArrowUp'",
                       "e.key === 'Escape'", "e.key === '?'", 'focus-mode',
                       "classList.toggle('open', open)"):
            self.assertIn(marker, JS)

    def test_v9_command_layer_tools_trends_callouts(self):
        SRC = (ROOT / "src" / "jarvis_ultron" / "hud.py").read_text(encoding="utf-8")
        MEM = (ROOT / "src" / "jarvis_ultron" / "memory.py").read_text(encoding="utf-8")
        for marker in ('id="toolsBtn"', 'id="toolsDrawer"', 'id="toolsList"',
                       'class="core-callouts"', 'class="callout co-a"', 'id="slashPop"',
                       'role="combobox"', 'aria-autocomplete="list"', 'id="trMem"',
                       'class="trend-row"', 'aria-label="Registered tools"'):
            self.assertIn(marker, _PAGE)
        for marker in ('/api/tools', '/api/remember', '/api/clear'):
            self.assertIn(marker, SRC)
        self.assertIn("def clear_history", MEM)
        for marker in ('.core-callouts {', '.callout {', '@keyframes calloutIn',
                       '.slash-pop {', '.slash-item {',
                       '.trend {', '.risk.safe', '.tool-list .mem-key',
                       '.slash-item[aria-selected="true"]',
                       'body.motion-paused .callout', 'body.motion-allowed .callout',
                       'body.focus-mode.has-lines'):
            self.assertIn(marker, CSS)
        for marker in ('function renderTools', 'function setTools', 'function execSlash',
                       'function renderSlash', 'function pushTrend', 'function drawTrend',
                       "const COMMANDS", "'/api/tools'", "'/api/remember'", "'/api/clear'",
                       "e.key === 't'", 'aria-activedescendant'):
            self.assertIn(marker, JS)

    def test_v10_continuous_activity_stream(self):
        """The ACTIVITY rail must stream on its own, not only on user requests."""
        for marker in ('const ACTIVITY_TAG = {', 'logEvent(ACTIVITY_TAG[next]',
                       "logEvent('HUD ONLINE')", "logEvent('LINK LOST', 'alert')",
                       "logEvent('LINK RESTORED')", "logEvent('MIC OPEN')",
                       "logEvent('MIC CLOSED')", "logEvent('CMD ' + name, 'cmd')",
                       'let linkUp = true;', 'let remSeen = 0;', 'let memSeen = -1;',
                       "logEvent('CORE NOMINAL')", 'logEvent(ACTIVITY_TAG[activity]',
                       'topText.textContent === text',
                       'while (sLog.children.length > 6)'):
            self.assertIn(marker, JS)
        # idle is an event too, and no duplicate flood: same text re-stamps.
        self.assertNotIn("if (next !== 'idle') logEvent(", JS)
        self.assertIn("idle: 'IDLE'", JS)
        self.assertIn("pending ? String(pending) + ' PENDING'", JS)

    def test_v10_dashboard_surface(self):
        """Link health, live callouts, runnable hints and the V hotkey."""
        for marker in ('id="sysMeta"', '<kbd>V</kbd>', 'voice capture'):
            self.assertIn(marker, _PAGE)
        for marker in ('.session-log li.k-cmd span', '.session-log li.k-alert span',
                       'body.link-down .link-bars i', 'body.link-down .hud-meta.left span',
                       'body.motion-paused .session-log li',
                       'body.link-down .status-island i'):
            self.assertIn(marker, CSS)
        for marker in ('function setLink(up)', "classList.toggle('link-down', !up)",
                       "meta.textContent = up ? 'SYS // ONLINE' : 'SYS // OFFLINE'",
                       "logEvent('LINK LOST', 'alert')", "logEvent('CMD ' + name, 'cmd')",
                       'function uptimeText()', "'UPTIME ' + uptimeText()",
                       'const coOut = document.getElementById', 'lastOutPct',
                       "'OUTPUT ' + outPct", "e.key === 'v'", 'mic.click()',
                       'A suggested directive runs on click'):
            self.assertIn(marker, JS)
        self.assertIn('input.value = h.dataset.hint;', JS)
        self.assertIn('sendChat();', JS.split('input.value = h.dataset.hint;')[1])

    def test_v11_activity_polish_recent_and_link_probe(self):
        for marker in ('id="sLogCount"', 'class="recent-wrap"', 'id="recentList"',
                       'aria-label="Recent directives"'):
            self.assertIn(marker, _PAGE)
        for marker in ('.recent-list button {', '.recent-list button:hover', 'min-height:24px',
                       '.session-log li.k-cmd span::before', '.session-log li.k-alert span::before',
                       '.log-count {', '@media (max-height:780px)'):
            self.assertIn(marker, CSS)
        for marker in ('function renderRecent', 'function pushRecent',
                       'recentCmds = recentCmds.filter', 'pushRecent(text);',
                       "if (name === '/link')", "'LINK OK // '", "'LINK DOWN // '",
                       'logCount++', 'sLogCount.textContent', 'li.title = text',
                       "active.closest('#recentList')", "(again || recentList.querySelector('button')",
                       "if (!input || chatBusy) return;",
                       "cmd: '/link'"):
            self.assertIn(marker, JS)

    def test_v12_a11y_focus_and_state_review(self):
        """Review fixes: real dialog semantics, drawer focus, Esc stop, mode-safe polls."""
        for marker in ('role="dialog"', 'aria-labelledby="keysTitle"', 'id="keysTitle"',
                       'aria-controls="keysOverlay"', 'id="toolsFilter"',
                       'class="filter-chip"', 'data-risk="dangerous"',
                       '<kbd>Enter</kbd>', '<kbd>T</kbd>'):
            self.assertIn(marker, _PAGE)
        for marker in ('function rememberOpener', 'function returnFocus', 'function focusPanel',
                       "t.closest('.mem-drawer,.keys-overlay')",
                       'if (micBusy) listenOnce();', 'const modeAt = modeSeq;',
                       'modeAt !== modeSeq', 'if (e.repeat) return;',
                       "if (e.key === 'Tab') { hideSlash(); return; }",
                       "el.setAttribute('aria-hidden', 'true')"):
            self.assertIn(marker, JS)
        # Only speak() may hide an AI line from AT; slash readouts stay readable.
        line_fn = JS.split('function line(text, who, cls)')[1].split('\n}')[0]
        self.assertNotIn('aria-hidden', line_fn)
        self.assertIn('lastAiText = text;', line_fn)

    def test_v12_chrome_copy_tools_filter_and_clear_reset(self):
        for marker in ('id="clockDate"', 'class="recent-wrap" hidden'):
            self.assertIn(marker, _PAGE)
        for marker in ('.recent-wrap[hidden] { display:none; }', '.tools-filter {',
                       '.filter-chip {', '.filter-chip[aria-pressed="true"]'):
            self.assertIn(marker, CSS)
        for marker in ('function paintTitle', 'function paintPersonaChrome',
                       'meta[name="theme-color"]', 'link[rel="icon"]',
                       'document.title =', 'paintPersonaChrome(hex)',
                       'function copyText', 'navigator.clipboard', "execCommand('copy')",
                       "if (name === '/copy')", "cmd: '/copy'",
                       'function paintTools', 'function setToolFilter', 'toolFilter',
                       'const wrap = recentList.closest',
                       'wrap.hidden = recentCmds.length === 0',
                       'recentCmds = []; renderRecent();',
                       'turns = 0; latencyMs = null; paintSession();',
                       "logEvent('LOG CLEARED')", 'clockDateEl'):
            self.assertIn(marker, JS)

    def test_v13_quiet_logs_console_and_scan(self):
        """V13: the activity stream is hidden at boot and opens only on demand."""
        for marker in ('<div class="log-wrap" aria-hidden="true" hidden>',
                       'id="logRailBtn"', 'id="logRailCount"', 'id="logBtn"',
                       'aria-controls="logDrawer"', 'id="logDrawer"', 'id="logList"',
                       'id="logFilter"', 'data-kind="cmd"', 'data-kind="alert"',
                       'data-kind="sys"', 'id="logCopy"', 'id="logClose"',
                       'id="logCount"', '<kbd>L</kbd>', 'id="logBufferTag"',
                       'class="core-ring"', 'class="mobile-instruments"',
                       'id="mTurns"', 'id="mLatency"', 'id="mUptime"'):
            self.assertIn(marker, _PAGE)
        for marker in ('.log-wrap[hidden] { display:none; }', '.log-trigger {',
                       '.log-trigger[aria-expanded="true"]', '.log-badge[hidden]',
                       '.log-drawer {', '.log-console-list {', '.log-kind {',
                       '.log-console-list li.k-cmd .log-kind', '.log-empty',
                       '.core-ring {', '@keyframes coreRingSpin',
                       'body.motion-paused .core-ring i',
                       'body.motion-paused .log-console-list li',
                       'body.motion-allowed .core-ring i:first-child',
                       'body.focus-mode .core-ring', '.mobile-instruments {',
                       '@media (prefers-reduced-motion: reduce)'):
            self.assertIn(marker, CSS)
        for marker in ('const LOG_CAP = 200;', 'function logRow', 'function paintLogCount',
                       'function paintLogBadge', 'function paintLogHud', 'function renderLogs',
                       'function setLogs', 'function logKindOf', 'logUnread',
                       "cmd: '/logs'", "cmd: '/scan'", "if (name === '/logs')",
                       "if (name === '/scan')", "'SCAN COMPLETE // '",
                       "setLogs(false);", "e.key === 'l' || e.key === 'L'",
                       'function paintSession', 'if (mTurns) mTurns.textContent = label;',
                       'if (mUptime) mUptime.textContent = uptimeText();',
                       'if (logBufferTag) logBufferTag.textContent = logCount'):
            self.assertIn(marker, JS)
        # The rail list keeps its six-line cap and re-stamp dedupe; the console
        # buffers the full stream and is the only place logs are shown.
        self.assertIn('while (sLog.children.length > 6)', JS)
        self.assertIn('topText.textContent === text', JS)
        self.assertIn('logHistory.push(entry)', JS)
        self.assertIn('logList.prepend(logRow(entry))', JS)
        # Hidden at boot, unread badge quiet until a post-boot event arrives.
        self.assertIn('logUnread = 0;\npaintLogBadge();', JS)
        self.assertIn('let logLiveAt = performance.now() + 2500;', JS)
        self.assertIn('performance.now() >= logLiveAt', JS)

    def test_v14_command_palette_and_reminder_done(self):
        """V14: keyboard-first command palette plus in-place reminder completion."""
        for marker in ('id="paletteOverlay"', 'class="palette-overlay"', 'id="palette"',
                       'id="paletteBtn"', 'class="palette-bar"', 'id="paletteInput"',
                       'role="combobox"', 'aria-controls="paletteList"',
                       'id="paletteClose"', 'id="paletteTitle"', 'id="paletteQuery"',
                       'id="paletteList"', 'role="listbox"', 'id="paletteMeta"',
                       'class="palette-foot"', 'id="standbyPalette"', 'data-palette',
                       'id="standbyKey"', 'id="keysMod"'):
            self.assertIn(marker, _PAGE)
        for marker in ('/api/reminders/complete', 'pending_reminders()',
                       'assistant.memory.complete_reminder(rid)'):
            self.assertIn(marker, (ROOT / "src" / "jarvis_ultron" / "hud.py").read_text(encoding="utf-8"))
        for marker in ('.hint-palette {', '.palette-overlay[hidden] { display:none; }',
                       '.palette-overlay {', '.palette-overlay.open ', '.palette::before {',
                       '.palette-bar {', '.palette-bar::after {', '@keyframes paletteVeil',
                       '@keyframes paletteIn', '@keyframes paletteScan', '@keyframes paletteGlyph',
                       '.palette-input {', '.palette-input::placeholder',
                       '.palette-scope h2::before', '.pal-opt {',
                       '.pal-opt[aria-selected="true"]', '.pal-opt.pal-run[aria-selected="true"]',
                       '.pal-kind {', '.pal-title {', '.pal-desc {', '.pal-key {',
                       '.pal-empty {', '.palette-foot {', '.mem-done {',
                       'body.motion-paused .palette-overlay.open',
                       'body.motion-paused .palette-bar::after',
                       '.palette-overlay.open,.palette-overlay.open .palette,.palette-glyph { animation:none !important; }',
                       'body.motion-allowed .palette-overlay.open .palette',
                       'body.motion-allowed .palette-bar::after',
                       'body.motion-allowed .palette-glyph',
                       '.head-tools #exportBtn,.head-tools #focusBtn,.head-tools #keysBtn{display:none}'):
            self.assertIn(marker, CSS)
        for marker in ('const PALETTE_PERSONAS', 'function palScore',
                       'function paintPaletteSelection', 'function renderPalette',
                       'function movePalette', 'function execPaletteItem',
                       'function setPalette', 'if (e.key === \'ArrowDown\') { e.preventDefault(); movePalette(1); return; }',
                       "if (h.dataset.palette !== undefined) { setPalette(true); return; }",
                       "if (!(e.ctrlKey || e.metaKey) || e.altKey || e.repeat) return;",
                       "setPalette(!paletteOverlay.classList.contains('open'));",
                       'setPalette(false);', "cmd: '/palette'", "if (name === '/palette')",
                       "cmd: '/remind'", "const remind = text.match(/^\\/remind\\s+",
                       "outgoing = 'remind me to ' + remind[1] + ' in ' + remind[2] + ' ' + remind[3];",
                       "notice('USAGE - /remind <text> in <N> seconds|minutes|hours'",
                       "done.className = 'mem-done'", "done.dataset.id = String(r.id)",
                       "'/api/reminders/complete'", "logEvent('REMINDER DONE')",
                       "a.closest('.mem-drawer,.keys-overlay') || a.closest('#paletteOverlay')",
                       'const PALETTE_MOD = ', "for (const id of ['keysMod', 'standbyKey'])"):
            self.assertIn(marker, JS)
        # New overlay joins drawer mutual exclusion, and the V12/V13 locks stay.
        self.assertEqual(JS.count('setPalette(false)'), 12)
        self.assertIn("t.closest('.mem-drawer,.keys-overlay')", JS)
        self.assertIn('aria-hidden="true">1</kbd>', _PAGE)
        self.assertNotIn('role="status"', _PAGE.split('id="reminders"')[0].rsplit('<div', 1)[-1])

    def test_v15_health_quadrant_and_quick_chips(self):
        """V15: system health quadrant and quick-action chips."""
        for marker in ('id="health-quadrant"', 'class="health-quadrant"', 'id="hqLink"',
                       'id="hqTools"', 'id="hqVoice"', 'id="hqUptime"', 'id="hqJobs"',
                       'id="hqReminders"', 'class="hq-grid"', 'class="hq-tile"',
                       'class="hq-label"', 'class="hq-value"'):
            self.assertIn(marker, _PAGE)
        for marker in ('id="quick-chips"', 'class="quick-chips"', 'id="chipStatus"',
                       'id="chipScan"', 'id="chipClear"', 'id="chipPersona"',
                       'id="chipMute"', 'id="chipMotion"', 'id="chipCrt"', 'id="chipPalette"',
                       'class="chip-btn"'):
            self.assertIn(marker, _PAGE)
        for marker in ('.health-quadrant {', '.hq-grid {', '.hq-tile {',
                       '.quick-chips {', '.chip-btn {', '@keyframes hqIn', '@keyframes chipsIn',
                       'body.state-friday {', 'body.state-ultron {', 'body.state-jarvis {'):
            self.assertIn(marker, CSS)
        for marker in ('function paintHealthQuadrant', 'function quickAction',
                       'chipStatus', 'chipScan', 'chipClear', 'chipPersona', 'chipMute',
                       'chipMotion', 'chipCrt', 'chipPalette'):
            self.assertIn(marker, JS)

    def test_v15_notification_center_and_macros(self):
        """V15: notification center and saved directives/macros."""
        for marker in ('id="notifyBtn"', 'id="notifyDrawer"', 'id="notifyList"',
                       'id="notifyCount"', 'id="notifyClose"', 'id="notifyClear"',
                       'id="notifyFilter"', 'notify-drawer', 'notify-list',
                       'NOTIFICATION CENTER'):
            self.assertIn(marker, _PAGE)
        for marker in ('.notify-drawer {', '.notify-list {', '.notify-item {',
                       '.notify-dismiss {', '.notify-empty {'):
            self.assertIn(marker, CSS)
        for marker in ('function notify', 'function renderNotifications', 'function setNotify',
                       'function paintNotifyBadge', 'notifyHistory', 'NOTIFY_CAP',
                       '/api/macros', 'macroCache', 'toolCache', 'refreshMacros', 'refreshTools',
                       "cmd: '/macro'", "if (name === '/macro')",
                       "cmd: '/history'", "if (name === '/history')"):
            self.assertIn(marker, JS)
        self.assertIn('/api/session/save', (ROOT / "src" / "jarvis_ultron" / "hud.py").read_text(encoding="utf-8"))
        self.assertIn('/api/session/load', (ROOT / "src" / "jarvis_ultron" / "hud.py").read_text(encoding="utf-8"))
        self.assertIn('save_session', (ROOT / "src" / "jarvis_ultron" / "memory.py").read_text(encoding="utf-8"))
        self.assertIn('load_session', (ROOT / "src" / "jarvis_ultron" / "memory.py").read_text(encoding="utf-8"))
        self.assertIn('add_macro', (ROOT / "src" / "jarvis_ultron" / "memory.py").read_text(encoding="utf-8"))
        self.assertIn('get_macros', (ROOT / "src" / "jarvis_ultron" / "memory.py").read_text(encoding="utf-8"))
        self.assertIn('delete_macro', (ROOT / "src" / "jarvis_ultron" / "memory.py").read_text(encoding="utf-8"))
        self.assertIn('cancel_reminder', (ROOT / "src" / "jarvis_ultron" / "memory.py").read_text(encoding="utf-8"))

    def test_v15_palette_tools_and_confirm(self):
        """V15: palette tool invocation and dangerous-tool confirmation."""
        for marker in ('.pal-opt.pal-tool', '.pal-opt.pal-tool.risk-dangerous',
                       '.modal-overlay', '.modal {', '.modal-btn {',
                       '.modal-btn-danger {', '.modal-close'):
            self.assertIn(marker, CSS)
        for marker in ('showToolConfirm', 'hideToolConfirm', 'pendingTool',
                       "type: 'tool'", 'pal-opt', 'tool-confirm-risk'):
            self.assertIn(marker, JS)

    def test_v15_crt_and_vu_meter(self):
        """V15: CRT toggle and VU meter visualization."""
        for marker in ('id="chipCrt"', 'id="vuMeter"', 'class="waveform"'):
            self.assertIn(marker, _PAGE)
        for marker in ('body.crt {', 'body.crt .scanline', '@keyframes crtFlicker',
                       '#vuMeter {', '.loading-overlay {', '.loading-spinner {',
                       '@keyframes loadingSpin', '@keyframes loadingVeil'):
            self.assertIn(marker, CSS)
        for marker in ('loadingOverlay', "classList.toggle('crt'", 'chipCrt',
                       "name === 'crt'", 'getElementById(\'vuMeter\')'):
            self.assertIn(marker, JS)

    def test_v15_reminder_cancel_and_history(self):
        """V15: reminder cancel and history search."""
        for marker in ('mem-cancel', 'DELETE', '/api/reminders/',
                       'REMINDER CANCELED'):
            self.assertIn(marker, JS)
        for marker in ('cancel_reminder', 'DELETE FROM reminders'):
            self.assertIn(marker, (ROOT / "src" / "jarvis_ultron" / "memory.py").read_text(encoding="utf-8"))
        for marker in ("cmd: '/history'", "if (name === '/history')", '/api/transcript'):
            self.assertIn(marker, JS)

    def test_v16_sound_and_polish(self):
        """V16: procedural sound, glassmorphism, persona ambience, auto-save."""
        for marker in ('ensureAudio', 'playClick', 'playToggle', 'playPaletteOpen',
                       'playPaletteClose', 'playNotify', 'playError', 'playSuccess',
                       'soundEnabled', 'soundCtx', 'soundGain', 'tone('):
            self.assertIn(marker, JS)
        for marker in ('.mem-drawer::before', '.keys-overlay::before',
                       '.notify-drawer::before', '.modal::before',
                       '.loading-overlay::before',
                       '.mem-drawer::after', '.keys-overlay::after',
                       '.notify-drawer::after', '.modal::after',
                       '.loading-overlay::after',
                       'body.state-jarvis::before', 'body.state-friday::before',
                       'body.state-ultron::before'):
            self.assertIn(marker, CSS)
        self.assertIn('set_keybind', (ROOT / "src" / "jarvis_ultron" / "memory.py").read_text(encoding="utf-8"))
        self.assertIn('get_keybinds', (ROOT / "src" / "jarvis_ultron" / "memory.py").read_text(encoding="utf-8"))
        self.assertIn('update_reminder', (ROOT / "src" / "jarvis_ultron" / "memory.py").read_text(encoding="utf-8"))
        self.assertIn('/api/sessions', (ROOT / "src" / "jarvis_ultron" / "hud.py").read_text(encoding="utf-8"))
        self.assertIn('autoSaveSession', JS)
        self.assertIn('setInterval(autoSaveSession', JS)
        self.assertIn('macro-chips', _PAGE)
        self.assertIn('keybind-list', _PAGE)
        self.assertIn('renderMacroChips', JS)
        self.assertIn('loadKeybinds', JS)
        self.assertIn('enterBindMode', JS)

    def test_v17_ai_brain_plugins_mobile_ops(self):
        """V17: AI model switching, plugins, mobile PWA, observability."""
        for marker in ('list_models', 'switch_model', 'set_embed_provider',
                       'get_pending', 'approve_pending', 'deny_pending',
                       'export_audit', 'list_plugins', 'toggle_plugin',
                       'custom_command', 'configure_webhook', 'get_jobs',
                       'delete_job', 'add_audit_entry', 'get_audit_log',
                       '/api/models', '/api/models/switch', '/api/embed/set',
                       '/api/pending/approve', '/api/pending/deny',
                       '/api/plugins', '/api/commands/custom', '/api/webhooks',
                       '/api/jobs', '/api/audit/export'):
            self.assertIn(marker, JS)
        self.assertIn('list_plugins', (ROOT / "src" / "jarvis_ultron" / "app.py").read_text(encoding="utf-8"))
        self.assertIn('toggle_plugin', (ROOT / "src" / "jarvis_ultron" / "app.py").read_text(encoding="utf-8"))
        self.assertIn('custom_command', (ROOT / "src" / "jarvis_ultron" / "app.py").read_text(encoding="utf-8"))
        self.assertIn('configure_webhook', (ROOT / "src" / "jarvis_ultron" / "app.py").read_text(encoding="utf-8"))
        self.assertIn('get_jobs', (ROOT / "src" / "jarvis_ultron" / "memory.py").read_text(encoding="utf-8"))
        self.assertIn('delete_job', (ROOT / "src" / "jarvis_ultron" / "memory.py").read_text(encoding="utf-8"))
        self.assertIn('add_audit_entry', (ROOT / "src" / "jarvis_ultron" / "memory.py").read_text(encoding="utf-8"))
        self.assertIn('get_audit_log', (ROOT / "src" / "jarvis_ultron" / "memory.py").read_text(encoding="utf-8"))
        for marker in ('manifest.json', 'sw.js', 'queueCommand', 'sendChat =',
                       'pal-opt.pal-model', 'pal-opt.pal-plugin',
                       'pal-opt.pal-webhook', 'pal-opt.pal-job',
                       'haptic(', 'navigator.vibrate', 'serviceWorker',
                       'QUEUE_COMMAND', 'OFFLINE QUEUE FLUSHED'):
            self.assertIn(marker, JS)
        self.assertIn('manifest.json', _PAGE)
        self.assertIn('sw.js', _PAGE)

    def test_repetition_removed(self):
        self.assertNotIn('id="modeChip"', _PAGE)
        self.assertNotIn('id="deckMode"', _PAGE)
        self.assertNotIn('modeChip.textContent', JS)
        self.assertNotIn('deckMode.textContent', JS)


if __name__ == "__main__":
    unittest.main()
