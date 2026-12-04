# Keyboard-Only & Accessibility Walkthrough Checklist

Verify every screen using **Tab**, **Shift+Tab**, **Enter**, **Space**, and **Arrow** keys only (no mouse):

1. **Skip Link & Global Header**
   - Press `Tab` on initial load: `Skip to main content` link becomes visible and jumps focus to `#main-content`.
   - `Tab` reaches `Race Control` link and the Theme toggle (`aria-pressed` updates between `"true"` / `"false"`).
2. **Dispatch Screen (`/`)**
   - `Tab` cycles cleanly through `Research Question`, `Season`, `Grand Prix`, `Conversation Thread ID`, `Require pit-wall approval` checkbox, `Dispatch to Queue` submit button, and the Lookup forms.
   - Submitting `< 3` chars triggers `role="alert"` error message without trapping focus.
3. **Job Telemetry & Approval Gate (`/jobs/:jobId`)**
   - Breadcrumb links (`← Race Control`, `Thread History`) are focusable with visible `:focus-visible` ring.
   - When `waiting_for_approval`, `Reviewer Note`, `Approve & Resume`, and `Reject Pass` buttons are reachable and operable via `Enter`/`Space`.
4. **Strategy & Evidence Dossier (`/jobs/:jobId/report`)**
   - `View Raw Markdown` toggle updates view cleanly.
   - Evidence search input, analyst `<select>`, and the virtualized evidence table container (`tabindex="0"`, `role="region"`) scroll via `ArrowUp`/`ArrowDown`/`PageDown`.
5. **Thread History (`/threads/:threadId`)**
   - Status `<select>` filter, job `Telemetry`/`Report` links, and `Previous`/`Next` pagination buttons are keyboard-operable with clear disabled states.
