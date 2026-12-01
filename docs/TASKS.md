# ShelfSight Tasks

## Phase 1: Public Judge Sandbox Backend
- [x] Add `SHELFSIGHT_SANDBOX_MODE`, `/v1/public-config`, `/v1/sandbox-session`, seeded demo store (`sandbox.py`), IP rate limiting, and cloud tests.

## Phase 2: Serve Flutter Web App from Cloud Run with Zero 404
- [x] Update root `Dockerfile` to a 2-stage build (Flutter Web builder + Python runtime copying `/workspace/app/build/web` before `USER shelfsight`).
- [x] Update `.dockerignore` and `.gcloudignore` to allowlist `app/lib/`, `app/web/`, `app/assets/`, `app/pubspec.yaml`, and `app/pubspec.lock` while excluding `app/.dart_tool`, `app/build`, `runtime/`, and `.env`.
- [x] Update `scripts/Deploy-CloudRun.ps1` with `-SandboxMode` support, `SHELFSIGHT_GEMINI_MODEL=gemini-2.5-flash` default, and post-deploy `/health` + `/` HTML 200 verification.
- [x] Run `cd server && uv run pytest tests/test_cloud.py tests/test_cloud_entrypoint.py` and verify Docker/build context instructions.

## Phase 4: Owner-Isolated Floor Ops Co-Pilot
- [x] Add `WorkOrderTask` and `FloorOpsCopilotOutput` strict Pydantic schemas in `server/shelfsight/schemas.py`.
- [x] Add `ask_floor_copilot` on `GeminiVisionModel` in `server/shelfsight/providers.py` with grounding, multimodal audio support (max 2 MB), citation stripping, and plain-text shift ticket output.
- [x] Add `POST /v1/stores/{store_id}/copilot` in `server/shelfsight/api.py` with strict owner isolation, rate limiting, and multipart form handling.
- [x] Add tests in `server/tests/test_api.py` for text/audio queries, hallucinated citation stripping, and cross-owner 404 isolation.
- [x] Run `cd server && uv run pytest` and `uv run ruff check shelfsight tests`.

## Phase 5: Enterprise Judge UX, Tenant Privacy Controls & Sample Mall Bay Photos
- [x] Create `app/assets/demo/bay_before.jpg` and `bay_after.jpg` and register `assets/demo/` in `app/pubspec.yaml`.
- [x] Add `GET /v1/public-config`, `POST /v1/sandbox-session`, multipart upload, `sandboxModeAvailable`, `startPrivateSandbox()`, and `wipePrivateSandbox()` in `api_web.dart`, `api_native.dart`, `repository.dart`, and `app_controller.dart`.
- [x] Update `auth.dart` and `ai_keys_panel.dart` with Launch Private Owner Sandbox card and collapsed Advanced / Self-Hosted Providers expander.
- [x] Update `shelf_scan.dart` with Single Bay Scan vs Planogram Diff Audit toggle and Load Sample Mall Bay Photos workflow.
- [x] Update `dashboard.dart` with Privacy Status Banner + Wipe My Data button and Floor Ops AI Co-Pilot card (`EN`/`हिं`/`मरा`, quick chips, text/voice, event chips, Copy Shift Work Order).
- [x] Add widget/unit tests and run `cd app && flutter test`, `flutter analyze`, `flutter build web --release --no-tree-shake-icons`, and `cd server && uv run pytest`.

## Android Studio & Emulator Demo Verification
- [x] Open the `app` demo project in Android Studio, boot the Android emulator (`Medium_Phone_API_37.0`), build/run the APK, fix standalone missing-key notice on Android `AuthScreen`, and pass unit/widget + Android on-device integration tests.
