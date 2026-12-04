# Keyboard-Only & Accessibility Walkthrough Checklist

Verify every flow using **Tab**, **Shift+Tab**, **Enter**, **Space**, **Escape**, and **Arrow** keys only:

1. **Top Bar & Global Command Palette (`Cmd/Ctrl + K`)**
   - `Tab` hits `Skip to mission stage` -> jumps straight to `#main-content`.
   - Press `Cmd+K` (macOS) or `Ctrl+K` (Windows/Linux): focus moves automatically into `#cmd-palette-input`.
   - Paste a Job UUID and press `Enter` -> navigates to `/jobs/:jobId`. Press `Escape` -> closes palette.
   - Theme toggle updates `aria-pressed` cleanly.
2. **Hero Composer (`#composer-prompt`)**
   - Season chip (`SEASON 2024`), GP chip (`GP Abu Dhabi`), and `PIT-WALL GATE` toggle are keyboard-operable (`Enter`/`Space`).
   - `Cmd/Ctrl + Enter` dispatches the research prompt.
3. **Pit Wall Decision Interrupt (`PitWallApprovalGate.vue`)**
   - On entering `waiting_for_approval`, focus moves directly to `#pitwall-decision-heading` (`tabindex="-1"`).
   - `Approve & Retrieve`, `Edit Scope`, and `Reject` are reachable via `Tab` and triggered via `Enter`/`Space`.
4. **Answer Dossier & Virtualized Inspector**
   - Inline source citation chips (`openf1:/pit`) filter and open the Inspector `Sources` tab (and open the mobile Bottom Sheet on `< 1024px`).
   - Virtualized evidence list (`tabindex="0"`, `role="region"`) scrolls via `ArrowUp`/`ArrowDown`/`PageDown`.
5. **Thread Rail & Timing Tower**
   - On `< 1024px`, `Threads` toggle opens the slide-over Thread Rail; `×` closes it.
   - Status filter `<select>` and `Previous`/`Next` pagination buttons are keyboard-operable.
