# GitHub design / UI-UX plugins, tools & libraries — research (DRAFT)
_Generated 2026-12-17 | Star counts verified live with `gh api` | 3 parallel research agents pending_

## Our own HUD audit (actionable, already applied)
- WCAG contrast vs `#04070e`: JARVIS `#38bdf8` 9.41:1, FRIDAY `#34d399` 10.48:1, ULTRON `#fb7185` 7.49:1, body text 16.35:1 — all AA. Hint text was `#5f718d` at 4.06:1 (below AA) → raised to `#8497b4`.
- From ui-ux-pro-max guidelines: added `:focus-visible` rings, `prefers-reduced-motion` static orb, press feedback on Send, and a `working…` pending bubble during async chat. JS verified with `node --check`; 76 tests pass.

## Verified GitHub star counts (live, 2026-12-17)
| Repo | Stars | Forks | Last push | License |
|---|---:|---:|---|---|
| [sindresorhus/awesome](https://github.com/sindresorhus/awesome) | 554,032 | 39,122 | 2026-09-02 | CC0-1.0 |
| [shadcn-ui/ui](https://github.com/shadcn-ui/ui) | 130,857 | 11,097 | 2026-12-16 | MIT |
| [mrdoob/three.js](https://github.com/mrdoob/three.js) | 121,464 | 37,332 | 2026-12-17 | MIT |
| [mui/material-ui](https://github.com/mui/material-ui) | 99,499 | 32,433 | 2026-12-17 | MIT |
| [tailwindlabs/tailwindcss](https://github.com/tailwindlabs/tailwindcss) | 99,213 | 5,816 | 2026-12-09 | MIT |
| [storybookjs/storybook](https://github.com/storybookjs/storybook) | 91,979 | 10,559 | 2026-12-17 | MIT |
| [dequelabs/axe-core](https://github.com/dequelabs/axe-core) | 8,035 | 1,035 | 2026-12-16 | MPL-2.0 |
| [GoogleChrome/lighthouse](https://github.com/GoogleChrome/lighthouse) | 31,386 | 9,824 | 2026-12-17 | Apache-2.0 |
| [motiondivision/motion](https://github.com/motiondivision/motion) | 36,827 | 1,756 | 2026-12-15 | MIT |
| [pmndrs/react-three-fiber](https://github.com/pmndrs/react-three-fiber) | 34,466 | 2,203 | 2026-12-08 | MIT |
| [greensock/GSAP](https://github.com/greensock/GSAP) | 32,433 | 2,609 | 2026-11-04 | none (standard "no charge" license) |
| [airbnb/lottie-web](https://github.com/airbnb/lottie-web) | 33,103 | 3,045 | 2025-09-01 | MIT |
| [lucide-icons/lucide](https://github.com/lucide-icons/lucide) | 26,576 | 1,801 | 2026-12-17 | NOASSERTION (ISC) |
| [tabler/tabler-icons](https://github.com/tabler/tabler-icons) | 23,054 | 1,304 | 2026-12-14 | MIT |
| [microsoft/fluentui](https://github.com/microsoft/fluentui) | 20,473 | 2,984 | 2026-12-17 | NOASSERTION (MIT) |
| [radix-ui/primitives](https://github.com/radix-ui/primitives) | 19,825 | 1,381 | 2026-12-16 | MIT |
| [saadeghi/daisyui](https://github.com/saadeghi/daisyui) | 43,212 | 1,752 | 2026-12-10 | MIT |
| [pmndrs/drei](https://github.com/pmndrs/drei) | 10,288 | 914 | 2026-12-08 | MIT |
| [chakra-ui/ark](https://github.com/chakra-ui/ark) | 5,516 | 232 | 2026-12-17 | MIT |
| [pa11y/pa11y](https://github.com/pa11y/pa11y) | 4,615 | 319 | 2026-12-10 | LGPL-3.0 |
| [vercel/geist-font](https://github.com/vercel/geist-font) | 3,840 | 128 | 2026-12-10 | OFL-1.1 |
| [figma/plugin-samples](https://github.com/figma/plugin-samples) | 1,874 | 355 | 2026-03-23 | MIT |

Notes: `chakra-ui/chakra-ui` read failed on a cp1252 decode; re-check later. Several guessed repo names 404 (playwright-python is under `microsoft/`, style-dictionary under `amzn/`); agents will resolve these.

## Lane A — Design systems & component libraries (complete)

Ranked by suitability for our one-screen, stdlib `http.server` HUD (stars verified 2026-12-17):

| Repo | ★ | Fit verdict |
|---|---:|---|
| [tailwindlabs/tailwindcss](https://github.com/tailwindlabs/tailwindcss) | 99,213 | **Best fit.** Compiles to static CSS, zero JS runtime, drops into plain HTML/CSS/JS. |
| [saadeghi/daisyUI](https://github.com/saadeghi/daisyui) | 43,212 | **Strong.** Tailwind component classes + themes, CSS-only; panels/buttons/badges with no React. |
| [style-dictionary/style-dictionary](https://github.com/style-dictionary/style-dictionary) | 4,946 | **Strong build-time token pipeline** (formerly `amzn/style-dictionary`): tokens → CSS custom properties, JS/iOS/Android. No runtime/SSR cost. |
| [shadcn-ui/ui](https://github.com/shadcn-ui/ui) | 130,857 | Conditional: copy-paste source you own (Radix + Tailwind), superb docs, but requires React toolchain. |
| [radix-ui/primitives](https://github.com/radix-ui/primitives) | 19,825 | Only with React: unstyled, accessible primitives; tree-shakeable, SSR-safe. |
| [mui/base-ui](https://github.com/mui/base-ui) | 11,666 | Only with React: headless accessible components, very actively pushed. |
| [chakra-ui/ark](https://github.com/chakra-ui/ark) | 5,516 | Only if multi-framework matters (React/Vue/Solid/Svelte/Angular). |
| [chakra-ui/park-ui](https://github.com/chakra-ui/park-ui) | 2,393 | shadcn-style registry for non-React; more moving parts than needed. |
| [storybookjs/storybook](https://github.com/storybookjs/storybook) | 91,979 | Dev tooling only — skip unless building a component library. |
| [heroui-inc/heroui](https://github.com/heroui-inc/heroui) | 31,449 | Avoid: Next.js-oriented, full React runtime/theming. |
| [chakra-ui/chakra-ui](https://github.com/chakra-ui/chakra-ui) | 40,806 | Avoid: full React runtime, heavier than one-screen HUD. |
| [mui/material-ui](https://github.com/mui/material-ui) | 99,499 | Avoid: heavy, opinionated Material look. |
| [tokens-studio/figma-plugin](https://github.com/tokens-studio/figma-plugin) | 1,639 | Skip unless you use Figma (GitHub-synced tokens). |
| [storybookjs/design-system](https://github.com/storybookjs/design-system) | 2,014 | Reference only; stale (2025-05-30). |

Also surfaced: `figma/code-connect` 1,625 · `design-tokens/community-group` 2,207 · `chakra-ui/park-ui` 2,393. Specify remains unresolved (no canonical active repo found).

**Bottom line:** stay vanilla — Tailwind compiled CSS + daisyUI classes, with palette/spacing generated into CSS variables by Style Dictionary. Zero JS runtime, zero SSR concerns, static files only. If a frontend is adopted later: shadcn/ui + Radix/Base UI (or Ark for non-React); avoid MUI/Chakra/HeroUI here.

**Caveats:** Agent's `agent-reach` CLI was unavailable in its sandbox (an unrelated npm package shadows it); main session has the real CLI. Built-in `websearch` was HTTP 402, so no web roundups were used. `Specify` website did not resolve; excluded.

## Lane C — UI/UX tooling, Figma bridges, a11y & visual regression (complete)

**Curated lists:** [alexpate/awesome-design-systems](https://github.com/alexpate/awesome-design-systems) 26,578★ (2026-11-13) — the one to bookmark; [design-tokens/community-group](https://github.com/design-tokens/community-group) 2,207★ — official DTCG token spec; [klaufel/awesome-design-systems](https://github.com/klaufel/awesome-design-systems) 918★ second tier. `Awesome-Design-Tokens` (1,298★) is stale — README points elsewhere. No dominant high-star generic "awesome UI/UX" list exists.

**Figma/token bridges:** [tokens-studio/figma-plugin](https://github.com/tokens-studio/figma-plugin) 1,639★ (Git-synced JSON tokens), [lukasoppermann/design-tokens](https://github.com/lukasoppermann/design-tokens) 1,132★ (exports Style Dictionary JSON — cleanest code bridge), [tokens-bruecke/figma-plugin](https://github.com/tokens-bruecke/figma-plugin) 110★, [storybookjs/addon-designs](https://github.com/storybookjs/addon-designs) 957★. Specify is a SaaS with no canonical OSS repo — excluded. `storybookjs/connect-figma`/`storybookjs/figma` 404.

**Accessibility:** [axe-core](https://github.com/dequelabs/axe-core) 8,035★ — WCAG 2.0/2.1/2.2 A/AA/AAA, ~57% of issues found automatically, "incomplete" needs manual review; @axe-core/playwright comes from [axe-core-npm](https://github.com/dequelabs/axe-core-npm) 744★. `axe-cli` 442★ is deprecated. [pa11y](https://github.com/pa11y/pa11y) 4,615★ / pa11y-ci 650★. [Lighthouse](https://github.com/GoogleChrome/lighthouse) 31,386★ / lighthouse-ci 7,191★. [eslint-plugin-jsx-a11y](https://github.com/jsx-eslint/eslint-plugin-jsx-a11y) 3,631★ (owner `jsx-eslint`).

**Visual regression:** [Playwright](https://github.com/microsoft/playwright) 102,735★ — `toHaveScreenshot()` replaces a separate VRT tool. [Storybook](https://github.com/storybookjs/storybook) 91,979★ (dev workshop, not runtime). BackstopJS 7,209★ (`garris`, not `backstopjs`), [Loki](https://github.com/oblador/loki) 1,914★, reg-suit 1,314★. ⚠️ Lost Pixel (1,681★) is **sunsetting** ("joining Figma") — don't adopt. Percy CLI deprecated.

**Minimal set for our one-screen self-hosted HUD:** axe-core (dev tag/extension) + Playwright `toHaveScreenshot()` & `@axe-core/playwright` in one run + occasional Lighthouse. Skip Storybook/Chromatic/Loki/BackstopJS/Specify/Figmagic for now.

**Caveats:** GitHub search hit HTTP 403 rate limit once; websearch HTTP 402; Exa RATE_LIMITED; several guessed repos 404'd (correct owners noted). `agent-reach` wasn't on subagent PATH but exists at `C:\Users\HP\AppData\Roaming\uv\tools\agent-reach\Scripts\agent-reach.exe` (subagent found this too).

## Applied Lane C recommendation — real axe-core scan
Installed `axe-core` via npm in a temp dir and injected it into the live HUD (`http://127.0.0.1:8769/`) with Playwright, running WCAG 2.0/2.1/2.2 A/AA tags:
`passes: 13 · violations: 0 · incomplete: [color-contrast]`.
The incomplete color-contrast is the expected manual-review case (canvas orb + translucent panels); manual math in `docs/DESIGN-TOKENS.md` shows all text pairs ≥4.5:1.

## Lane B — Visual / animation / 3D orb libraries (complete)
All counts verified 2026-12-17; bundle sizes from Bundlephobia (`gz` compressed).

| Repo | ★ | Bundle | Fit for our 300px orb | URL |
|---|---:|---|---|---|
| [mrdoob/three.js](https://github.com/mrdoob/three.js) | 121,464 | 186 KB gz | Best raw control: GLSL Fresnel glow, custom rings, 60fps; heavier than needed but definitive | https://github.com/mrdoob/three.js |
| [pmndrs/react-three-fiber](https://github.com/pmndrs/react-three-fiber) | 34,466 | 58 KB gz | Declarative orb, `useFrame` FFT rings; only with React | https://github.com/pmndrs/react-three-fiber |
| [pmndrs/drei](https://github.com/pmndrs/drei) | 10,288 | 521 KB gz full (tree-shakeable) | Bloom + shader helpers for R3F; import selectively | https://github.com/pmndrs/drei |
| [greensock/GSAP](https://github.com/greensock/GSAP) | 32,433 | 27 KB gz | Best state-transition engine (listen→think→speak); framework-agnostic, zero deps | https://github.com/greensock/GSAP |
| [motiondivision/motion](https://github.com/motiondivision/motion) | 36,827 | 72 KB gz | HUD chrome fades/presence; React/JS/Vue | https://github.com/motiondivision/motion |
| [katspaugh/wavesurfer.js](https://github.com/katspaugh/wavesurfer.js) | 10,499 | 15 KB gz | FFT source optional; **native Web Audio `AnalyserNode` = 0 KB and sufficient** | https://github.com/katspaugh/wavesurfer.js |
| [foobar404/wave.js](https://github.com/foobar404/wave.js) | 739 | 5 KB gz | Best canvas-2D fallback: ready circular audio bands, no WebGL | https://github.com/foobar404/wave.js |
| [tsparticles/tsparticles](https://github.com/tsparticles/tsparticles) | 9,177 | 15 KB gz engine | Energy motes around orb | https://github.com/tsparticles/tsparticles |
| [juliangarnier/anime](https://github.com/juliangarnier/anime) | 76,006 | 46 KB gz | DOM/CSS state colors, not shaders | https://github.com/juliangarnier/anime |
| [pixijs/pixijs](https://github.com/pixijs/pixijs) | 49,151 | 282 KB gz | 2D only, heavier than raw canvas for one orb — skip | https://github.com/pixijs/pixijs |
| [Tonejs/Tone.js](https://github.com/Tonejs/Tone.js) | 15,076 | 77 KB gz | Synthesis, not analysis — skip | https://github.com/Tonejs/Tone.js |
| [airbnb/lottie-web](https://github.com/airbnb/lottie-web) | 33,103 | 77 KB gz | Fixed loops, poor audio reactivity/recoloring — skip | https://github.com/airbnb/lottie-web |
| [google-ai-edge/mediapipe](https://github.com/google-ai-edge/mediapipe) | 38,203 | multi-MB WASM | Gesture control only; optional | https://github.com/google-ai-edge/mediapipe |

**Reference HUDs to study/fork:** [codeWithNitish01/OpenUltron](https://github.com/codeWithNitish01/OpenUltron) 1,073★ (live neural orb with wake/listen/think/speak states — closest to ours, Apache-2.0); [SAGAR-TAMANG/friday-tony-stark-demo](https://github.com/SAGAR-TAMANG/friday-tony-stark-demo) 1,631★; [TheStack-ai/jarvis-orb](https://github.com/TheStack-ai/jarvis-orb) 28★; [joehehe0426/jarvis-orb](https://github.com/joehehe0426/jarvis-orb) 2★ (Fresnel shells, pulse rings, 400 particles, MediaPipe — exact effects); [Dominic-Shirazi/silicon-soul](https://github.com/Dominic-Shirazi/silicon-soul) 0★ (single HTML file, Three.js, transparent bg, speak/think/alert states — best lightweight pattern). No browser orb in Home Assistant voice — hardware satellites only.

**Minimal stack for us:** keep the current canvas-2D orb. Add native `AnalyserNode` RMS to drive ring amplitude (0 KB), optionally GSAP (27 KB gz) for state color/ring transitions. If we want WebGL later: vanilla `three.js` single file (186 KB gz) or `wave.js` (5 KB gz) if staying canvas. Skip Lottie/Pixi/Tone/MediaPipe for now.

**Caveats:** 4 `gh search` queries hit HTTP 403 rate limit (recovered by retry); Exa web search rate-limited (~59 min); `websearch` HTTP 402; agent-reach not on subagent PATH (`C:\Users\HP\.local\bin\agent-reach.exe` works).

---

## Final recommendation
Keep the project dependency-light: our vanilla HTML/CSS/canvas HUD is the right architecture. Adopt, in order:
1. **Tokens**: Style Dictionary → CSS variables; palette documented in `docs/DESIGN-TOKENS.md`. (Lane A)
2. **Stateful audio-reactive orb**: native Web Audio `AnalyserNode` → ring amplitude; GSAP only if declarative easing needed. (Lane B)
3. **Validation**: axe-core (already run: 0 violations) + Playwright `toHaveScreenshot()` baselines; Lighthouse occasionally. (Lane C)
4. **If a frontend is ever added**: shadcn/ui + Radix/Base UI; React Three Fiber + drei for the orb. Avoid MUI/Chakra/HeroUI/Lottie/Pixi/Specify.

Bookmarks: `alexpate/awesome-design-systems`, `design-tokens/community-group`, `codeWithNitish01/OpenUltron`, `Dominic-Shirazi/silicon-soul`.

_All star counts verified live 2026-12-17 via `gh api`. Web roundups via built-in websearch were unavailable (HTTP 402); Exa/agent-reach web search was rate-limited (retry ~59 min) — the only missing data point (tutorial roundup). GitHub search/MCP/`gh` were the evidence sources._

**Post-scan correction:** `agent-reach` is installed (npm global at `C:\Users\HP\AppData\Roaming\npm\node_modules\agent-reach`) with launchers `C:\Users\HP\.local\bin\agent-reach.exe` and `C:\Users\HP\bin\agent-reach.cmd` — it was only missing from subagent PATH. GitHub API rate limits were fully reset at final scan (`core 5000/5000`, `search 30/30`); earlier 403s were transient burst limiting.

## Web roundups — retried after plugin fix (2026-12-17)

**Plugin fix:** after the server restart, `C:\Users\HP\bin\agent-reach.cmd` pointed at a deleted venv (`C:\Users\HP\.agent-reach-venv\Scripts\agent-reach.exe`). Repointed it to the working `C:\Users\HP\.local\bin\agent-reach.exe`; `agent-reach check web --text` now passes all 3 checks (Exa search, Jina read, Exa read). `agent-reach web search` works again — the earlier Exa RATE_LIMITED was temporary.

- **"best open source design system GitHub 2026"** → [ShadcnDeck roundup](https://www.shadcndeck.com/blog/open-source-design-systems) (Sep 2026, 13 min), [Joinery UI ranking](https://joineryui.com/design-systems/best) (names IBM Carbon, Atlassian, GitHub Primer as leaders for React), [Duply roundup](https://duply.ai/blog/open-source-design-systems), [Design Systems Gallery](https://awesomedesignsystems.dev/open-source) (live stars/last push per repo), [Notion Tech 18 picks](https://notiontech.com.au/best-open-source-design-tools-design-systems-github-2026/). Conclusion matches our GitHub findings: for a small HUD, Tailwind/daisyUI/Style Dictionary; full systems (Carbon/Material/Primer/Spectrum/Cloudscape) are for larger apps.
- **"best Figma plugins design tokens GitHub open source"** → [Tokens Studio](https://github.com/tokens-studio/figma-plugin) ~1,635★ (369K users per [figmaplugins.co](https://figmaplugins.co/best-figma-plugins/variables-and-tokens/)), [lukasoppermann/design-tokens](https://github.com/lukasoppermann/design-tokens), [tokens-bruecke/figma-plugin](https://github.com/tokens-bruecke/figma-plugin) ~109★, [Figma community-resources plugin list](https://github.com/figma/community-resources/blob/main/plugins/README.md), [kevinwuhoo/figma-plugins-open-source](https://github.com/kevinwuhoo/figma-plugins-open-source). Tokens Studio remains the dominant bridge; Specify still has no OSS repo.
- **"Three.js audio reactive orb tutorial GitHub"** → [Codrops: Coding a 3D Audio Visualizer with Three.js, GSAP & Web Audio API](https://tympanus.net/codrops/2025/06/18/coding-a-3d-audio-visualizer-with-three-js-gsap-web-audio-api/) — opened in browser and verified: glowing orange-to-white spiky icosahedron orb; `AnalyserNode` (`fftSize=2048`, `getByteFrequencyData`) → average `audioLevel` → GLSL vertex distortion (Simplex noise) + Fresnel edge glow; GSAP for draggable/inertia HUD panels. Also [Codrops audio-reactive shaders](https://tympanus.net/codrops/2023/02/07/audio-reactive-shaders-with-three-js-and-shader-park/), [kuhung/audiovisualizer](https://github.com/kuhung/audiovisualizer), [jackgill89/audio-orb](https://github.com/jackgill89/audio-orb), [PANK4SS/voice-orb](https://github.com/PANK4SS/voice-orb). This confirms the minimal recipe: native `AnalyserNode` for amplitude, Three.js only if WebGL is wanted, GSAP for transitions.

**Caveat:** Exa's embedded star counts are slightly stale (e.g. shadcn 130,737 vs our live `gh api` 130,857); all star figures in the tables above come from `gh api`, not web snippets.
