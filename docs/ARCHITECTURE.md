# ShelfSight Architecture

## Tech Stack
- **Client (`app/`):** Flutter (`3.47.7`, Dart `>=3.7.0 <4.0.0` in `pubspec.yaml`, `>=3.13.0` / Flutter `>=3.47.0` in `pubspec.lock`), Riverpod (`flutter_riverpod`), `go_router`, `dio`, `supabase_flutter`, `flutter_secure_storage`, `sqflite`, Google ML Kit (barcode, object, pose), `web_socket_channel`.
- **Backend (`server/`):** Python `3.12` managed with `uv`, FastAPI, Uvicorn, Pydantic v2 (`pydantic-settings`), SQLite (WAL mode), OpenCV (`opencv-contrib-python`), MediaPipe, `google-genai`, `httpx`, `cryptography`.
- **Shared Configuration:** `app/assets/defaults.json` (schema v2) defines settings, validation rules, limits, capabilities, AI provider profiles, and JSON schemas used by both Flutter and Python.
- **Deployment:** 2-stage Docker build (Stage 1 builds the Flutter Web bundle; Stage 2 runs the FastAPI server and mounts `app/build/web` at `/` in `cloud_mode`) targeting Google Cloud Run via `scripts/Deploy-CloudRun.ps1`.

## Repository Structure
- `app/` — Flutter mobile and web application (`lib/core/`, `lib/screens/`, `lib/vision/`, `lib/widgets/`, `assets/`, `web/`, `test/`).
- `server/` — FastAPI server package (`shelfsight/`) and pytest suite (`tests/`).
- `scripts/` — PowerShell build/deploy/start scripts (`Start-Server.ps1`, `Build-App.ps1`, `Deploy-CloudRun.ps1`) and evaluation script (`evaluate_visits.py`).
- `config/` — Client configuration template (`local.example.json`); gitignored `local.json` for local Supabase settings.
- `docs/` — Architecture, contract, deployment, and workflow documentation.
- `Dockerfile`, `.dockerignore`, `.gcloudignore` — Cloud container build and upload allowlists.

## Main Modules
- **Flutter Core & Widgets (`app/lib/`):** `core/app_controller.dart` (state, auth/sandbox session, repository selection), `core/repository.dart` / `core/standalone_repository.dart`, `core/api_client.dart` (`api_native.dart` / `api_web.dart`), `core/copilot_voice.dart` (`copilot_voice_stub.dart` / `copilot_voice_web.dart`), `core/ai_provider_router.dart`, `core/laya_decision_service.dart`, `core/autonomous_decision_engine.dart`, `core/configuration.dart`, `core/strings.dart`, `widgets/copilot_panel.dart`, `assets/demo/` (`bay_before.jpg`, `bay_after.jpg`).
- **Python Backend (`server/shelfsight/`):**
  - `api.py` — FastAPI app factory (`create_app`), REST/WebSocket routes, and static Flutter Web mount (`/` when `cloud_mode` and `settings.web_dir.is_dir()`).
  - `cloud.py` — Cloud Run entrypoint forcing `cloud_mode=True` and requiring Supabase keys unless `sandbox_mode=True`.
  - `sandbox.py` — Isolated per-session demo store seeding (`seed_sandbox_store`) for judge sandbox mode.
  - `config.py` — `Settings` (env config) and `BusinessConfig` (`defaults.json` loader/validator).
  - `db.py` — SQLite persistence with owner-scoped objects and append-only events.
  - `security.py` — `SupabaseVerifier`, `Sessions`, `RateLimiter`, bearer parsing.
  - `providers.py`, `vision_compatible.py`, `laya_router.py` — Detector, multi-provider AI routing, catalog lookup, and Laya decision engine.
  - `tracking.py`, `geometry.py`, `analytics.py`, `schemas.py` — Zone tracking, polygon checks, analytics aggregation/CSV export, and Pydantic schemas.

## Data Flow
1. **Flutter Web on Cloud Run:** Browser requests `/` -> FastAPI `StaticFiles(directory=settings.web_dir, html=True)` serves `index.html` and compiled Flutter Web assets from `/workspace/app/build/web`. Same-origin API calls go to `/v1/...`.
2. **Authentication / Sandbox:** Cloud users sign in via Supabase and exchange tokens at `POST /v1/cloud-session`. In sandbox mode (`SHELFSIGHT_SANDBOX_MODE=true`), `POST /v1/sandbox-session` creates a fresh `sandbox_<hex>` owner with a seeded store and returns a scoped session token.
3. **Shelf Scan, Audits, Co-Pilot & Decisions:** Uploads/queries hit `/v1/stores/{id}/scan`, `/v1/stores/{id}/shelves/{shelf_id}/audit-diff`, `/v1/stores/{id}/copilot`, or `/v1/stores/{id}/decisions`, gated by owner auth and `RateLimiter`, keeping audio/image bytes in memory only, stripping ungrounded event citations, and falling back deterministically for decisions.
4. **Monitoring:** Frames stream over WebSocket (`/v1/monitoring/{id}/stream` using single-use tickets in `cloud_mode`), run through `MediaPipeDetector` + `ZoneTracker`, and append visit/coverage events to SQLite.
