# ApexMind Design System Rationale (F1 Primary References)

## 1. Primary References Used
- **FIA / F1 Live Timing Tower**: High-density dark carbon backdrop (`#0B0D12`), elevated timing rows (`#141821`), hairline 1px dividers (`#262C3B`), uppercase condensed/geometric labels, and strict `font-variant-numeric: tabular-nums` so lap times, progress percentages, and timestamps never jitter when updating.
- **Pirelli Official Tyre Compound Coding**:
  - `SOFT`: `#E10600` (Red) + `[S]` badge
  - `MEDIUM`: `#FFD100` (Yellow) + `[M]` badge
  - `HARD`: `#F4F5F7` (White) + `[H]` badge
  - `INTERMEDIATE`: `#43B02A` (Green) + `[I]` badge
  - `WET`: `#0082FA` (Blue) + `[W]` badge
- **FIA Race Control Flag Conventions**:
  - `GREEN / COMPLETED / CONNECTED`: `#00D26A`
  - `YELLOW / WAITING_FOR_APPROVAL / STALE`: `#FFD100`
  - `SAFETY CAR / RUNNING`: `#FF8700`
  - `RED / FAILED / CANCELLED / DISCONNECTED`: `#E10600`
  - `QUEUED / NEUTRAL`: `#94A3B8`
- **Constructor Livery Accents (non-trademarked colour tokens only)**:
  - McLaren Papaya (`#FF8000`), Ferrari Scarlet (`#E8002D`), Mercedes Petronas Teal (`#27F4D2`), Red Bull Cobalt (`#3671C6`), Aston Martin British Racing Green (`#229971`). No official F1, FIA, team, or sponsor logos are used.

## 2. Accessibility & Redundancy Rules
- **Colour is never the sole carrier of meaning**: Every job status, tyre compound, and verification status pairs colour with an explicit uppercase text label (`QUEUED`, `RUNNING`, `APPROVAL`, `COMPLETED`, `FAILED`) and a distinct geometric glyph (`●`, `▲`, `■`, `◆`, `✓`, `✕`).
- **Dark-first with tested Light Theme**: Dark (`[data-theme="dark"]`) is default for low-glare pit-wall readability; `[data-theme="light"]` adjusts surface/text tokens to maintain `>= 4.5:1` contrast.
- **Responsive from 360px up**: Mobile stacks timing cards vertically; desktop (`>= 960px`) uses an asymmetric pit-wall split layout with sticky navigation header.

## 3. Motion Budget
- **State & hover transitions**: `120ms` (`--motion-fast`), `cubic-bezier(0.2, 0, 0, 1)`.
- **Panel / status swap transitions**: `200ms` (`--motion-base`).
- **Live telemetry pulse**: Single subtle opacity pulse (`1.8s`, `0.55 <-> 1.0`) restricted strictly to active `running` / `live` indicators.
- **`prefers-reduced-motion: reduce`**: Zeroes all durations (`0ms`) and disables keyframe animations.
