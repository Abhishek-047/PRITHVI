# Design System (`apps/web`)

## Command-Centre Layout (`100vw x 100vh`)
- **Full-Viewport Map Canvas**: MapLibre GL JS (OpenFreeMap style, no API key) with glass/solid floating panels on an 8px spacing grid.
- **Top Bar**: PRITHVI SVG logo, region search, live Source Health pill, provenance legend, `EN / हिं / தமிழ்` language switch, IST clock, and Guided Tour trigger.
- **Left Rail**: Grouped Layers with visibility toggles, opacity sliders, legend, and provenance badges.
- **Right Inspector**: Tabs for Impact (`en-IN` lakh/crore formatting), Validation, SafePath (`112` emergency number), Fog Mode, Methods & Limits, and Briefing.
- **Bottom Timeline Dock**: `0 / 3 / 6 / 12 h` + hourly ticks, play/pause, keyboard `←` / `→` / `Space`.

## Tokens & Accessibility (`apps/web/src/styles/tokens.css`, `layout.css`)
- **WCAG AA** contrast across all text and interactive controls.
- **Colour-Blind-Safe Severity Palette**:
  - Low / Safe: `#10B981`
  - Moderate: `#F59E0B`
  - High / Critical: `#EF4444`
  - Flood / Water: `#06B6D4`
- **Reduced Motion**: Respects `prefers-reduced-motion: reduce`.
- **Typography**: Inter (UI), JetBrains Mono (coordinates, telemetry, risk scores).
