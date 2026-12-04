# ApexMind — Experience Design Brief

## 1. Product Reality & Core User Journeys
ApexMind is an **AI research agent console for Formula 1 questions**. Every interaction revolves around a job lifecycle inside a conversation thread:
1. **Ask**: Enter a natural-language question in an expansive command composer with inline **Season** (`2023–2026`) and **Grand Prix** chips, optionally continuing the active conversation thread.
2. **Watch**: Track live progression across six agent sectors (`QUEUED → PLANNING → APPROVAL → RETRIEVING → SYNTHESISING → DONE`) with real-time elapsed timers.
3. **Decide (Pit Wall Gate)**: When a broad external OpenF1 retrieval pauses for approval, focus shifts to a full-attention **Pit Wall Decision** interrupt showing the planned MCP tools, waiting timer, and **Approve / Edit Scope / Reject** actions.
4. **Trust & Read**: Inspect a structured race debrief with inline citation chips, Pirelli tyre-compound stint badges, decisive race-control timeline, and an expandable/virtualized source inspector.
5. **Follow Up**: Switch or continue threads from the left Thread Rail with rolling conversation summaries and paginated history.

---

## 2. Information Architecture & 3-Zone Layout
- **Global Command Bar (`Cmd/Ctrl + K`)**: Opens a keyboard-first Command Palette for *New Research Question*, *Jump to Job UUID*, *Open Thread ID*, and *Toggle Theme*—removing raw UUID/thread-ID input boxes from the primary UI.
- **Left — Thread Rail (`268px` desktop, slide-over drawer on mobile)**: Active thread summary, status filter, pagination, and a timing-tower job list with elapsed/delta times.
- **Center — Mission Stage**:
  1. **Hero Composer**: Borderless prompt surface with inline interactive Season, GP, and Approval Gate chips (`Cmd/Ctrl + Enter` to dispatch).
  2. **Hero Stage Strip**: Horizontal 6-sector timeline (`transform`/`opacity` animated trace lines + live pulse + ticking elapsed counter).
  3. **Hero Pit Wall Decision**: Full-attention interrupt banner with keyboard focus management, planned MCP tools list, elapsed wait timer, and `Approve` / `Edit Scope` / `Reject` actions.
  4. **Hero Answer Dossier**: Structured sections with clickable citation chips (`[openf1:/pit]`, `[openf1:/stints]`) that highlight matching evidence in the Inspector.
- **Right — Telemetry & Source Inspector (`350px` desktop, bottom sheet on mobile)**: Tabbed inspector (`Evidence`, `Telemetry`, `Raw JSON / MD`) with adaptive polling transport status (`POLLING 2.5s` / `STANDBY` / `RECONNECTING` / `OFFLINE`).

*Contract note*: The backend's `POST /api/v1/research/{job_id}/resume` currently accepts `{ approved, comment, run_sync }`. **Edit Scope** lets the user attach scope constraints to `comment` on resume or dispatch a narrowed follow-up via `POST /api/v1/research` without inventing unsupported API fields.

---

## 3. Visual Directions Considered
- **Direction A — Telemetry Broadcast HUD (Chosen)**: Deep carbon-black canvas (`#080A0F`), translucent obsidian layers (`rgba(15, 19, 28, 0.82)`), razor-thin `1px` borders, one disciplined live accent (`#00F0B5`) paired with real FIA sector semantics (green sector, purple fastest/verified, yellow caution/approval, red flag). Self-hosted `Space Grotesk` + `JetBrains Mono`. Chosen for high-density legibility, authentic pit-wall telemetry hierarchy, and clear separation between live state, caution interrupts, and verified facts.
- **Direction B — Daylight Pit-Wall CAD**: High-key technical paper surfaces (`#F3F5F9`) with blueprint gridlines and slate rules. Retained as the tested `[data-theme="light"]` alternate theme.
