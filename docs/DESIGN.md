# ShelfSight Design

## Product Goal
ShelfSight is a privacy-conscious retail shelf assistant that lets small and mid-size store owners track shelf attention, count and manage inventory, map store floors and camera zones, and receive evidence-grounded restocking or layout recommendations.

## Users
- **Store owners / operators:** Run standalone mobile on Android/iOS, pair with a local HTTPS Python server over private LAN, or connect to an optional Cloud Run web/API deployment.
- **Demo evaluators (Sandbox Mode):** Try the hosted Flutter Web app with an isolated, rate-limited demo store (`Apex Mart — Phoenix Mall, Pune`) without needing Supabase credentials.

## Core Features
- **Shelf Scanner & Planogram Diff Audit:** Toggle between `Single Bay Scan` (capture or pick photos with consent disclosure to identify products via Gemini, NVIDIA NIM, or OpenRouter) and `Planogram Diff Audit` (load bundled `assets/demo/bay_before.jpg` and `bay_after.jpg` or upload custom bay pairs to inspect Out-of-Shelf counts, Misplaced counts, per-SKU facing deltas, and Gemini reasoning).
- **Floor Ops AI Co-Pilot & Tenant Privacy Banner:** Dashboard top Privacy Status Banner with 1-click `Wipe My Data` (`DELETE /v1/stores` + `DELETE /v1/session`), plus `Floor Ops AI Co-Pilot` supporting `EN` / `हिं` / `मरा` language selection, quick-action chips, text or browser voice prompts, clickable cited event chips, and 1-click `Copy Shift Work Order`.
- **Live Monitoring:** Track person detections in calibrated rectangular or polygon shelf zones (on-device ML Kit pose + object detection in standalone mode; MediaPipe + WebSocket streaming on the server) and record qualifying stays and coverage intervals.
- **Store Map & Setup:** Manage multi-floor dimensions (`m`/`ft` with canonical `width_m`/`length_m`), drag/resize/edit shelves, and calibrate non-overlapping upright zones.
- **Product & Barcode Catalog:** Scan EAN/UPC barcodes, look up local products first and Open Food Facts second, or enter fields manually without inventing missing prices or nutrition.
- **Analytics & Decisions:** Aggregate visits, dwell times, zone coverage proxies, and stock levels from the immutable event ledger, export formula-safe CSVs, and generate review-required recommendations (`RESTOCK_ALERT`, `PLANOGRAM_SWAP`, `CALIBRATION_CHECK`).

## UI / UX Style
- **Design System:** Material 3 (`useMaterial3: true`), padded 48x48 minimum touch targets, responsive layouts supporting narrow portrait (`320x640`), landscape (`568x320`), and 200% text scaling.
- **Colors (`app/lib/core/theme.dart`):**
  - Primary (`blue` / `teal`): `#006874`
  - Secondary Accent (`accent`): `#00838F`
  - Surface (`surface`): `#F8FDFF`
  - Background (`pale`): `#EAF5FC`
  - Text (`navy`): `#071437`, Muted: `#435867`, Border (`line`): `#526E78`
  - Semantic states: Live `#146C43`, Warning `#805400`, Danger `#C92F48`
- **Typography:** `Inter` (`app/assets/fonts/Inter.ttf`) across display and body text.
- **Shared Components (`app/lib/widgets/shared.dart`):** `PageScaffold`, `AppBackGuard`, `BrandButton`, `InfoCard`, `ErrorNotice`, `EmptyState`, plus domain widgets (`ai_keys_panel.dart`, `copilot_panel.dart`, `decision_panel.dart`, `event_citation.dart`, `provider_badge.dart`, `store_summary.dart`, `zone_editor.dart`, `evaluation_replay.dart`).
- **Routes (`app/lib/app.dart`):** `/login` (with `/auth` redirect), `/connect`, `/home` (with `/dashboard` redirect), `/setup`, `/shelf/:id`, `/scan/:id`, `/product/:id`, `/map`, `/monitor`, `/analytics`, `/settings`, `/ai-scan`, `/ai-parse`, `/recommendations`.
